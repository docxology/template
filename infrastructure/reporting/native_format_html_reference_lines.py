"""Bind each Source word to a range of the independently painted physical line."""

from __future__ import annotations

import html
import json
import math
from collections.abc import Iterator
from itertools import groupby
from typing import Any

Row = dict[str, Any]


_PAINT_PROPERTIES = (
    "background",
    "background-",
    "text-decoration",
    "padding",
    "padding-",
    "border-radius",
    "border-top-left-radius",
    "border-top-right-radius",
    "border-bottom-left-radius",
    "border-bottom-right-radius",
)


def _split_reference_css(css_text: str) -> tuple[str, str]:
    """Separate line layout from visible-run paint so hidden context paints nothing."""
    layout: list[str] = []
    paint: list[str] = []
    for declaration in css_text.split(";"):
        declaration = declaration.strip()
        if not declaration:
            continue
        property_name = declaration.split(":", 1)[0].strip().lower()
        target = paint if property_name.startswith(_PAINT_PROPERTIES) else layout
        target.append(declaration + ";")
    return "".join(layout), "".join(paint)


def _white_space(css_text: str) -> str | None:
    value = None
    for declaration in css_text.split(";"):
        declaration = declaration.strip()
        if not declaration or ":" not in declaration:
            continue
        property_name, property_value = declaration.split(":", 1)
        if property_name.strip().lower() == "white-space":
            value = property_value.strip()
    return value


def line_markup(
    words: list[Row],
    *,
    prefix: str = "",
    target: list[float] | None = None,
    leading_context: list[str] | None = None,
    layer: list[float] | None = None,
    inline_tops: list[float] | None = None,
) -> str:
    """Keep shaping context in the line while painting only authored characters."""
    first = words[0]
    if prefix and set(prefix) != {" "}:
        raise ValueError("Source leading context must contain only authored line spaces")
    leading_pieces = list(leading_context or [])
    if any(
        not isinstance(piece, str) or not piece or any(value in {"\n", "\r"} for value in piece)
        for piece in leading_pieces
    ):
        raise ValueError("Source leading shaping context must contain complete single-line text")
    leading_units = sum(len(piece.encode("utf-16-le")) // 2 for piece in leading_pieces)
    if leading_units > 4096:
        raise ValueError("Source leading shaping context exceeds its finite bound")
    leading_attr = f' data-source-leading="{leading_units}"' if leading_units else ""
    leading_html = "".join(
        '<span style="color:transparent;text-decoration:none;background:transparent;white-space:pre">'
        + html.escape(piece)
        + "</span>"
        for piece in leading_pieces
    )
    # Native Range offsets are UTF-16 code units. Retain shaping-only spaces
    # in the font count while excluding them from the visible word boxes.
    segments = []
    for word in words:
        context = word["shaped_run"].get("trailing_context") or ""
        segments.append(
            (
                word["source_id"],
                len(word["character"].encode("utf-16-le")) // 2,
                context,
            )
        )
    ranges = html.escape(json.dumps(segments, separators=(",", ":")), quote=True)
    position = html.escape(json.dumps(target if target is not None else first["box"][:2]), quote=True)
    prefix_attr = f' data-source-prefix="{len(prefix)}"' if prefix else ""
    tops = [
        float(value)
        for value in (inline_tops or [])
        if type(value) in {int, float} and math.isfinite(float(value))
    ]
    if len(tops) != len(inline_tops or []) or any(not math.isfinite(value) for value in tops):
        raise ValueError("Source line inline box tops must be finite native geometry")
    tops_attr = (
        f' data-source-tops="{html.escape(json.dumps(sorted(set(tops)), separators=(",", ":")), quote=True)}"'
        if tops
        else ""
    )
    text = "".join(word["character"] for word in words)
    last_context = words[-1]["shaped_run"].get("trailing_context") or ""
    paint_context = bool(last_context and words[-1]["shaped_run"].get("paint_context"))
    if last_context:
        if not text.endswith(last_context):
            raise ValueError("Source line lacks its retained trailing shaping context")
        visible = text if paint_context else text[: -len(last_context)]
    else:
        visible = text
    layout_css, paint_css = _split_reference_css(first["reference_css"])
    flow_white_space = _white_space(layout_css)
    prefix_text = ""
    if prefix and paint_css:
        # The native leading space is authored layout context (for example the
        # separator after a heading/TOC number), not the start of an isolated
        # line. Keep it in the same visible Text node as the authored line so
        # Chrome lays out every following glyph at the candidate's exact
        # subpixel origin; a separate prefix Text node drifts by 1/64 px.
        preserve_flow = flow_white_space
        if flow_white_space is None or flow_white_space in {"normal", "nowrap", "pre-line"}:
            preserve_flow = "pre"
        if preserve_flow is not None:
            paint_css += f"white-space:{preserve_flow};"
        visible = prefix + visible
    elif prefix:
        layout_css += "white-space:pre;"
        if flow_white_space is not None:
            paint_css += f"white-space:{flow_white_space};"
        prefix_text = html.escape(prefix)
    css = html.escape(layout_css, quote=True)
    paint = f' style="{html.escape(paint_css, quote=True)}"' if paint_css else ""
    visible_text = html.escape(visible)
    context_style = "color:transparent;text-decoration:none"
    if flow_white_space is not None:
        context_style += f";white-space:{flow_white_space}"
    context = (
        f'<span style="{html.escape(context_style, quote=True)}">{html.escape(last_context)}</span>'
        if last_context and not paint_context
        else ""
    )
    strut = (
        '<b data-source-strut style="display:inline-block;width:0;height:0;padding:0;margin:0;'
        'vertical-align:baseline"></b>'
        if tops
        else ""
    )
    markup = (
        f'<span data-source-glyph data-source-line="{ranges}"{prefix_attr}{leading_attr}{tops_attr} '
        f'data-target="{position}" '
        f'style="{css}">{leading_html}{prefix_text}<span{paint}>{visible_text}</span>{context}{strut}<i></i></span>'
    )
    if layer is not None:
        if (
            not isinstance(layer, list)
            or len(layer) != 4
            or any(type(value) not in {int, float} or not math.isfinite(value) for value in layer)
            or layer[2] <= 0
            or layer[3] <= 0
        ):
            raise ValueError("Source composited line layer needs exact finite ancestor geometry")
        markup = (
            f'<div style="position:absolute;left:{layer[0]}px;top:{layer[1]}px;'
            f'width:{layer[2]}px;height:{layer[3]}px;transform:translateZ(0);overflow:visible">'
            f"{markup}</div>"
        )
    return markup


def observed_segments(glyphs: list[Row], rows: list[Row]) -> Iterator[tuple[Row, Row, list[Row], int]]:
    """Account for every CDP glyph exactly once at its real Text node boundary."""
    groups = groupby(glyphs, key=lambda word: word.get("reference_line", word["source_id"]))
    for index, ((line, members), observation) in enumerate(zip(groups, rows, strict=True)):
        words = list(members)
        prefix = observation.get("prefix", 0) if "reference_line" in words[0] else 0
        if "reference_line" in words[0]:
            segments = observation.get("segments")
            expected = "".join(word["character"] for word in words)
            if (
                type(line) is not int
                or line != index
                or not isinstance(segments, list)
                or type(prefix) is not int
                or not 0 <= prefix <= 64
                or observation.get("text") != (" " * prefix) + expected
            ):
                raise ValueError("independent reference lost a complete Source line")
        else:
            segments = [observation]
        count = (
            sum(len(word["shaped_run"]["glyphs"]) for word in words) + prefix + int(words[0].get("leading_glyphs", 0))
        )
        fonts = observation.get("platform_fonts", [])
        for word, segment in zip(words, segments, strict=True):
            yield word, segment, fonts, count
