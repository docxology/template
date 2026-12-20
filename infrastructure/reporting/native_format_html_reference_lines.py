"""Bind each Source word to a range of the independently painted physical line."""

from __future__ import annotations

import html
import json
from collections.abc import Iterator
from itertools import groupby
from typing import Any

Row = dict[str, Any]


def line_markup(words: list[Row]) -> str:
    """Use one Text node for each contiguous, same-face Source line fragment."""
    first = words[0]
    # Native Range offsets are UTF-16 code units. Retain shaping-only spaces
    # in the font count while excluding them from the visible word boxes.
    segments = [
        (
            word["source_id"],
            len(word["character"].encode("utf-16-le")) // 2,
            word["shaped_run"].get("trailing_context") == " ",
        )
        for word in words
    ]
    ranges = html.escape(json.dumps(segments, separators=(",", ":")), quote=True)
    position = html.escape(json.dumps(first["box"][:2]), quote=True)
    text = html.escape("".join(word["character"] for word in words))
    css = html.escape(first["reference_css"], quote=True)
    return (
        f'<span data-source-glyph data-source-line="{ranges}" data-target="{position}" '
        f'style="{css}">{text}<i></i></span>'
    )


def observed_segments(glyphs: list[Row], rows: list[Row]) -> Iterator[tuple[Row, Row, list[Row], int]]:
    """Account for every CDP glyph exactly once at its real Text node boundary."""
    groups = groupby(glyphs, key=lambda word: word.get("reference_line", word["source_id"]))
    for index, ((line, members), observation) in enumerate(zip(groups, rows, strict=True)):
        words = list(members)
        if "reference_line" in words[0]:
            segments = observation.get("segments")
            if (
                type(line) is not int
                or line != index
                or not isinstance(segments, list)
                or observation.get("text") != "".join(word["character"] for word in words)
            ):
                raise ValueError("independent reference lost a complete Source line")
        else:
            segments = [observation]
        count = sum(len(word["shaped_run"]["glyphs"]) for word in words)
        fonts = observation.get("platform_fonts", [])
        for word, segment in zip(words, segments, strict=True):
            yield word, segment, fonts, count
