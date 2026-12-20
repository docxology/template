"""Per-glyph visibility for measured numbers in an already admitted PDF raster."""

from __future__ import annotations

import math
import re
from typing import Any

_NUMBER = re.compile(r"[+−±-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+−-]?\d+)?")
_DIGIT = re.compile(r"\d")


def numeric_glyph_indices(word: dict[str, Any]) -> tuple[int, ...]:
    """Select native digits, decimal separators and signs in physical glyph order."""
    if not _DIGIT.search(word["text"]):
        return ()
    # A ligature elsewhere in a word can shift string offsets. Build one slot
    # per actual glyph so a multi-character label cannot move a measurement.
    slots = []
    for glyph in word["chars"]:
        literal = str(glyph["text"])
        if len(literal) != 1 and _DIGIT.search(literal):
            raise ValueError("PDF numeric text lacks individual glyph geometry")
        slots.append(literal if len(literal) == 1 else " ")
    return tuple(i for match in _NUMBER.finditer("".join(slots)) for i in range(*match.span()))


def missing_numeric_glyph(gray: Any, word: dict[str, Any], policy: dict[str, Any]) -> int | None:
    """Require localized contrast inside each glyph, excluding neighboring strokes."""
    scale = policy["dpi"] / 72
    contrast = policy["min_word_luminance_range"]
    indices: tuple[int, ...] = word["numeric_glyphs"]
    for index in indices:
        left, top, right, bottom = word["glyph_boxes"][index]
        inset = (right - left) * policy["numeric_horizontal_inset"]
        box = (
            max(0, math.ceil((left + inset) * scale)),
            max(0, math.floor(top * scale)),
            min(gray.width, math.floor((right - inset) * scale)),
            min(gray.height, math.ceil(bottom * scale)),
        )
        if box[0] >= box[2] or box[1] >= box[3]:
            return index
        region = gray.crop(box)
        low, high = region.getextrema()
        if high - low < contrast:
            return index
        ink = sum(region.histogram()[: high - contrast + 1])
        if ink < policy["min_word_ink_fraction"] * region.width * region.height:
            return index
    return None
