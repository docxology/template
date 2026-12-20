"""Compare the independent equation on its native pixel grid.

Only an inline math spacing boundary can reset the horizontal origin. The
separate whole-document comparison still requires exact rendered RGB pages.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, Any, cast
import unicodedata

if TYPE_CHECKING:
    from PIL import Image


def _explicit_spaces(tex: str, glyphs: list[dict[str, Any]]) -> set[int]:
    r"""Locate TeX control spaces, including those that share a neighbour.

    >>> digits = [{"text": digit} for digit in "123"]
    >>> sorted(_explicit_spaces(r"1\ 2\ 3", digits))
    [1, 2]
    >>> sorted(_explicit_spaces(r"1\ 2\,3", digits))
    [1]
    """
    pairs = set(re.findall(r"([^\s\\{}])\\ (?:\\(?:mathrm|text)\{)?(?=([^\s\\{}]))", tex))
    if not pairs:
        return set()
    locations: dict[tuple[str, str], list[int]] = {}
    for index in range(1, len(glyphs)):
        pair = glyphs[index - 1]["text"], glyphs[index]["text"]
        if pair in pairs:
            locations.setdefault(pair, []).append(index)
    return {indices[0] for indices in locations.values() if len(indices) == 1}


def _inline_spacing(
    native: list[dict[str, Any]], source: list[dict[str, Any]], scale: float, tex: str
) -> tuple[set[int], set[int]]:
    """Resolve inline glue and line returns without changing any glyph widths or heights."""
    breaks: set[int] = set()
    returns: set[int] = set()
    spaces = _explicit_spaces(tex, source)
    for index in range(len(source) - 1):
        symbol, right = source[index : index + 2]
        actual, following = native[index : index + 2]
        gap = following["x0"] - actual["x1"]
        natural = (right["x0"] - symbol["x1"]) * scale
        if natural <= 0 or abs(gap - natural) <= 0.05:
            continue
        em = symbol["size"] * scale
        if index + 1 in spaces and 0 < gap <= em:
            breaks.add(index + 1)
            continue
        if len(symbol["text"]) != 1 or unicodedata.category(symbol["text"]) != "Sm":
            continue
        # A line can end after a binary or relation operator. Require a real
        # horizontal return and a single line advance relative to the reference.
        advance = following["top"] - actual["top"] - (right["top"] - symbol["top"]) * scale
        if gap < -2 * em and em <= advance <= 2 * em:
            returns.add(index + 1)
            breaks.add(index + 1)
            if index and actual["x0"] > native[index - 1]["x1"] and symbol["x0"] > source[index - 1]["x1"]:
                breaks.add(index)
            continue
        # An initial relation has no left-hand operand. It retains TeX's
        # positive natural relation space on the right, which can stretch.
        if index == 0:
            if 0.2 * em < natural < 0.4 * em and natural < gap <= em:
                breaks.add(1)
            continue
        # Interior operators get the same stretch or shrink on both sides.
        # Never split overlaps (fractions, scripts or accents), or account for
        # the same glue twice on two neighbouring symbols.
        before = actual["x0"] - native[index - 1]["x1"]
        expected = (symbol["x0"] - source[index - 1]["x1"]) * scale
        paired = abs((before - expected) - (gap - natural)) <= 0.05
        if min(before, expected, gap) > 0 and paired and index not in breaks:
            breaks.update((index, index + 1))
    return breaks, returns


def equation_runs(
    native: list[dict[str, Any]],
    source: list[dict[str, Any]],
    scale: float,
    *,
    inline: bool,
    tex: str = "",
) -> tuple[float, list[tuple[int, int]]]:
    """Measure rigid intervals, keeping one shared baseline per physical line."""
    breaks, returns = _inline_spacing(native, source, scale, tex) if inline else (set(), set())
    edges = sorted({0, len(source), *breaks})
    runs = list(zip(edges[:-1], edges[1:], strict=True))
    baseline = native[0]["top"] - source[0]["top"] * scale
    error = 0.0
    for start, stop in runs:
        if start in returns:
            baseline = native[start]["top"] - source[start]["top"] * scale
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
