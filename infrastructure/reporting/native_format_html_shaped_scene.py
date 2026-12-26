"""Complete Source contextual runs rendered from exact physical font buffers.

Positions are native observations; text/style/cluster IDs/outlines/font bytes
come from independently compiled Source and a genuine physical shaper probe.
Source layout, browser defaults and OS calibration obligations remain separate.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
from io import BytesIO
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_html_glyph_contours import (
    map_source_character_runs,
)
from infrastructure.reporting.native_format_html_math_paint import compare_equations, equation_scene
from infrastructure.reporting.native_format_html_reference_lines import line_markup, observed_segments
from infrastructure.reporting.native_format_html_source_styles import text_decoration_css
from infrastructure.reporting.native_format_html_task_controls import inspect_task_ink, task_markup
from infrastructure.reporting.native_format_html_source_metadata import (
    remaining_seconds,
)


def _color(value: str | None) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}|white|black", value):
        raise ValueError("Source contextual scene needs an exact authored finite color")
    return value


def _advance_matches(observed: float, predicted: float, glyph_count: int) -> bool:
    # A DOM Range subtracts two snapped endpoints. Even a single glyph
    # can differ by a unit at each edge. Keep the existing cumulative
    # per-glyph bound on longer runs and require exact empty advances.
    units = max(2, glyph_count) if glyph_count else 0
    return abs(observed - predicted) <= units / 64


def _leading_space_context(
    characters: list[dict[str, Any]], *, line_top: float, line_left: float
) -> tuple[str, list[float] | None]:
    """Return only leading spaces the candidate actually paints as a line prefix.

    A collapsed or wrapped leading space has zero extent on this visual line
    and must not be rendered in the reference scene. Spaces hanging on the
    previous visual line are not a prefix either. Painted prefixes align the
    reference text origin to the candidate prefix so later glyph advances
    round identically.
    """
    if not characters or not all(item["character"] == " " for item in characters):
        return "", None
    boxes = [item["boxes"] for item in characters]
    if not all(len(box) == 1 for box in boxes):
        return "", None
    for box in boxes:
        x, y, width, _height = box[0]
        if (
            not math.isfinite(x)
            or not math.isfinite(y)
            or not math.isfinite(width)
            or width <= 0
            or abs(y - line_top) > 1 / 64
            or x + width > line_left + 1 / 8
        ):
            return "", None
    return " " * len(characters), [boxes[0][0][0], boxes[0][0][1]]


def _same_shaped_style(first: Any, second: Any) -> bool:
    if not isinstance(first, dict) or not isinstance(second, dict):
        return False
    keys = (set(first) | set(second)) - {"effects"}
    return all(first.get(key) == second.get(key) for key in keys)


def _leading_line_context(
    dom: dict[str, Any],
    first: dict[str, Any],
    *,
    line_top: float,
    line_start: float,
) -> tuple[list[str], float]:
    """Recover preceding same-line DOM text that shapes this line's glyphs.

    Chrome keeps shaping context across adjacent inline syntax spans of the
    same computed style on one visual line. The reference paints one Source
    segment per DOM text node, so earlier same-line siblings must be retained
    as transparent leading context while positioning at the original line
    origin. Only contiguous, same-line, same-style candidates are admitted.
    """
    rows = dom.get("text")
    text_index = first.get("text_index")
    if not isinstance(rows, list) or type(text_index) is not int or text_index <= 0:
        return [], line_start
    current = rows[text_index]
    current_style = current.get("glyph_style")
    expected_right = line_start
    pieces: list[str] = []
    total_units = 0
    for previous_index in range(text_index - 1, -1, -1):
        if previous_index >= len(rows):
            break
        previous = rows[previous_index]
        if not isinstance(previous, dict) or not _same_shaped_style(current_style, previous.get("glyph_style")):
            break
        characters = previous.get("characters")
        if not isinstance(characters, list) or not characters:
            break
        collected: list[tuple[float, str]] = []
        right = expected_right
        for character in reversed(characters):
            boxes = character.get("boxes")
            if not isinstance(boxes, list) or len(boxes) != 1 or len(boxes[0]) != 4:
                break
            x, y, width, _height = boxes[0]
            character_value = str(character["character"])
            if (
                not math.isfinite(x)
                or not math.isfinite(y)
                or not math.isfinite(width)
                or width < 0
                or (width == 0 and character_value.isspace())
                or abs(y - line_top) > 1 / 64
                or x + width > right + 1 / 8
                or right - (x + width) > 1 / 8
            ):
                break
            collected.append((x, character_value))
            right = x
        if not collected:
            break
        piece = "".join(value for _x, value in reversed(collected))
        if any(value in {"\n", "\r"} for value in piece):
            break
        units = len(piece.encode("utf-16-le")) // 2
        if total_units + units > 4096:
            break
        pieces.insert(0, piece)
        total_units += units
        expected_right = right
    return pieces, expected_right


def _composited_ancestor_box(style: Any) -> list[float] | None:
    """Return the nearest transformed native ancestor layer box, when present.

    Chrome paints text inside a transformed ancestor in a composited layer
    with grayscale antialiasing. Reproduce that bounded layer origin so the
    independent Source screenshot uses the same paint path and subpixel phase.
    """
    if not isinstance(style, dict):
        return None
    effects = style.get("effects")
    if not isinstance(effects, list):
        return None
    for effect in effects:
        if not isinstance(effect, dict):
            continue
        transform = effect.get("transform")
        if not isinstance(transform, str) or transform in {"", "none"}:
            continue
        box = effect.get("box")
        if (
            isinstance(box, list)
            and len(box) == 4
            and all(type(value) in {int, float} and math.isfinite(value) for value in box)
            and box[2] > 0
            and box[3] > 0
        ):
            return [float(value) for value in box]
    return None


def _table_cell_border(profile: dict[str, Any]) -> tuple[float, str] | None:
    """Read the finite inset table-cell border modelled by Source CSS."""
    css = profile.get("stylesheet_text")
    if not isinstance(css, str):
        return None
    cleaned = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    modelled: tuple[float, str] | None = None
    for match in re.finditer(r"(?:^|\})\s*th\s*,\s*td\s*\{([^{}]*)\}", cleaned):
        for declaration in match[1].split(";"):
            if ":" not in declaration:
                continue
            key, value = declaration.split(":", 1)
            if key.strip().lower() != "box-shadow":
                continue
            shadow = re.fullmatch(
                r"inset\s+0(?:px)?\s+0(?:px)?\s+0(?:px)?\s+([0-9]+(?:\.[0-9]+)?)px\s+(#[0-9a-fA-F]{6})",
                value.strip(),
            )
            if shadow is None:
                return None
            width = float(shadow[1])
            if not math.isfinite(width) or not 0 < width <= 4:
                return None
            candidate = (width, _color(shadow[2]))
            if modelled is not None and modelled != candidate:
                return None
            modelled = candidate
    return modelled


def _table_cell_border_backgrounds(dom: dict[str, Any], profile: dict[str, Any], width: int, height: int) -> list[str]:
    """Repaint Source-admitted table-cell inset borders from native geometry."""
    border = _table_cell_border(profile)
    if border is None:
        return []
    tables = dom.get("tables")
    if not isinstance(tables, list) or len(tables) > 1024:
        return []
    border_width, color = border
    pieces: list[str] = []
    cells_seen = 0
    for table in tables:
        if not isinstance(table, dict):
            continue
        clip_left, clip_right = 0.0, float(width)
        allocation = table.get("allocation")
        if isinstance(allocation, dict):
            container = allocation.get("container")
            if isinstance(container, dict):
                box = container.get("box")
                if (
                    isinstance(box, list)
                    and len(box) == 4
                    and all(type(value) in {int, float} and math.isfinite(value) for value in box)
                    and box[2] > 0
                ):
                    clip_left = max(clip_left, float(box[0]))
                    clip_right = min(clip_right, float(box[0] + box[2]))
        if clip_right <= clip_left:
            continue
        rows = table.get("rows")
        if not isinstance(rows, list) or len(rows) > 4096:
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            cells = row.get("cells")
            if not isinstance(cells, list) or len(cells) > 256:
                continue
            for cell in cells:
                if not isinstance(cell, dict) or cell.get("hidden"):
                    continue
                box = cell.get("box")
                if not (
                    isinstance(box, list)
                    and len(box) == 4
                    and all(type(value) in {int, float} and math.isfinite(value) for value in box)
                    and box[2] > 0
                    and box[3] > 0
                ):
                    continue
                cells_seen += 1
                if cells_seen > 10000:
                    raise ValueError("table-cell border geometry exceeds its finite bound")
                x, y, cell_width, cell_height = (float(value) for value in box)
                if x + cell_width <= clip_left or x >= clip_right:
                    continue
                rectangles = (
                    (x, y, x + cell_width, y + border_width),
                    (x, y + cell_height - border_width, x + cell_width, y + cell_height),
                    (x, y, x + border_width, y + cell_height),
                    (x + cell_width - border_width, y, x + cell_width, y + cell_height),
                )
                for left, top, right, bottom in rectangles:
                    left = max(left, clip_left, 0.0)
                    right = min(right, clip_right, float(width))
                    top = max(top, 0.0)
                    bottom = min(bottom, float(height))
                    if right <= left or bottom <= top:
                        continue
                    pieces.append(
                        f'<div style="position:absolute;left:{left}px;top:{top}px;'
                        f'width:{right - left}px;height:{bottom - top}px;background:{color}"></div>'
                    )
    return pieces


def _adjust_soft_wrap_shaped_run(shaped: dict[str, Any], box: list[float], px: float) -> dict[str, Any]:
    """Keep a collapsed soft-wrap space as transparent Shaping context only.

    Chrome sometimes applies the following space's kerning pair to a glyph at a
    soft wrap and sometimes lays the space out without that pair. The native
    character box decides which physical result the candidate actually received;
    never infer it from a platform name or font size. A soft-wrapped space is
    collapsed in the candidate, so the reference never paints it.
    """
    if not (shaped.get("soft_wrap_context") and shaped.get("trailing_context")):
        return shaped
    context = str(shaped["trailing_context"])
    context_units = len(context.encode("utf-16-le")) // 2
    total_units = len(shaped["text"].encode("utf-16-le")) // 2
    visible_units = total_units - context_units
    visible_glyphs = [glyph for glyph in shaped["glyphs"] if glyph["source_cluster"] < visible_units]
    scale = px / float(shaped["units_per_em"])
    predicted_with_context = sum(float(glyph["x_advance_units"]) for glyph in visible_glyphs) * scale
    if not visible_glyphs or abs(box[2] - predicted_with_context) <= max(2, len(shaped["glyphs"])) / 64:
        return shaped
    adjustment = round((box[2] - predicted_with_context) / scale)
    adjusted_glyphs = [{**glyph} for glyph in visible_glyphs]
    adjusted_glyphs[-1]["x_advance_units"] = adjusted_glyphs[-1]["x_advance_units"] + adjustment
    return {
        **{key: value for key, value in shaped.items() if key not in {"trailing_context", "soft_wrap_context"}},
        "text": shaped["text"][: -len(context)],
        "glyphs": adjusted_glyphs,
    }


def _source_text_flow(style: dict[str, Any], width: int) -> str:
    """Match the candidate line's wrapping/shaping break opportunities.

    Absolute reference lines never wrap (max-content width), but Chrome
    segments shaping runs by white-space/break rules. Reproducing those rules
    keeps individual glyph origins and advance boxes identical to the page.
    """
    ancestry = set(style["original_ancestry"])
    code = "Code" in ancestry or "CodeBlock" in ancestry
    table_head = "TableHead" in ancestry or "TableRowHead" in ancestry
    if code and table_head:
        if width <= 600:
            flow = "white-space:normal;overflow-wrap:anywhere;word-break:break-word;"
        else:
            flow = "white-space:nowrap;overflow-wrap:normal;word-break:normal;"
        return flow + "hyphens:manual;"
    if code:
        return "white-space:pre-wrap;overflow-wrap:anywhere;word-break:break-word;hyphens:manual;"
    if any(tag.startswith("Header:") for tag in ancestry) or "Link" in ancestry or "Table" in " ".join(ancestry):
        return "white-space:normal;overflow-wrap:anywhere;word-break:normal;hyphens:auto;"
    return "white-space:normal;overflow-wrap:break-word;word-break:normal;hyphens:auto;"


def build_source_shaped_scene(
    source: dict[str, Any],
    dom: dict[str, Any],
    contours: list[dict[str, Any]],
    *,
    deadline: float,
    observer_script: str,
    scene_schema: str,
    candidate_pixels: bytes | None = None,
) -> tuple[dict[str, Any], bytes]:
    """Reference words retain true ligatures/kerning/combining and exact bytes."""
    remaining_seconds(deadline)
    mapping = map_source_character_runs(source, dom)
    profile = source["source_style_profile"]
    body_color = _color(profile["authored_rules"]["body"].get("background-color"))
    mapped_by_run: dict[str, list[dict[str, Any]]] = {}
    for mapped in mapping["characters"]:
        mapped_by_run.setdefault(mapped["source_run_id"], []).append(mapped)
    candidate_image = None
    candidate_grayscale: dict[int, bool | None] = {}
    if candidate_pixels is not None:
        from io import BytesIO

        from PIL import Image
        from infrastructure.reporting.native_format_html_text_paint import candidate_text_grayscale

        with Image.open(BytesIO(candidate_pixels)) as image:
            candidate_image = image.convert("RGB")
    source_runs = {run["source_id"]: run for run in source["runs"]}
    width, height = dom["width"], max(900, dom["height"])
    if width not in {390, 1280} or type(height) is not int or not 0 < height <= 250000:
        raise ValueError("Source contextual scene exceeds the original finite viewport")
    glyphs = []
    lines: list[list[dict[str, Any]]] = []
    line_order: list[tuple[int, int]] = []
    backgrounds = []
    previous: tuple[int, int, float, str] | None = None
    faces = []
    complete_outlines = []
    blockers = list(mapping["blockers"])
    calibrated_runtime = source.get("calibrated_runtime")
    if not calibrated_runtime or dom.get("paint_runtime") != calibrated_runtime:
        blockers.append("candidate paint lacks the independently calibrated renderer and loaded dependencies")
    placed: set[str] = set()
    for font_index, font in enumerate(contours):
        remaining_seconds(deadline)
        if font.get("digest") != canonical_digest({key: value for key, value in font.items() if key != "digest"}):
            raise ValueError("Source contextual scene received changed complete font contours")
        shaped_runs = font.get("shaped_runs", [])
        if not shaped_runs:
            continue
        complete_outlines.append(
            {
                "postscript_name": font["postscript_name"],
                "glyphs": font["shaped_outlines"],
            }
        )
        raw = base64.b64decode(font["font_data_base64"], validate=True)
        if len(raw) > 32 * 1024 * 1024 or hashlib.sha256(raw).hexdigest() != font["font_sha256"]:
            raise ValueError("Source contextual reference exact font buffer changed")
        if raw.startswith(b"ttcf"):
            blockers.append(
                font["postscript_name"]
                + ": reference FontFace collection selection needs exact exported face-byte custody"
            )
            continue
        alias = "SourceFont" + str(font_index)
        faces.append(
            {
                "family": alias,
                "weight": str(font["weight_class"]),
                "style": "italic" if font["italic"] else "normal",
                "sha256": font["font_sha256"],
                "bytes": len(raw),
                "data": font["font_data_base64"],
            }
        )
        for shaped in shaped_runs:
            remaining_seconds(deadline)
            original = source_runs[shaped["source_run_id"]]
            style = original["source_style"]
            if (
                style["expected_postscript_name"] != font["postscript_name"]
                or style["font_weight"] != str(font["weight_class"])
                or (style["font_style"] == "italic") != font["italic"]
            ):
                raise ValueError("independent physical Source font differs from original authored style")
            rows = [
                row
                for row in mapped_by_run.get(shaped["source_run_id"], [])
                if shaped["source_start"] <= row["source_character_offset"] < shaped["source_end"]
            ]
            if not rows or any(len(row["boxes"]) != 1 for row in rows):
                blockers.append(shaped["source_id"] + ": Source contextual line lacks complete unique placement")
                continue
            boxes = [row["boxes"][0] for row in rows]
            for row in rows:
                if row["source_id"] in placed:
                    raise ValueError("Source shaped lines repeat a character placement")
                placed.add(row["source_id"])
            left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
            right, bottom = (
                max(box[0] + box[2] for box in boxes),
                max(box[1] + box[3] for box in boxes),
            )
            box = [left, top, right - left, bottom - top]
            px = style.get("independent_font_px")
            if px is None:
                blockers.append(shaped["source_id"] + ": independent Source writer/UA font size is unavailable")
                continue
            if (
                type(px) not in {int, float}
                or not math.isfinite(px)
                or not 0 < px <= 128
                or any(not math.isfinite(value) for value in box)
            ):
                raise ValueError("Source contextual line exceeds its original finite font/geometry bound")
            if shaped.get("soft_wrap_context") and shaped.get("trailing_context"):
                shaped = _adjust_soft_wrap_shaped_run(shaped, box, px)
            background = _color(style["authored_background"])
            # Paint the shared paper once. Opaque boxes around each Text
            # node would clip adjacent subscript and superscript outlines.
            padded = any(tag in {"CodeBlock", "TableHead", "TableRowHead"} for tag in style["original_ancestry"])
            backing = "transparent" if padded or background == body_color else background
            decoration = text_decoration_css(style)
            css = (
                f"font-family:{alias};font-size:{px}px;font-weight:{style['font_weight']};"
                f"font-style:{style['font_style']};color:{_color(style['authored_color'])};"
                f"background:{backing};{decoration}{_source_text_flow(style, width)}"
            )
            if "Code" in style["original_ancestry"] and not padded:
                # Inline code has a separate rounded paper edge. Recreate
                # it from the admitted rule before locating its text range.
                code = profile["authored_rules"]["code"]
                if code.get("padding") != "2px 4px" or code.get("border-radius") != "3px":
                    raise ValueError("Source inline code needs its exact padding and corner radius")
                css += ";padding:2px 4px;border-radius:3px;"
                run_text = source_runs[shaped["source_run_id"]]["text"]
                # CSS slices a wrapped inline box at line breaks: intermediate
                # fragments have no padding or rounded corner on the break side.
                if shaped["source_start"] > 0:
                    css += "padding-left:0;border-top-left-radius:0;border-bottom-left-radius:0;"
                if shaped["source_end"] < len(run_text):
                    css += "padding-right:0;border-top-right-radius:0;border-bottom-right-radius:0;"
            # Match the native line box metrics used by the candidate DOM's
            # Range boxes. Without the authored/computed line-height, vertical
            # half-leading can round a glyph baseline differently (for example
            # inline math on a wrapped list line) even though the Range boxes
            # were aligned. Keep only a finite CSS line-height literal.
            candidate_style = dom["text"][rows[0]["text_index"]].get("glyph_style")
            if isinstance(candidate_style, dict):
                line_height = candidate_style.get("line_height")
                if isinstance(line_height, str) and re.fullmatch(r"normal|[0-9]+(?:\.[0-9]+)?px", line_height):
                    if line_height == "normal" or (
                        math.isfinite(float(line_height[:-2])) and 0 < float(line_height[:-2]) <= 10000
                    ):
                        if not css.endswith(";"):
                            css += ";"
                        css += f"line-height:{line_height};"
            # Chrome rounds at Text boundaries. Preserve the actual boundary
            # while deriving all words and styling from Source independently.
            first, last = rows[0], rows[-1]
            line_prefix = ""
            line_target = None
            line_leading_context: list[str] = []
            line_leading_glyphs = 0
            if (first["text_index"], first["character_index"], top, css) != previous:
                before = dom["text"][first["text_index"]]["characters"][: first["character_index"]]
                line_prefix, line_target = _leading_space_context(before, line_top=top, line_left=box[0])
                before_prefix = all(item["character"] == " " for item in before) and all(
                    len(item["boxes"]) == 1 for item in before
                )
                if not before or before_prefix:
                    line_content_start = line_target[0] if line_prefix and line_target is not None else box[0]
                    line_leading_context, context_start = _leading_line_context(
                        dom,
                        first,
                        line_top=top,
                        line_start=line_content_start,
                    )
                    if line_leading_context:
                        line_target = [context_start, top]
                        line_leading_glyphs = sum(len(piece.encode("utf-16-le")) // 2 for piece in line_leading_context)
                lines.append([])
                line_order.append((first["text_index"], first["character_index"]))
            # Keep contiguous Source runs in the same Text node and style in
            # one shaping run even when punctuation directly abuts the next
            # run (for example quotation marks or a following period). Chrome
            # shapes the whole Text node together; splitting here changes
            # kerning and subpixel glyph origins for otherwise equal boxes.
            context_units = len((shaped.get("trailing_context") or "").encode("utf-16-le")) // 2
            previous = (
                last["text_index"],
                last["character_index"] + 1 + context_units,
                top,
                css,
            )
            if padded:
                # Both pre and th paint the padding beyond their Text
                # ranges. Cover every outline region's two-pixel margin with
                # a device-pixel-aligned slab so glyph antialiasing never
                # blends against the page background at fractional bounds.
                slab_left = math.floor(left - 6)
                slab_top = math.floor(top - 6)
                slab_right = math.ceil(left + box[2] + 6)
                slab_bottom = math.ceil(top + box[3] + 6)
                backgrounds.append(
                    f'<div style="position:absolute;left:{slab_left}px;top:{slab_top}px;'
                    f"width:{slab_right - slab_left}px;height:{slab_bottom - slab_top}px;"
                    f'background:{background}"></div>'
                )
            entry = {
                "source_id": shaped["source_id"],
                "reference_line": len(lines) - 1,
                "reference_css": css,
                "character": shaped["text"],
                "box": box,
                "font_px": px,
                "postscript_name": font["postscript_name"],
                "font_sha256": font["font_sha256"],
                "font_contour_digest": font["digest"],
                "shaped_run": shaped,
                "source_style": style,
                "reference_font_family": alias,
            }
            layer = _composited_ancestor_box(candidate_style)
            if layer is not None and candidate_image is not None:
                text_index = rows[0]["text_index"]
                if text_index not in candidate_grayscale:
                    candidate_grayscale[text_index] = candidate_text_grayscale(candidate_image, dom["text"][text_index])
                if candidate_grayscale[text_index] is False:
                    layer = None
            if layer is not None:
                entry["line_layer"] = layer
            if line_prefix:
                entry["line_prefix"] = line_prefix
            if line_target is not None:
                entry["line_target"] = line_target
            if line_leading_context:
                entry["leading_context"] = line_leading_context
                entry["leading_glyphs"] = line_leading_glyphs
            glyphs.append(entry)
            glyphs[-1]["source_background"] = background
            lines[-1].append(glyphs[-1])
    backgrounds.extend(_table_cell_border_backgrounds(dom, profile, width, height))
    head, equations, plan, missing = equation_scene(source, dom, deadline=deadline)
    tasks = mapping.get("tasks", [])
    blockers.extend(missing)
    # Paint in document order, not font-group order: adjacent runs of different
    # faces overlap their padding/background and antialias fringes exactly as
    # their Text nodes appear in the candidate document.
    ordered_indices = sorted(range(len(lines)), key=lambda index: line_order[index])
    lines = [lines[index] for index in ordered_indices]
    glyphs = []
    for line_number, line in enumerate(lines):
        for entry in line:
            entry["reference_line"] = line_number
            glyphs.append(entry)
    inline_boxes: list[tuple[float, float]] = []
    for key in ("math", "images"):
        for item in dom.get(key) or []:
            inline_box = item.get("box") if isinstance(item, dict) else None
            if (
                isinstance(inline_box, list)
                and len(inline_box) == 4
                and all(type(value) in {int, float} and math.isfinite(value) for value in inline_box)
                and inline_box[2] > 0
                and inline_box[3] > 0
            ):
                inline_boxes.append((float(inline_box[1]), float(inline_box[1] + inline_box[3])))
    line_tops: list[list[float]] = []
    for line in lines:
        content_top = min(entry["box"][1] for entry in line)
        content_bottom = max(entry["box"][1] + entry["box"][3] for entry in line)
        line_tops.append(
            sorted(
                {
                    inline_top
                    for inline_top, inline_bottom in inline_boxes
                    if inline_top < content_bottom and inline_bottom > content_top
                }
            )
        )
    markup = "".join(
        line_markup(
            line,
            prefix=line[0].get("line_prefix", ""),
            target=[line[0]["box"][0], line[0]["box"][1]],
            leading_context=line[0].get("leading_context"),
            layer=line[0].get("line_layer"),
            inline_tops=tops,
        )
        for line, tops in zip(lines, line_tops, strict=True)
    )
    body = (
        f'<!doctype html><html><head><meta charset="utf-8"><style>'
        f"html,body{{margin:0;padding:0;width:{width}px;height:{height}px;background:{body_color};overflow:visible;"
        "text-rendering:optimizeLegibility}"
        "[data-source-line]{position:absolute;left:0;top:0;width:max-content;white-space:normal;font-kerning:normal;"
        "font-variant-ligatures:normal;font-synthesis:none;letter-spacing:normal;word-spacing:0px;"
        "text-transform:none;text-shadow:none;text-rendering:optimizeLegibility;direction:ltr;"
        "writing-mode:horizontal-tb;line-height:normal}"
        "i{display:inline-block;width:0;height:0;padding:0;margin:0;vertical-align:baseline}"
        f"</style><script>globalThis.__native_source_font_buffers={json.dumps(faces, separators=(',', ':'))};"
        f"</script>{head}</head><body>{''.join(backgrounds)}{markup}{equations}{task_markup(tasks)}</body></html>"
    ).encode()
    if len(placed) != len(mapping["characters"]) or not glyphs:
        blockers.append("complete contextual placements for every mapped Source character are required")
    base = {
        "schema_version": scene_schema,
        "projection": "source-contextual-lines-v1",
        "paint_runtime": calibrated_runtime,
        "source_digest": source["digest"],
        "width": width,
        "height": height,
        "scene_sha256": hashlib.sha256(body).hexdigest(),
        "observer_sha256": hashlib.sha256(observer_script.encode()).hexdigest(),
        "glyphs": glyphs,
        "source_occurrences": len(mapping["characters"]),
        **({"navigation": mapping["navigation"]} if "navigation" in mapping else {}),
        "font_buffers": [{key: value for key, value in face.items() if key != "data"} for face in faces],
        "equations": plan,
        "tasks": tasks,
        "complete_outlines": complete_outlines,
        "findings": mapping["findings"],
        "blockers": blockers,
    }
    return {**base, "digest": canonical_digest(base)}, body


def inspect_source_shaped_ink(
    scene: dict[str, Any],
    reference_dom: dict[str, Any],
    reference_png: bytes,
    candidate_png: bytes,
    *,
    deadline: float,
) -> dict[str, Any]:
    """Compare complete independently shaped outline regions, never bbox contrast."""
    from PIL import Image, ImageChops

    remaining_seconds(deadline)
    if scene["digest"] != canonical_digest({key: value for key, value in scene.items() if key != "digest"}):
        raise ValueError("Source contextual scene changed")
    actual_buffers = reference_dom.get("source_font_buffers")
    if actual_buffers != scene["font_buffers"]:
        raise ValueError(
            "actual Source reference FontFace(ArrayBuffer) consumption differs from exact physical font bytes"
        )
    rows = reference_dom.get("text")
    if (
        reference_dom.get("ready") != "complete"
        or reference_dom.get("width") != scene["width"]
        or not isinstance(rows, list)
    ):
        raise ValueError("actual Source contextual reference omitted complete original line occurrences")
    if max(len(reference_png), len(candidate_png)) > 64 * 1024 * 1024:
        raise ValueError("Source contextual raster exceeds its original finite byte bound")
    findings = list(scene["findings"])
    blockers = list(scene["blockers"])
    line_members: dict[int, list[str]] = {}
    for entry in scene["glyphs"]:
        line = entry.get("reference_line")
        if type(line) is int:
            line_members.setdefault(line, []).append(entry["source_id"])
    # A non-final run in a line is shaped together with the following run's
    # adjacent glyph. Its HarfBuzz probe has no trailing context for a
    # non-space neighbour, so browser Range width can legitimately include a
    # kerning pair across that boundary that the isolated probe cannot see.
    nonfinal_without_context = {source_id for source_ids in line_members.values() for source_id in source_ids[:-1]}
    if not scene.get("paint_runtime") or reference_dom.get("paint_runtime") != scene["paint_runtime"]:
        blockers.append("Source glyph reference and calibrated browser have different loaded paint dependencies")
    observations = []
    # Keep the full digest on every run while hashing each physical face once
    # per inspection. Never share this index with another artifact or replay.
    faces = {}
    for face in scene["complete_outlines"]:
        outlines = {row["glyph_id"]: row for row in face["glyphs"]}
        if face["postscript_name"] in faces or len(outlines) != len(face["glyphs"]):
            raise ValueError("Source contextual outline identity is ambiguous")
        faces[face["postscript_name"]] = outlines, canonical_digest(face["glyphs"])

    def difference_count(first: Image.Image, second: Image.Image, tolerance: int) -> int:
        red, green, blue = ImageChops.difference(first, second).split()
        maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        return sum(maximum.histogram()[tolerance + 1 :])

    with (
        Image.open(BytesIO(reference_png)) as reference,
        Image.open(BytesIO(candidate_png)) as candidate,
    ):
        if reference.size != candidate.size or reference.size != (
            scene["width"],
            scene["height"],
        ):
            raise ValueError("actual Source contextual native viewport changed")
        expected_pixels, actual_pixels = (
            reference.convert("RGB"),
            candidate.convert("RGB"),
        )
        math_ink, math_findings = compare_equations(
            scene.get("equations", []),
            reference_dom.get("equationPaint"),
            expected_pixels,
            actual_pixels,
            deadline=deadline,
        )
        findings.extend(math_findings)
        findings.extend(inspect_task_ink(scene.get("tasks", []), expected_pixels, actual_pixels))
        for source, actual, native_fonts, expected_count in observed_segments(scene["glyphs"], rows):
            remaining_seconds(deadline)
            if actual["source_id"] != source["source_id"] or actual["text"] != source["character"]:
                raise ValueError("actual Source contextual native reference reordered original text")
            if len(native_fonts) != 1 or native_fonts[0]["postScriptName"] != source["postscript_name"]:
                raise ValueError("actual Source contextual reference selected a different physical font")
            shaped = source["shaped_run"]
            count = len(shaped["glyphs"])
            if (
                not count
                or native_fonts[0].get("isCustomFont") is not True
                or type(native_fonts[0].get("glyphCount")) is not int
                or native_fonts[0]["glyphCount"] != expected_count
            ):
                findings.append({"code": "html.glyph.source-contextual-face", "source_id": source["source_id"]})
            # Check the independent advance in addition to both observed
            # ranges and every resulting outline below.
            scale = source["font_px"] / shaped["units_per_em"]
            # The range ends before the shaping-only boundary space. Keep
            # that space in both HarfBuzz and Chrome, including the CDP count.
            context = shaped.get("trailing_context") or ""
            visible = shaped["glyphs"]
            if context:
                character_units = len(source["character"].encode("utf-16-le")) // 2
                context_units = len(context.encode("utf-16-le")) // 2
                visible_units = character_units - context_units
                if not source["character"].endswith(context) or not visible_units > 0:
                    raise ValueError("Source kerning context lost its final space cluster")
                expected_cluster = visible_units
                visible = [g for g in visible if g["source_cluster"] < visible_units]
                if not visible or not any(g["source_cluster"] >= expected_cluster for g in shaped["glyphs"]):
                    raise ValueError("Source kerning context lost its final space cluster")
            predicted = sum(g["x_advance_units"] for g in visible) * scale
            # Per-character DOM boxes are snapped independently, while the
            # line Range accumulates subpixel origins across its glyphs.
            geometry_tolerance = max(2, expected_count) / 64
            check_predicted = bool(context) or source["source_id"] not in nonfinal_without_context
            if (
                any(not math.isfinite(v) for v in (*actual["box"], *actual["baseline"]))
                or any(abs(a - b) > geometry_tolerance for a, b in zip(actual["box"], source["box"], strict=True))
                or (check_predicted and not _advance_matches(actual["box"][2], predicted, len(visible)))
            ):
                findings.append(
                    {
                        "code": "html.glyph.source-contextual-advance",
                        "source_id": source["source_id"],
                        "candidate": source["box"],
                        "reference": actual["box"],
                        "predicted_width": predicted,
                    }
                )
            outlines, outlines_digest = faces[source["postscript_name"]]
            pen_x = pen_y = 0
            regions = []
            for glyph in visible:
                outline = outlines[glyph["glyph_id"]]
                bounds = outline["bounds_units"]
                if bounds:
                    x0, y0, x1, y1 = bounds
                    x = actual["baseline"][0] + (pen_x + glyph["x_offset_units"]) * scale
                    y = actual["baseline"][1] - (pen_y + glyph["y_offset_units"]) * scale
                    regions.append(
                        (
                            math.floor(x + x0 * scale) - 2,
                            math.floor(y - y1 * scale) - 2,
                            math.ceil(x + x1 * scale) + 2,
                            math.ceil(y - y0 * scale) + 2,
                        )
                    )
                pen_x += glyph["x_advance_units"]
                pen_y += glyph["y_advance_units"]
            color = source["source_background"]
            if color.startswith("#"):
                background_rgb = tuple(int(color[index : index + 2], 16) for index in (1, 3, 5))
            else:
                background_rgb = (255, 255, 255) if color == "white" else (0, 0, 0)
            changed = compared = ink = 0
            for left, top, right, bottom in regions:
                if left < 0 or top < 0 or right > reference.width or bottom > reference.height:
                    findings.append(
                        {
                            "code": "html.glyph.source-contextual-outline-crop",
                            "source_id": source["source_id"],
                        }
                    )
                    continue
                remaining_seconds(deadline)
                box = left, top, right, bottom
                expected = expected_pixels.crop(box)
                observed = actual_pixels.crop(box)
                compared += expected.width * expected.height
                ink += difference_count(expected, Image.new("RGB", expected.size, background_rgb), 0)
                changed += difference_count(expected, observed, 2)
            if not regions or not ink:
                findings.append(
                    {
                        "code": "html.glyph.source-contextual-no-outline",
                        "source_id": source["source_id"],
                    }
                )
            if changed:
                findings.append(
                    {
                        "code": "html.glyph.source-contextual-ink",
                        "source_id": source["source_id"],
                    }
                )
            observations.append(
                {
                    "source_id": source["source_id"],
                    "font_sha256": source["font_sha256"],
                    "complete_shaped_outlines_digest": outlines_digest,
                    "source_advance_px": predicted,
                    "native_advance_px": actual["box"][2],
                    "reference_line": source.get("reference_line"),
                    "native_line_glyphs": native_fonts[0].get("glyphCount"),
                    "source_segment_glyphs": count,
                    "pixels_compared": compared,
                    "source_reference_ink_pixels": ink,
                    "pixels_over_error_2": changed,
                }
            )
    base = {
        "scene_digest": scene["digest"],
        "glyphs": observations,
        "equations": math_ink,
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }
    return {**base, "digest": canonical_digest(base)}
