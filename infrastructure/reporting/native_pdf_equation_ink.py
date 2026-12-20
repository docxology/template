"""Compare the independent equation on its native pixel grid.

Only an inline math spacing boundary can reset the horizontal origin. The
separate whole-document comparison still requires exact rendered RGB pages.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, cast
import unicodedata

if TYPE_CHECKING:
    from PIL import Image


def _space_pair(row: list[dict[str, Any]], index: int) -> tuple[float, float]:
    left, symbol, right = row[index - 1 : index + 2]
    return symbol["x0"] - left["x1"], right["x0"] - symbol["x1"]


def equation_runs(
    native: list[dict[str, Any]], source: list[dict[str, Any]], scale: float, *, inline: bool
) -> tuple[float, list[tuple[int, int]]]:
    """Allow only paired changes in TeX's spacing around an inline operator."""
    breaks = {0, len(source)}
    if inline:
        for index in range(1, len(source) - 1):
            symbol = source[index]["text"]
            if len(symbol) != 1 or unicodedata.category(symbol) != "Sm":
                continue
            # Stretch and shrink apply to both sides of the operator together.
            # Never reset at an overlap (fractions, scripts or accents) or
            # consume the same space twice for two neighbouring symbols.
            a, b = _space_pair(native, index)
            c, d = _space_pair(source, index)
            left, right = a - c * scale, b - d * scale
            if (
                min(a, b, c, d) > 0
                and max(abs(left), abs(right)) > 0.05
                and abs(left - right) <= 0.05
                and index not in breaks
            ):
                breaks.update((index, index + 1))
    edges = sorted(breaks)
    runs = list(zip(edges[:-1], edges[1:], strict=True))
    baseline = native[0]["top"] - source[0]["top"] * scale
    error = 0.0
    for start, stop in runs:
        origin = native[start]["x0"] - source[start]["x0"] * scale
        for actual, expected in zip(native[start:stop], source[start:stop], strict=True):
            for key, offset in (("x0", origin), ("x1", origin), ("top", baseline), ("bottom", baseline), ("size", 0.0)):
                error = max(error, abs(actual[key] - expected[key] * scale - offset))
    return error, runs


def _crop(page: Image.Image, glyphs: list[dict[str, Any]]) -> Image.Image:
    factor = 150 / 72
    box = (
        math.floor(min(g["x0"] for g in glyphs) * factor),
        math.floor(min(g["top"] for g in glyphs) * factor),
        math.ceil(max(g["x1"] for g in glyphs) * factor),
        math.ceil(max(g["bottom"] for g in glyphs) * factor),
    )
    if box[0] >= box[2] or box[1] >= box[3] or (box[2] - box[0]) * (box[3] - box[1]) > 60_000_000:
        raise ValueError("positioned mathematics has no bounded localized ink region")
    return page.crop(box)


def equation_ink(
    page: Image.Image, interpreted: Image.Image, native: list[dict[str, Any]], source: list[dict[str, Any]]
) -> tuple[bool, float]:
    """Compare both directions without resizing glyphs to a rounded crop width."""
    from PIL import Image, ImageChops, ImageFilter

    left, right = _crop(page, native), _crop(interpreted, source)
    for crop in (left, right):
        low, high = cast(tuple[int, int], crop.getextrema())
        if high - low < 32:
            return False, 255.0
    width, height = max(left.width, right.width), max(left.height, right.height)
    if (width + 2) * (height + 2) > 60_000_000:
        raise ValueError("positioned mathematics exceeds its pixel budget")
    placed = []
    for crop in (left, right):
        canvas = Image.new("L", (width + 2, height + 2), 255)
        canvas.paste(crop, (1, 1))
        placed.append(canvas)
    a, b = placed
    # Different fractional origins can move the same antialiased edge onto
    # a neighbouring pixel. Charge every unsupported dark pixel in either
    # direction, using just the equation's original area as denominator.
    error = 0
    for expected, actual in ((a, b), (b, a)):
        residual = ImageChops.subtract(actual.filter(ImageFilter.MinFilter(3)), expected)
        error += sum(value * count for value, count in enumerate(residual.histogram()))
    return True, error / min(left.width * left.height, right.width * right.height)
