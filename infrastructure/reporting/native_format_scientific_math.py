"""Source-engine mathematical references and native glyph/shape comparisons."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, cast

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_format_semantic_print import SETSPACE
from infrastructure.reporting.native_format_tex_reference import observe_tex_reference
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SCHEMA = "template-native-source-scientific-math-v1"

# Exact Pandoc header declarations only. A declared \setstretch in the
# preamble needs setspace loaded before Pandoc adds bookmark and hyperref.
_MATH_HEADERS = (SETSPACE,)


class UnsupportedMathSource(ValueError):
    """A known Source construct the independent equation renderer cannot interpret."""


@dataclass(frozen=True)
class ScientificMath:
    identity: str
    source: str
    mode: str
    context: str
    before: str
    after: str


def scientific_math_from_ast(ast_bytes: bytes) -> tuple[ScientificMath, ...]:
    """Account for every original Math node, including notes, headings and cells."""
    if len(ast_bytes) > 4 * 1024 * 1024:
        raise ValueError("source mathematical AST exceeds its byte budget")
    document = json.loads(ast_bytes)
    if not isinstance(document.get("blocks"), list) or not document.get("pandoc-api-version"):
        raise ValueError("scientific math requires actual original Pandoc AST")
    from infrastructure.reporting.native_format_pdf_semantic_plan import exact_figure_caption_alias, is_pandoc_text_leaf

    nodes: list[ScientificMath] = []
    count = 0

    def prose(value: Any) -> str:
        if isinstance(value, dict):
            tag = value.get("t")
            content: Any = value.get("c")
            if tag == "Str":
                return str(content)
            if tag in {"Space", "SoftBreak", "LineBreak"}:
                return " "
            if tag in {"Strong", "Emph", "Underline", "SmallCaps"}:
                return "".join(prose(child) for child in content)
            if tag in {"Span", "Link"}:
                return "".join(prose(child) for child in content[1])
        return ""

    def visit(value: Any, path: str, context: str, before: str = "", after: str = "") -> None:
        nonlocal count
        count += 1
        if count > 100_000:
            raise ValueError("source math node budget exceeded")
        if isinstance(value, dict):
            if is_pandoc_text_leaf(value):
                return
            tag = value.get("t")
            if tag == "Math":
                mode = value["c"][0]["t"]
                source = value["c"][1]
                if mode not in {"InlineMath", "DisplayMath"} or not isinstance(source, str) or not source:
                    raise ValueError("invalid source mathematical occurrence")
                nodes.append(ScientificMath(path, source, mode, context, before[-100:], after[:100]))
                return
            if tag == "Figure" and exact_figure_caption_alias(value) is not None:
                # Traverse the genuine visible caption once. The exact equal
                # Image.alt is retained as a Source alias, not a second paint.
                visit(value["c"][1], f"{path}/c/1", "caption", before, after)
                return
            if tag == "Header":
                context = f"heading:{value['c'][0]}"
            elif tag == "Note":
                context = "footnote"
            elif tag == "Table":
                context = "table"
            for key, child in value.items():
                visit(child, f"{path}/{key}", context, before, after)
        elif isinstance(value, list):
            if len(value) > 100_000 - count:
                raise ValueError("source math node budget exceeded")
            # Only the last/first 100 code points ever enter a Math witness.
            # Bound the inherited contexts without rejoining all siblings for every node.
            suffixes = []
            right = ""
            for child in reversed(value):
                suffixes.append(right)
                right = (prose(child)[:100] + right)[:100]
            left = ""
            for index, child in enumerate(value):
                visit(child, f"{path}/{index}", context, left or before, suffixes.pop() or after)
                left = (left + prose(child)[-100:])[-100:]

    visit(document["blocks"], "blocks", "body")
    if len(nodes) > 10_000:
        raise ValueError("source mathematical occurrence budget exceeded")
    return tuple(nodes)


def _math_body(nodes: tuple[ScientificMath, ...]) -> str:
    """Keep each formula and both labels in one full-width TeX box.

    A page break between the labels destroys the independent occurrence.
    The vertical gaps also keep superscripts and descenders clear of the
    labels without changing the formula's font, style or natural width.
    """
    pieces = []
    for ordinal, node in enumerate(nodes):
        if re.search(r"\\(?:input|include|openin|openout|read|write|catcode|special)\b", node.source):
            raise UnsupportedMathSource("mathematical source expands outside its admitted reference scope")
        begin, end = f"NATIVEBEGIN{ordinal:06d}", f"NATIVEEND{ordinal:06d}"
        equation = (r"\[" + node.source + r"\]") if node.mode == "DisplayMath" else (r"\(" + node.source + r"\)")
        if node.context == "footnote":
            equation = r"{\footnotesize " + equation + "}"
        elif node.context.startswith("heading:"):
            level = int(node.context.split(":")[1])
            command = {1: "section", 2: "subsection", 3: "subsubsection", 4: "paragraph", 5: "subparagraph"}.get(level)
            if command is None:
                raise UnsupportedMathSource("source heading mathematical typography is unsupported")
            equation = "\\" + command + "*{" + equation + "}"
            if level >= 4:
                # Run-in headings only materialize at the next paragraph.
                equation += r"\leavevmode"
        pieces.append(
            "\\par\\noindent\\begin{minipage}{\\linewidth}\n"
            f"\\noindent {begin}\\par\\vspace{{9pt}}\n"
            f"{{{equation}}}\\par\\vspace{{9pt}}\n"
            f"\\noindent {end}\\par\n"
            "\\end{minipage}\\par\\medskip\n"
        )
    return "".join(pieces)


def _math_template_ast(document: dict[str, Any]) -> bytes:
    """Select only the declared, admitted typography for the body-free template."""
    metadata = document.get("meta", {})
    if not isinstance(metadata, dict):
        raise ValueError("source math template metadata is invalid")
    selected = {}
    if "header-includes" in metadata:
        header = metadata["header-includes"]
        if not isinstance(header, dict) or set(header) != {"t", "c"} or not isinstance(header["t"], str):
            raise ValueError("source math template header-includes is malformed")
        if header not in _MATH_HEADERS:
            raise UnsupportedMathSource("source math template has unsupported header-includes")
        selected["header-includes"] = header
    return json.dumps({"pandoc-api-version": document["pandoc-api-version"], "meta": selected, "blocks": []}).encode()


def observe_scientific_math_reference(
    root: Path,
    directory: Path,
    ast_bytes: bytes,
    inputs: PDFSourceInputs,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
) -> dict[str, Any]:
    """Interpret exact source mathematics and declared preamble independently."""
    from infrastructure.rendering._pdf_combined_latex import postprocess_latex
    from infrastructure.rendering._pdf_latex_helpers import extract_preamble
    import yaml

    original_ast = directory / "original-source.ast.json"
    atomic_write_bytes_confined(root, original_ast, ast_bytes, mode=0o600)
    implementation: list[dict[str, Any]] = []
    for ordinal, source_path in enumerate(
        (Path(__file__), Path(cast(str, __import__(observe_tex_reference.__module__, fromlist=["__file__"]).__file__)))
    ):
        source_path = source_path.resolve(strict=True)
        content = source_path.read_bytes()
        retained = directory / "implementation" / f"{ordinal:02d}-{source_path.name}.bin"
        atomic_write_bytes_confined(root, retained, content, mode=0o600)
        implementation.append(
            {
                "original_path": str(source_path),
                "sha256": hashlib.sha256(content).hexdigest(),
                "artifact": {
                    "path": retained.relative_to(root).as_posix(),
                    "sha256": hashlib.sha256(content).hexdigest(),
                },
            }
        )
    nodes = scientific_math_from_ast(ast_bytes)
    if not nodes:
        raise ValueError("scientific math reference contains no source equations")
    template_ast = directory / "template.ast.json"
    template_bytes = _math_template_ast(json.loads(ast_bytes))
    atomic_write_bytes_confined(root, template_ast, template_bytes, mode=0o600)
    arguments = [str(template_ast), "--from=json", "--to=latex", "--standalone"]
    config = yaml.safe_load(inputs.config[1])
    metadata = config.get("metadata", {}) if isinstance(config, dict) else {}
    for name in ("fontsize", "documentclass", "geometry"):
        if metadata.get(name):
            arguments.extend(["-V", f"{name}:{metadata[name]}"])
    tool = native_tool_record(
        root,
        directory,
        "pandoc",
        arguments,
        env=env,
        deadline=deadline,
        run_id=run_id,
        purpose="math-reference-template",
    )
    process = json.loads(SnapshotReader(root).read(tool["artifact"]["path"]).content)
    if process["exit_code"] != 0 or process["original_exit_code"] != 0:
        raise ValueError("actual declared source math template failed")
    template = process["stdout"]
    if template.count(r"\begin{document}") != 1:
        raise ValueError("actual reference template has no unique document boundary")
    header = template.split(r"\begin{document}", 1)[0]
    declared = ""
    if inputs.preamble:
        copied = directory / "declared-preamble.md"
        atomic_write_bytes_confined(root, copied, inputs.preamble[1], mode=0o600)
        declared = extract_preamble(copied)
    tex = postprocess_latex(
        header + declared + "\n\\begin{document}\n\\pagestyle{empty}\n" + _math_body(nodes) + "\n\\end{document}\n"
    ).encode()
    reference = observe_tex_reference(root, directory, tex, env=env, deadline=deadline, run_id=run_id)
    for row in implementation:
        if hashlib.sha256(Path(row["original_path"]).read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("loaded scientific reference implementation changed during execution")
    reference.update(
        {
            "schema_version": SCHEMA,
            "implementation": implementation,
            "source_ast_sha256": hashlib.sha256(ast_bytes).hexdigest(),
            "source_ast": {
                "path": original_ast.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(ast_bytes).hexdigest(),
            },
            "nodes": [asdict(node) for node in nodes],
            "template_input": {
                "path": template_ast.relative_to(root).as_posix(),
                "sha256": hashlib.sha256(template_bytes).hexdigest(),
            },
            "template_tool_artifact": tool["artifact"],
            "source_inputs": [
                {"path": path, "sha256": hashlib.sha256(content).hexdigest()}
                for path, content in (*inputs.sources, inputs.config, *((inputs.preamble,) if inputs.preamble else ()))
            ],
            "blockers": list(inputs.blockers),
        }
    )
    return reference


def _font(glyph: dict[str, Any]) -> str:
    return re.sub(r"^[A-Z]{6}\+", "", str(glyph["fontname"]))


def reference_math_glyphs(pdf_bytes: bytes, nodes: tuple[ScientificMath, ...]) -> tuple[dict[str, Any], ...]:
    """Read each page once, requiring the exact ordered Source marker stream.

    Retain each word's original characters in painting order. Comparing their
    bounds with the labels rejects a clipped equation instead of silently
    losing an overhanging glyph from the interpretation.
    """
    import pdfplumber

    rows: list[dict[str, Any]] = []
    total = 0
    with pdfplumber.open(BytesIO(pdf_bytes)) as document:
        if not document.pages or len(document.pages) > 500:
            raise ValueError("mathematical reference exceeds its native page budget")
        for number, page in enumerate(document.pages, 1):
            total += len(page.chars)
            if total > 2_000_000:
                raise ValueError("mathematical reference exceeds its native glyph budget")
            words = page.extract_words(use_text_flow=True, expand_ligatures=False, return_chars=True)
            markers = [
                i for i, word in enumerate(words) if "NATIVEBEGIN" in word["text"] or "NATIVEEND" in word["text"]
            ]
            if len(markers) % 2:
                raise ValueError("source math reference lost an occurrence or crossed marker page boundaries")
            previous = -math.inf
            cursor = 0
            for first, last in zip(markers[::2], markers[1::2], strict=True):
                begin, end = words[first], words[last]
                ordinal = len(rows)
                if (
                    ordinal >= len(nodes)
                    or begin["text"] != f"NATIVEBEGIN{ordinal:06d}"
                    or end["text"] != f"NATIVEEND{ordinal:06d}"
                    or not previous < begin["top"] < begin["bottom"] < end["top"] < end["bottom"]
                ):
                    raise ValueError("source math reference has ambiguous or unordered markers")
                # Outside labels such as a page number may not paint back
                # into a formula, even if they precede it in the PDF stream.
                if any(w["top"] < previous or w["bottom"] > begin["top"] for w in words[cursor:first]):
                    raise ValueError("source math reference has unowned paint across a marker")
                previous = end["bottom"]
                cursor = last + 1
                glyphs = [g for word in words[first + 1 : last] for g in word["chars"] if g["text"].strip()]
                if not glyphs or any(
                    not begin["bottom"] - 0.5 <= g["top"] <= g["bottom"] <= end["top"] + 0.5 for g in glyphs
                ):
                    raise ValueError("source math reference has missing glyphs or overlaps its markers")
                if any(str(glyph["text"]).startswith("(cid:") for glyph in glyphs):
                    raise ValueError("source mathematical glyph identity is unresolved")
                rows.append(
                    {
                        "identity": nodes[ordinal].identity,
                        "page": number,
                        "box": [
                            min(g["x0"] for g in glyphs),
                            min(g["top"] for g in glyphs),
                            max(g["x1"] for g in glyphs),
                            max(g["bottom"] for g in glyphs),
                        ],
                        "glyphs": [
                            {key: glyph[key] for key in ("text", "fontname", "x0", "x1", "top", "bottom", "size")}
                            for glyph in glyphs
                        ],
                    }
                )
            if any(w["top"] < previous for w in words[cursor:]):
                raise ValueError("source math reference has unowned paint across a marker")
    if len(rows) != len(nodes):
        raise ValueError("source math reference lost a declared occurrence")
    return tuple(rows)


def inspect_scientific_pdf_math(
    pdf_bytes: bytes,
    raster_bytes: tuple[bytes, ...],
    nodes: tuple[ScientificMath, ...],
    reference_rows: tuple[dict[str, Any], ...],
    reference_rasters: tuple[bytes, ...],
    *,
    deadline: float,
) -> dict[str, Any]:
    """Compare independently interpreted source glyphs, geometry and actual ink."""
    import pdfplumber
    from PIL import Image, ImageChops, ImageStat

    if (
        len(nodes) != len(reference_rows)
        or not nodes
        or sum(map(len, (*raster_bytes, *reference_rasters))) > 256 * 1024 * 1024
    ):
        raise ValueError("scientific native comparison has incomplete or excessive inputs")
    findings = []
    blockers = [
        f"{node.identity}: source prose anchor placement requires independent full-source replay" for node in nodes
    ]
    blockers.extend(
        f"{node.identity}: table mathematical typography requires native cell geometry"
        for node in nodes
        if node.context == "table"
    )
    observations = []
    cursor = (0, 0)
    with pdfplumber.open(BytesIO(pdf_bytes)) as document:
        if not document.pages or len(document.pages) != len(raster_bytes) or len(document.pages) > 500:
            raise ValueError("scientific comparison requires every original native page")
        pages = []
        total = 0
        for page in document.pages:
            glyphs = [glyph for glyph in page.chars if glyph["text"].strip()]
            total += len(glyphs)
            if total > 2_000_000:
                raise ValueError("scientific comparison exceeds native glyph budget")
            pages.append((page, glyphs))
        for node, reference in zip(nodes, reference_rows, strict=True):
            if time.monotonic() >= deadline:
                raise TimeoutError("scientific math exhausted its original deadline")
            if reference["identity"] != node.identity:
                raise ValueError("mathematical reference occurrence identity differs")
            expected = reference["glyphs"]
            keys = [(str(glyph["text"]), _font(glyph)) for glyph in expected]
            candidates = []
            for page_number, (page, glyphs) in enumerate(pages):
                actual_keys = [(str(glyph["text"]), _font(glyph)) for glyph in glyphs]
                for start in range(len(glyphs) - len(keys) + 1):
                    if actual_keys[start : start + len(keys)] == keys:
                        if node.context != "footnote" and (page_number, start) < cursor:
                            continue
                        candidates.append((page_number, start, glyphs[start : start + len(keys)]))
            if len(candidates) != 1:
                findings.append({"code": "pdf.math.source", "identity": node.identity, "candidates": len(candidates)})
                continue
            page_number, start, glyphs = candidates[0]
            if node.context != "footnote":
                cursor = (page_number, start + len(glyphs))
            page = pages[page_number][0]
            box = [
                min(g["x0"] for g in glyphs),
                min(g["top"] for g in glyphs),
                max(g["x1"] for g in glyphs),
                max(g["bottom"] for g in glyphs),
            ]
            if page.rotation != 0 or page.mediabox[:2] != (0, 0):
                blockers.append(f"{node.identity}: unsupported native rotated/origin equation geometry")
                continue
            if any(
                not math.isfinite(float(value))
                for glyph in glyphs
                for value in (glyph["x0"], glyph["x1"], glyph["top"], glyph["bottom"], glyph["size"])
            ):
                raise ValueError("actual mathematical glyph geometry is not finite")
            scale = max(g["size"] for g in glyphs) / max(g["size"] for g in expected)
            if abs(scale - 1) > 0.02:
                findings.append({"code": "pdf.math.font", "identity": node.identity})
            geometry_error = max(
                abs((actual[key] - box[axis]) - (wanted[key] - reference["box"][axis]) * scale)
                for actual, wanted in zip(glyphs, expected, strict=True)
                for key, axis in (("x0", 0), ("x1", 0), ("top", 1), ("bottom", 1))
            )
            if geometry_error > 0.6:
                findings.append({"code": "pdf.math.geometry", "identity": node.identity})
            with (
                Image.open(BytesIO(raster_bytes[page_number])) as native,
                Image.open(BytesIO(reference_rasters[reference["page"] - 1])) as original,
            ):
                if (
                    native.format != "PNG"
                    or original.format != "PNG"
                    or max(native.width * native.height, original.width * original.height) > 60_000_000
                ):
                    raise ValueError("scientific comparison requires bounded actual PNG pixels")
                if abs(native.width - page.width * 150 / 72) > 2 or abs(native.height - page.height * 150 / 72) > 2:
                    raise ValueError("scientific native pixels lack exact 150dpi page geometry")
                native_box = tuple(int(value * 150 / 72) for value in box)
                reference_box = tuple(int(value * 150 / 72) for value in reference["box"])
                if (
                    min(native_box) < 0
                    or native_box[2] > native.width
                    or native_box[3] > native.height
                    or native_box[0] >= native_box[2]
                    or native_box[1] >= native_box[3]
                ):
                    findings.append({"code": "pdf.math.crop", "identity": node.identity})
                    continue
                native_region = native.crop(cast(tuple[int, int, int, int], native_box)).convert("L")
                source_region = (
                    original.crop(cast(tuple[int, int, int, int], reference_box))
                    .convert("L")
                    .resize(native_region.size)
                )
                low, high = cast(tuple[int, int], native_region.getextrema())
                if high - low < 32:
                    findings.append({"code": "pdf.math.invisible", "identity": node.identity})
                errors = []
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        shifted = Image.new("L", source_region.size, 255)
                        shifted.paste(source_region, (dx, dy))
                        errors.append(ImageStat.Stat(ImageChops.difference(native_region, shifted)).mean[0])
                pixel_error = min(errors)
                if pixel_error > 12:
                    findings.append({"code": "pdf.math.pixels", "identity": node.identity})
            observations.append(
                {
                    "identity": node.identity,
                    "source": node.source,
                    "page": page_number + 1,
                    "glyph_start": start,
                    "glyph_count": len(glyphs),
                    "geometry_error_pt": geometry_error,
                    "scale": scale,
                    "pixel_error": pixel_error,
                }
            )
    return {
        "schema_version": SCHEMA,
        "source_nodes": [asdict(node) for node in nodes],
        "pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "raster_sha256": [hashlib.sha256(item).hexdigest() for item in raster_bytes],
        "observations": observations,
        "findings": findings,
        "blockers": blockers,
        "status": "blocked" if blockers else "fail" if findings else "pass",
    }
