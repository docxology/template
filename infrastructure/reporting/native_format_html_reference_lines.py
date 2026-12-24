"""Bind each Source word to a range of the independently painted physical line."""

from __future__ import annotations

import html
import json
from collections.abc import Iterator
from itertools import groupby
from typing import Any

Row = dict[str, Any]


def line_markup(words: list[Row], *, prefix: str = "", target: list[float] | None = None) -> str:
    """Use one Text node for each contiguous, same-face Source line fragment."""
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
    text = html.escape(prefix + "".join(word["character"] for word in words))
    css_text = first["reference_css"]
    last_context = words[-1]["shaped_run"].get("trailing_context") or ""
    # A retained separator space has no ink and participates in the real line
    # layout. It only needs clipping when a decoration would paint through the
    # extra context; a non-whitespace context glyph always needs hiding.
    decorated_space = last_context.isspace() and "text-decoration" in css_text
    if last_context and (not last_context.isspace() or decorated_space):
        shaped = words[-1]["shaped_run"]
        character_units = len(words[-1]["character"].encode("utf-16-le")) // 2
        context_units = len(last_context.encode("utf-16-le")) // 2
        visible_units = character_units - context_units
        reserve = (
            sum(glyph["x_advance_units"] for glyph in shaped["glyphs"] if glyph["source_cluster"] >= visible_units)
            * float(words[-1]["font_px"])
            / float(shaped["units_per_em"])
        )
        if reserve > 0:
            # Keep the clip's left/top/bottom boundaries well outside the line
            # so glyph ink overhang is never clipped with the context glyph.
            css_text += f";clip-path:inset(-4em {reserve:.9f}px -4em -4em)"
    css = html.escape(css_text, quote=True)
    return (
        f'<span data-source-glyph data-source-line="{ranges}"{prefix_attr} data-target="{position}" '
        f'style="{css}">{text}<i></i></span>'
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
        count = sum(len(word["shaped_run"]["glyphs"]) for word in words) + prefix
        fonts = observation.get("platform_fonts", [])
        for word, segment in zip(words, segments, strict=True):
            yield word, segment, fonts, count
