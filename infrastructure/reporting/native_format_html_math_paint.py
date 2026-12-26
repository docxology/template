"""Independently typeset ordered Source equations with the lock-bound offline renderer."""

from __future__ import annotations

import html
import math
import re
from pathlib import Path
from typing import Any, cast

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_browser_cdn import PACKAGES, cdn_member_bytes, compile_cdn_assets
from infrastructure.reporting.native_format_html_source_metadata import remaining_seconds
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

LOADER = b'src="assets/mathjax-4.0.0/mathjax/tex-chtml.js"'
# Use the same geometry interpreter, independently, in the candidate and the
# Source-only page. CHTML class names encode the physical glyph and variant.
MATH_GEOMETRY = r"""
 const mathBoxes=()=>{
  const box=n=>{const b=n.getBoundingClientRect();return [b.x,b.y,b.width,b.height]};
  return [...document.querySelectorAll('.math')].map(e=>{
   const math=e.querySelector('mjx-math');
   if(!math)return null;
   const leaves=[...math.querySelectorAll('mjx-c,mjx-line,mjx-surd,mjx-stretchy-h,mjx-stretchy-v')];
   if(leaves.length>10000)throw Error('Source equation exceeds glyph limit');
   return {box:box(math),display:e.classList.contains('display'),font_px:parseFloat(getComputedStyle(e).fontSize),
    glyphs:leaves.map(n=>[n.localName,n.className,getComputedStyle(n,'::before').content,box(n)])};
  });
 };
"""

MATH_REFERENCE = (
    MATH_GEOMETRY
    + r"""
 const sourceEquations=[...document.querySelectorAll('[data-source-equation]')];
 if(sourceEquations.length){
  await window.MathJax.startup.promise;
  await document.fonts.ready;
  const equationOffsets=[];
  for(const e of sourceEquations){
   const node=e.querySelector('mjx-math');
   if(!node)throw Error('Independent equation failed to typeset');
   const b=node.getBoundingClientRect();
   equationOffsets.push({e,left:Number(e.dataset.left)-b.x,top:Number(e.dataset.top)-b.y});
  }
  // Move every absolute equation before the next geometry read. Mutating a
  // style between bounding-box reads reflows the complete page per equation
  // and exceeds the source-only phase deadline on equation-heavy documents.
  for(const row of equationOffsets){
   row.e.style.left=row.left+'px';
   row.e.style.top=row.top+'px';
  }
 }
 const equationPaint={rows:mathBoxes(),inputs:sourceEquations.length?
    [...window.MathJax.startup.document.math].map(m=>m.math):[],
    errors:document.querySelectorAll('mjx-merror,.MathJax_Error').length};
"""
)


def stage_equation_assets(
    page: bytes, reader: SnapshotReader, directory: Path, *, deadline: float, replay: Path | None = None
) -> str | None:
    """Hold every consumed file against independently authenticated npm archives."""
    if LOADER not in page:
        return None
    bindings = []
    for row in compile_cdn_assets(reader):
        remaining_seconds(deadline)
        kind = "mathjax" if row["url"].startswith(PACKAGES["mathjax"][1]) else "newcm"
        relative = Path("assets/mathjax-4.0.0") / kind / Path(row["member"]).relative_to("package")
        original = directory / relative
        destination = original if replay is None else replay / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        body = cdn_member_bytes(row, reader)
        atomic_write_bytes_confined(reader.root if replay is None else replay, destination, body, mode=0o600)
        held = reader.read(original.relative_to(reader.root).as_posix())
        if held.content != body or held.sha256 != row["sha256"]:
            raise ValueError("Source math renderer differs from the exact package body")
        bindings.append((relative.as_posix(), held.sha256))
    if not bindings or len({path for path, _ in bindings}) != len(bindings):
        raise ValueError("Source math renderer assets are absent or repeated")
    return canonical_digest(bindings)


def equation_scene(
    source: dict[str, Any], dom: dict[str, Any], *, deadline: float
) -> tuple[str, str, list[dict[str, Any]], list[str]]:
    """Select placement only from the candidate. Never infer an equation from the page."""
    equations = source.get("equations", [])
    if not equations:
        return "", "", [], []
    from infrastructure.rendering._web_assets import (
        MATHJAX_INTEGRITY,
        MATHJAX_URL,
        _MATHJAX_CONFIG_SCRIPT,
        local_mathjax_urls,
    )

    rows = dom.get("equation_boxes")
    native_math = dom.get("math")
    if (
        not isinstance(rows, list)
        or len(rows) != len(equations)
        or not all(rows)
        or not isinstance(native_math, list)
        or len(native_math) != len(equations)
        or dom.get("source_math") != [row["tex"] for row in equations]
    ):
        return "", "", [], ["complete ordered Source math placement is unavailable"]
    head = (
        local_mathjax_urls(
            _MATHJAX_CONFIG_SCRIPT
            + f'<script data-source-mathjax defer src="{MATHJAX_URL}" integrity="{MATHJAX_INTEGRITY}" crossorigin="anonymous"></script>'
        )
        + "<style>mjx-speech{z-index:0!important;pointer-events:none}</style>"
    )
    tags: list[str] = []
    plan: list[dict[str, Any]] = []
    for source_row, row in zip(equations, rows, strict=True):
        remaining_seconds(deadline)
        style = source_row["source_style"]
        px = style.get("independent_font_px")
        color = style["authored_color"]
        display = source_row["display"]
        box = row["box"]
        native_box = native_math[len(plan)].get("box") if isinstance(native_math[len(plan)], dict) else None
        if (
            not isinstance(px, (float, int))
            or not 0 < px <= 128
            or not re.fullmatch("#[0-9A-Fa-f]{6}|white|black", color)
            or len(box) != 4
            or not all(math.isfinite(n) for n in box)
            or min(box[2:]) <= 0
            or row["display"] is not display
            or not math.isfinite(row["font_px"])
            or abs(row["font_px"] - px) > 1 / 64
            or not isinstance(native_box, list)
            or len(native_box) != 4
            or not all(math.isfinite(n) for n in native_box)
            or native_box[2] <= 0
        ):
            return "", "", [], [source_row["source_id"] + ": missing independent math style or placement"]
        opening, closing, role = (r"\[", r"\]", "display") if display else (r"\(", r"\)", "inline")
        markup = html.escape(opening + source_row["tex"] + closing)
        # Match the candidate's `.math.inline` shrink-to-fit paint box so
        # right-edge overhang is clipped identically to the native page.
        container = (
            ""
            if display
            else "display:inline-block;max-width:100%;margin:0;overflow-x:auto;vertical-align:middle;text-align:center;"
        )
        tags.append(
            f'<span class="math {role}" data-source-equation data-left="{box[0]}" data-top="{box[1]}" '
            f'style="position:absolute;left:0;top:0;color:{color};font-size:{px}px;{container}'
            f'width:{native_box[2]}px;white-space:nowrap">{markup}</span>'
        )
        plan.append({"source_id": source_row["source_id"], "tex": source_row["tex"], "placement": row})
    return head, "".join(tags), plan, []


def compare_equations(
    plan: list[dict[str, Any]], observation: Any, reference: Any, candidate: Any, *, deadline: float
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Require each exact glyph, its position, and the complete painted formula."""
    from PIL import ImageChops

    if not plan:
        return [], []
    if (
        not isinstance(observation, dict)
        or observation.get("errors") != 0
        or observation.get("inputs") != [row["tex"] for row in plan]
        or len(observation["rows"]) != len(plan)
    ):
        raise ValueError("Source math browser lost or changed an ordered equation")

    def same(left: list[float], right: list[float]) -> bool:
        return len(left) == len(right) == 4 and all(abs(a - b) <= 1 / 64 for a, b in zip(left, right, strict=True))

    results, findings = [], []
    for item, expected in zip(plan, observation["rows"], strict=True):
        remaining_seconds(deadline)
        native = item["placement"]
        glyphs = native["glyphs"]
        identity = item["source_id"]
        if (
            not expected
            or not glyphs
            or expected["display"] is not native["display"]
            or not same(native["box"], expected["box"])
            or len(glyphs) != len(expected["glyphs"])
            or any(a[:3] != b[:3] or not same(a[3], b[3]) for a, b in zip(glyphs, expected["glyphs"], strict=True))
        ):
            findings.append({"code": "html.math.source-outlines", "source_id": identity})
            continue
        x, y, w, h = expected["box"]
        # Boundary pixels straddling the fractional formula box mix adjacent
        # inline glyph ink into the candidate crop (for example `$n$.`). Only
        # pixels fully inside the independently typeset formula box belong to
        # this complete-formula comparison; the left/top/right/bottom slivers
        # are shared with neighboring line content.
        bounds = math.ceil(x), math.ceil(y), math.floor(x + w), math.floor(y + h)
        if bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
            bounds = math.floor(x), math.floor(y), math.ceil(x + w), math.ceil(y + h)
        if min(bounds[:2]) < 0 or bounds[2] > reference.width or bounds[3] > reference.height or w * h > 16000000:
            findings.append({"code": "html.math.source-crop", "source_id": identity})
            continue
        original = reference.crop(bounds)
        observed = candidate.crop(bounds)
        channels = ImageChops.difference(original, observed).split()
        largest = max(cast(tuple[int, int], channel.getextrema())[1] for channel in channels)
        low, high = original.convert("L").getextrema()
        if largest > 2 or high - low < 32:
            findings.append({"code": "html.math.source-ink", "source_id": identity})
        results.append(
            {
                "source_id": identity,
                "box_px": list(bounds),
                "glyphs": len(glyphs),
                "max_error": largest,
                "outlines": canonical_digest(expected),
            }
        )
    return results, findings
