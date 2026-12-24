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
    segments = [
        (
            word["source_id"],
            len(word["character"].encode("utf-16-le")) // 2,
            word["shaped_run"].get("trailing_context") == " ",
        )
        for word in words
    ]
    ranges = html.escape(json.dumps(segments, separators=(",", ":")), quote=True)
    position = html.escape(json.dumps(target if target is not None else first["box"][:2]), quote=True)
    prefix_attr = f' data-source-prefix="{len(prefix)}"' if prefix else ""
    text = html.escape(prefix + "".join(word["character"] for word in words))
    css = html.escape(first["reference_css"], quote=True)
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
