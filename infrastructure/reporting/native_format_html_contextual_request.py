"""Source-derived styled text segments for genuine physical font/shaper probes."""

from __future__ import annotations

from typing import Any

from infrastructure.reporting.native_format_html_source_metadata import (
    remaining_seconds,
)


def _same_shaping_font(first: dict[str, Any], second: dict[str, Any]) -> bool:
    left, right = first.get("glyph_style"), second.get("glyph_style")
    if not isinstance(left, dict) or not isinstance(right, dict):
        return True
    keys = (
        "font_family",
        "font_size",
        "font_weight",
        "font_style",
        "font_stretch",
        "font_features",
        "font_kerning",
        "font_ligatures",
        "font_variations",
        "letter_spacing",
        "word_spacing",
    )
    return all(left.get(key) == right.get(key) for key in keys)


def _inline_space(run: dict[str, Any], last: dict[str, Any], dom: dict[str, Any]) -> str:
    """Return shaped trailing context for an authored adjacent separator/character."""
    offset = last["source_character_offset"]
    inside_run_space = offset + 1 < len(run["text"]) and run["text"][offset + 1].isspace()
    if not inside_run_space and offset != len(run["text"]) - 1:
        return ""
    nodes = dom.get("text")
    if not isinstance(nodes, list) or not 0 <= last["text_index"] < len(nodes):
        return ""
    current = nodes[last["text_index"]]
    native = current["characters"]
    position = last["character_index"] + 1
    last_box = last["boxes"][0]
    if position < len(native):
        if native[position]["character"] not in {" ", "\n", "\t"}:
            return ""
        if not inside_run_space and not run.get("following_space"):
            return ""
        boxes = native[position]["boxes"]
        # A space collapsed at the end of a line still participates in
        # Chrome's shaping/kerning of the preceding glyph (for example L +
        # space or A + space). A soft-wrapped space emits zero-width boxes on
        # both lines and is excluded from the preceding line's shaped run, so
        # it must not remain as kerning context here; compile_contextual_font_request
        # separately observes that wrapped case so its occasional kerning can be
        # matched only when the candidate actually shaped it that way.
        same_line = [box for box in boxes if len(box) == 4 and abs(box[1] - last_box[1]) <= 1 / 64 and box[2] >= 0]
        if len(same_line) == 1 and (len(boxes) == 1 or same_line[0][2] > 0):
            return " "
        return ""
    # Chrome shapes adjacent inline formatting runs together when the font is
    # identical. Preserve that following character as hidden trailing context
    # so cross-run kerning (for example a link followed by a period) matches
    # the native page without painting the next run's glyph in this style.
    following_index = last["text_index"] + 1
    if following_index >= len(nodes):
        return ""
    following = nodes[following_index]
    characters = following.get("characters")
    if not isinstance(characters, list) or not characters:
        return ""
    first = characters[0]
    boxes = first["boxes"]
    if (
        len(boxes) != 1
        or boxes[0][2] < 0
        or str(first["character"]) in {"\n", "\r"}
        or abs(boxes[0][1] - last_box[1]) > 1 / 64
        or abs(boxes[0][0] - (last_box[0] + last_box[2])) > 1 / 2
        or not _same_shaping_font(current, following)
    ):
        return ""
    return str(first["character"])


def _soft_wrap_space(run: dict[str, Any], last: dict[str, Any], dom: dict[str, Any]) -> bool:
    """Detect a whitespace separator that Chrome soft-wrapped across two lines."""
    if last["source_character_offset"] != len(run["text"]) - 1 or not run.get("following_space"):
        return False
    nodes = dom.get("text")
    if not isinstance(nodes, list) or not 0 <= last["text_index"] < len(nodes):
        return False
    native = nodes[last["text_index"]]["characters"]
    position = last["character_index"] + 1
    if position >= len(native) or native[position]["character"] not in {" ", "\n", "\t"}:
        return False
    last_box = last["boxes"][0]
    boxes = native[position]["boxes"]
    same_line = [box for box in boxes if len(box) == 4 and abs(box[1] - last_box[1]) <= 1 / 64 and box[2] >= 0]
    return len(boxes) > 1 and len(same_line) == 1 and same_line[0][2] == 0


def _space_shares_paint(last: dict[str, Any], dom: dict[str, Any]) -> bool:
    """Whether a trailing space remains inside the same decorated inline role."""
    nodes = dom.get("text")
    if not isinstance(nodes, list) or not 0 <= last["text_index"] < len(nodes):
        return False
    current = nodes[last["text_index"]]
    style = current.get("glyph_style")
    if not isinstance(style, dict) or not style.get("inline_roles"):
        return False
    roles = style["inline_roles"]
    characters = current.get("characters")
    if not isinstance(characters, list):
        return False
    position = last["character_index"] + 1
    if position < len(characters):
        return True
    following_index = last["text_index"] + 1
    if following_index >= len(nodes):
        return False
    following_style = nodes[following_index].get("glyph_style")
    return isinstance(following_style, dict) and following_style.get("inline_roles") == roles


def _space_paints_on_line(last: dict[str, Any], dom: dict[str, Any]) -> bool:
    """Return whether a trailing space is rendered on this candidate text row.

    A line-wrap/collapsed space has zero extent, and a space at the start of the
    following DOM text row belongs to that row's own painted run. Treat both as
    shaping context only, never as a visible trailing glyph that extends
    underline/background paint across a DOM-node boundary.
    """
    nodes = dom.get("text")
    if not isinstance(nodes, list) or not 0 <= last["text_index"] < len(nodes):
        return False
    native = nodes[last["text_index"]]["characters"]
    position = last["character_index"] + 1
    if position >= len(native):
        return False
    item = native[position]
    if item.get("character") not in {" ", "\n", "\t"}:
        return False
    last_box = last["boxes"][0]
    boxes = item.get("boxes")
    if not isinstance(boxes, list):
        return False
    return any(len(box) == 4 and abs(box[1] - last_box[1]) <= 1 / 64 and box[2] > 0 for box in boxes)


def compile_contextual_font_request(
    source: dict[str, Any],
    dom: dict[str, Any],
    mapping: dict[str, Any],
    *,
    deadline: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Use original ancestry for expected faces; native rows supply placement only.

    Whole original text is shaped within native line segments. The text and its
    style come from current Source. Choosing line placement does not admit the
    document's independently required layout/wrapping/UA calibration gates.
    """
    fonts: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, Any]] = []
    blockers: list[str] = []
    calibrated = source.get("calibrated_runtime")
    if calibrated is not None and dom.get("paint_runtime") != calibrated:
        blockers.append("candidate paint runtime differs from the independently calibrated browser")
    mapped_by_run: dict[str, list[dict[str, Any]]] = {}
    for row in mapping["characters"]:
        mapped_by_run.setdefault(row["source_run_id"], []).append(row)
    for run in source["runs"]:
        remaining_seconds(deadline)
        rows = mapped_by_run.get(run["source_id"], [])
        if not rows:
            continue
        style = run["source_style"]
        expected = style["expected_postscript_name"]
        if expected is None:
            blockers.extend(style["blockers"])
            continue
        segments: list[list[dict[str, Any]]] = []
        for row in rows:
            native = dom["text"][row["text_index"]]
            actual_style = native.get("glyph_style", {})
            expected_px = style.get("independent_font_px")
            if type(expected_px) not in (float, int):
                blockers.append(
                    row["source_id"] + ": actual independent Source writer/UA font-size calibration is missing"
                )
            elif abs(native["font_px"] - expected_px) > 1 / 64:
                findings.append({"code": "html.glyph.source-authored-font-size", "source_id": row["source_id"]})
            if any(actual_style.get(key) != style[key] for key in ("font_weight", "font_style")) or actual_style.get(
                "inline_roles", {}
            ) != style.get("inline_roles", {}):
                findings.append(
                    {
                        "code": "html.glyph.source-authored-style",
                        "source_id": row["source_id"],
                    }
                )
            actual_fonts = native.get("platform_fonts")
            if not isinstance(actual_fonts, list) or not any(
                face.get("postScriptName") == expected for face in actual_fonts
            ):
                findings.append(
                    {
                        "code": "html.glyph.source-authored-font",
                        "source_id": row["source_id"],
                    }
                )
            elif len(actual_fonts) != 1:
                blockers.append(
                    row["source_id"] + ": aggregate CDP font usage does not attribute each physical text run"
                )
            elif calibrated is not None and actual_fonts[0].get("isCustomFont") is not True:
                findings.append({"code": "html.glyph.source-buffer-font", "source_id": row["source_id"]})
            if len(row["boxes"]) != 1:
                blockers.append(row["source_id"] + ": contextual source placement lacks a unique native line box")
                continue
            if (
                not segments
                or abs(segments[-1][-1]["boxes"][0][1] - row["boxes"][0][1]) > 1 / 64
                or segments[-1][-1]["text_index"] != row["text_index"]
            ):
                segments.append([])
            segments[-1].append(row)
        item = fonts.setdefault(
            expected,
            {
                "postscript_name": expected,
                "characters": "",
                "source_ids": [],
                "contextual_runs": [],
            },
        )
        for index, segment in enumerate(segments):
            start = segment[0]["source_character_offset"]
            end = segment[-1]["source_character_offset"] + 1
            boundary = _inline_space(run, segment[-1], dom)
            soft_wrap_context = False
            if not boundary and _soft_wrap_space(run, segment[-1], dom):
                boundary = " "
                soft_wrap_context = True
            text = run["text"][start:end] + boundary
            if "\n" in text or "\r" in text:
                blockers.append(run["source_id"] + ": a contextual line segment crossed an original hard line break")
                continue
            for character in text:
                if character not in item["characters"]:
                    item["characters"] += character
            identity = run["source_id"] + ":line:" + str(index)
            item["source_ids"].append(identity)
            space_paints = bool(boundary and boundary.isspace() and _space_paints_on_line(segment[-1], dom))
            authored_context = bool(
                boundary
                and not soft_wrap_context
                and space_paints
                and end < len(run["text"])
                and run["text"][end] == boundary
                and boundary.isspace()
            )
            shared_paint_space = bool(
                boundary
                and boundary.isspace()
                and not soft_wrap_context
                and space_paints
                and not authored_context
                and _space_shares_paint(segment[-1], dom)
            )
            item["contextual_runs"].append(
                {
                    "source_id": identity,
                    "source_run_id": run["source_id"],
                    "source_start": start,
                    "source_end": end,
                    **({"trailing_context": boundary} if boundary else {}),
                    **({"paint_context": True} if authored_context or shared_paint_space else {}),
                    **({"soft_wrap_context": True} if soft_wrap_context else {}),
                    "text": text,
                }
            )
    return list(fonts.values()), findings, blockers
