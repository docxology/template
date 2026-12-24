"""Position the held, independently shaped Source glyphs at observed baselines.

Only a single licensed face with ordered, one-to-one clusters and axis-aligned
positive scales is supported. There is no typographic tolerance or substitution
of candidate text boxes for the font body's actual contour bounds.
"""

from __future__ import annotations

import math
from typing import Any

from infrastructure.rendering._mermaid_source_font_default import NAMES
from infrastructure.rendering._web_font_assets import FONT_BODIES
from infrastructure.reporting.native_mermaid_source_effect_ink import source_effect_containment
from infrastructure.reporting.native_mermaid_svg_geometry import SvgGeometry


def _scalar(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 100_000_000:
        raise ValueError("Source label position is not a finite bounded scalar")
    return float(value)


def _screen(matrix: list[float] | None) -> tuple[float, float, float, float]:
    if not matrix or len(matrix) != 6:
        raise ValueError("Source label lacks an observed screen transform")
    a, b, c, d, e, f = map(_scalar, matrix)
    if b or c or min(a, d) <= 0:
        raise ValueError("Source glyph needs an independently supported rotation or skew")
    return a, d, e, f


def _contains(box: dict[str, Any], bounds: list[float]) -> bool:
    x, y, width, height = (_scalar(box[key]) for key in ("x", "y", "width", "height"))
    return x <= bounds[0] < bounds[2] <= x + width and y <= bounds[1] < bounds[3] <= y + height


def _baseline(owner: dict[str, Any], index: int) -> tuple[float, float]:
    character = owner["characters"][index]
    a, d, e, f = _screen(owner["screen"])
    if character["ordinal"] != index:
        raise ValueError("Source label character order differs")
    if owner["kind"] == "svg-character-positions":
        if owner["includes_descendant_svg_text"] or _scalar(character["rotation"]):
            raise ValueError("Source glyph has nested or individually rotated text")
        x, y = map(_scalar, character["start"])
        return a * x + e, d * y + f
    if (
        owner["kind"] != "html-original-text-ranges"
        or character["character"] != owner["text"][index]
        or len(character["boxes"]) != 1
        or len(owner["characters"][0]["boxes"]) != 1
    ):
        raise ValueError("Source glyph does not own one exact original HTML text fragment")
    box = character["boxes"][0]
    first = owner["characters"][0]["boxes"][0]
    if box["height"] != first["height"]:
        raise ValueError("Source HTML label has differing line metrics")
    return _scalar(box["x"]), _scalar(owner["baseline"]) + _scalar(box["y"]) - _scalar(first["y"])


def _owner_bounds(
    owner: dict[str, Any], face: dict[str, Any], shaped: dict[str, Any], outlines: dict[str, Any]
) -> list[float]:
    name = face["postScriptName"]
    text = owner["text"]
    style = owner["style"]
    if (
        face["isCustomFont"] is not True
        or name not in NAMES
        or any(
            data["postscript_name"] != name
            or data["font_sha256"] != FONT_BODIES[name]["sha256"]
            or data["original_text"] != text
            or data["units_per_em"] != shaped["units_per_em"]
            for data in (outlines, shaped)
        )
        or not 0 < len(text) == len(owner["characters"]) == len(shaped["glyphs"]) == len(outlines["glyphs"])
        or face["glyphCount"] != len(text)
        or not style["fontSize"].endswith("px")
        or style["direction"] != "ltr"
        or style["writingMode"] != "horizontal-tb"
        or style["textTransform"] != "none"
        or style["textShadow"] != "none"
        or style["textDecorationLine"] != "none"
        or style["webkitTextStrokeWidth"] != "0px"
    ):
        raise ValueError("Source label requires unsupported face, shaping or CSS ink semantics")
    size = _scalar(float(style["fontSize"][:-2]))
    units = _scalar(shaped["units_per_em"])
    if min(size, units) <= 0:
        raise ValueError("Source label has nonpositive glyph geometry")
    a, d, _, _ = _screen(owner["screen"])
    sx, sy = size * a / units, size * d / units
    boxes = []
    for ordinal, (glyph, body) in enumerate(zip(shaped["glyphs"], outlines["glyphs"], strict=True)):
        native = glyph["native_shape"]
        if (
            native["source_cluster"] != ordinal
            or native["glyph_id"] == 0
            or native["x_offset_units"] != 0
            or native["y_offset_units"] != 0
            or body["character"] != text[ordinal]
            or native["glyph_id"] != body.get("glyph_id")
            or glyph["original_contour_commands"] != body["commands"]
        ):
            raise ValueError("Source glyph is missing, reordered or contextually substituted")
        bounds = glyph["shaped_ink_bounds_units"]
        if bounds is None and text[ordinal].isspace():
            continue
        if not bounds or not body["commands"]:
            raise ValueError("Source nonspace label lacks its admitted exact contours")
        px, py = map(_scalar, glyph["pen_origin_units"])
        x0, y0, x1, y1 = map(_scalar, bounds)
        x, y = _baseline(owner, ordinal)
        boxes.append([x + (x0 - px) * sx, y - (y1 - py) * sy, x + (x1 - px) * sx, y - (y0 - py) * sy])
    if not boxes:
        raise ValueError("Source text owner has no independently shaped visible ink")
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def glyph_enclosures(
    svg: SvgGeometry, styles: dict[Any, dict[str, Any]], paint: dict[str, Any]
) -> list[dict[str, Any]]:
    """Bind every direct text owner and check complete outlines against all clips."""
    dom = paint["painted_dom"]
    layout = paint["source_glyph_layout"]
    a, d, e, f = _screen(layout["screen"])
    owners = layout["owners"]
    indices = [
        row["index"] for row in dom["rows"] if row["tag"] not in {"style", "title", "desc"} and row["text"].strip()
    ]
    if (
        not 0 < len(owners) <= 1000
        or [owner["element_index"] for owner in owners] != indices
        or layout["source_root_box"] != dom["root"]
    ):
        raise ValueError("Source label ownership or viewport differs before and during native paint")
    clip = paint["original_dom"]["clip"]
    root = dom["root"]
    x, y, width, height = (_scalar(root[key]) for key in ("x", "y", "width", "height"))
    if not _contains(clip, [x, y, x + width, y + height]):
        raise ValueError("Source post-resize viewport escapes the original native capture")
    rows = []
    element_rows = dict(zip(svg.elements[1:], dom["rows"], strict=True))
    groups = zip(owners, paint["text_owners"], paint["font_shaped_bodies"], paint["font_body_glyphs"], strict=True)
    for i, (owner, fonts, shaped, outlines) in enumerate(groups):
        idx = indices[i]
        node = svg.elements[idx + 1]
        text = (node.text or "") + "".join(child.tail or "" for child in node)
        if (
            any(record["owner_index"] != i for record in (owner, fonts, shaped, outlines))
            or not text == owner["text"] == fonts["text"] == dom["rows"][idx]["text"]
            or not svg.local(node) == owner["tag"] == fonts["tag"]
            or not len(fonts["platform_fonts"]) == len(shaped["declared_face_shaping"]) == 1
            or len(outlines["declared_face_bodies"]) != 1
        ):
            raise ValueError("Source label lacks a unique original node and owned face")
        bounds = _owner_bounds(
            owner,
            fonts["platform_fonts"][0],
            shaped["declared_face_shaping"][0]["reference"],
            outlines["declared_face_bodies"][0],
        )
        if not _contains(root, bounds) or not _contains(clip, bounds):
            raise ValueError("Source glyph ink reaches outside the actual SVG viewport")
        ancestor = node
        while ancestor is not svg.root:
            style = styles[ancestor]
            if (
                not style["_actual_visible"]
                or style["stroke"] != "none"
                or style["opacity"] != "1"
                or (
                    (svg.local(ancestor) == "foreignObject" or style["overflow"] != "visible")
                    and not _contains(element_rows[ancestor]["box"], bounds)
                )
            ):
                raise ValueError("Source glyph has unsupported ancestor paint or clipped ink")
            ancestor = svg.parents[ancestor]
        ink = [(bounds[0] - e) / a, (bounds[1] - f) / d, (bounds[2] - e) / a, (bounds[3] - f) / d]
        effects = source_effect_containment(svg, node, styles, ink)
        rows.append({"index": idx, "source_ink_enclosure": ink, "screen": bounds, "effects": effects})
    return rows
