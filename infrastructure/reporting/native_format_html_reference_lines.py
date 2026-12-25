"""Bind each Source word to a range of the independently painted physical line."""

from __future__ import annotations

import html
import json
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
    prefix_collapsed: bool = False,
) -> str:
    """Keep shaping context in the line while painting only authored characters."""
    first = words[0]
    if prefix and set(prefix) != {" "}:
        raise ValueError("Source leading context must contain only authored line spaces")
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
    if prefix and prefix_collapsed and flow_white_space in {None, "normal", "nowrap", "pre-line"}:
        # A collapsible leading space at a visual line edge belongs in the same
        # Text node as the rest of the line (Chrome shapes it with that node),
        # but its native flow collapses it to zero advance.
        paint_css += f"white-space:{flow_white_space or 'normal'};"
        visible = prefix + visible
    elif prefix and prefix_collapsed:
        # Under preserving white-space the line fragment must not inherit the
        # previous visual line's space width. Keep the character in the DOM for
        # Range offsets, but paint and advance nothing.
        prefix_text = '<span style="color:transparent;white-space:normal">' + html.escape(prefix) + "</span>"
    elif prefix and paint_css:
        # The native leading space is authored layout context (for example the
        # separator after a heading/TOC number), not the start of an isolated
        # line. Keep it in the same visible Text node as the authored line so
        # Chrome lays out every following glyph at the candidate's exact
        # subpixel origin; a separate prefix Text node drifts by 1/64 px.
        # A leading prefix space is never at the start of its candidate line.
        # ``pre`` preserves it without triggering pre-wrap's line-start space
        # shaping, which shifts a few glyph origins by 1/64 px.
        paint_css += "white-space:pre;"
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
    return (
        f'<span data-source-glyph data-source-line="{ranges}"{prefix_attr} data-target="{position}" '
        f'style="{css}">{prefix_text}<span{paint}>{visible_text}</span>{context}<i></i></span>'
    )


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
        # A leading space that the candidate collapsed at a line edge is kept
        # in the DOM only for Range offsets. The reference renders it under
        # collapsing white-space as well, so Chrome's native glyph count omits
        # it; only a painted prefix contributes an extra rendered glyph.
        rendered_prefix = 0 if words[0].get("line_prefix_collapsed") else prefix
        count = sum(len(word["shaped_run"]["glyphs"]) for word in words) + rendered_prefix
        fonts = observation.get("platform_fonts", [])
        for word, segment in zip(words, segments, strict=True):
            yield word, segment, fonts, count
