"""Detect the candidate browser's actual text paint mode from retained pixels.

Transformed figure links are only composited for some pages.  The candidate
screenshot records whether Chrome painted a text run with grayscale or LCD
subpixel antialiasing, so the independent Source line can reproduce that exact
layer decision without guessing from page geometry or CSS rules.
"""

from __future__ import annotations

import math
import re
from io import BytesIO
from typing import Any

_RGB = re.compile(r"rgba?\(\s*([0-9]+)\s*,\s*([0-9]+)\s*,\s*([0-9]+)(?:\s*,\s*([0-9.]+))?\s*\)")


def _color(value: object) -> tuple[tuple[int, int, int], float] | None:
    if not isinstance(value, str):
        return None
    match = _RGB.fullmatch(value.strip())
    if match is None:
        return None
    alpha = 1.0 if match.group(4) is None else float(match.group(4))
    if not math.isfinite(alpha) or not 0 <= alpha <= 1:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3))), alpha


def _background(style: dict[str, Any]) -> tuple[int, int, int] | None:
    effects = style.get("effects")
    if not isinstance(effects, list):
        return None
    for effect in effects:
        if not isinstance(effect, dict):
            continue
        parsed = _color(effect.get("background_color"))
        if parsed is not None and parsed[1] == 1.0:
            return parsed[0]
    return None


def _image(pixels: Any) -> Any:
    if isinstance(pixels, (bytes, bytearray)):
        from PIL import Image

        with Image.open(BytesIO(pixels)) as source:
            return source.convert("RGB")
    return pixels


def candidate_text_grayscale(pixels: Any, row: dict[str, Any]) -> bool | None:
    """Return True for grayscale AA, False for LCD subpixel AA, None unknown."""
    style = row.get("glyph_style")
    if not isinstance(style, dict):
        return None
    foreground = _color(style.get("color"))
    background = _background(style)
    boxes = row.get("boxes")
    if foreground is None or background is None or not isinstance(boxes, list) or not boxes:
        return None
    box = boxes[0]
    if not isinstance(box, list) or len(box) != 4:
        return None
    x, y, width, height = box
    if not all(type(value) in {int, float} and math.isfinite(value) for value in (x, y, width, height)):
        return None
    if width <= 0 or height <= 0:
        return None
    image = _image(pixels)
    if image is None or x < 0 or y < 0 or x + width > image.width or y + height > image.height:
        return None
    left, top = math.floor(x), math.floor(y)
    right, bottom = min(image.width, math.ceil(x + width)), min(image.height, math.ceil(y + height))
    if right <= left or bottom <= top:
        return None
    crop = image.crop((left, top, right, bottom))
    pixels_rgb = list(crop.getdata())
    fg = foreground[0]
    bg = background
    if any(abs(bg[index] - fg[index]) < 24 for index in range(3)):
        return None
    differences: list[float] = []
    for red, green, blue in pixels_rgb:
        alphas = []
        for value, back, front in zip((red, green, blue), bg, fg, strict=True):
            alphas.append((back - value) / (back - front))
        if min(alphas) < 0.08 or max(alphas) > 0.92:
            continue
        differences.append(max(alphas) - min(alphas))
    if len(differences) < 8:
        return None
    differences.sort()
    median = differences[len(differences) // 2]
    return median < 0.04


def candidate_layer_composited(
    dom: dict[str, Any], pixels: Any, parent_box: list[float], *, row: dict[str, Any] | None = None
) -> bool | None:
    """Whether the candidate painted the transformed ancestor in a composited layer."""
    rows = dom.get("text")
    if not isinstance(rows, list):
        return None
    candidates = [row] if isinstance(row, dict) else rows
    found: set[bool] = set()
    for item in candidates:
        if not isinstance(item, dict):
            continue
        style = item.get("glyph_style")
        effects = style.get("effects") if isinstance(style, dict) else None
        if not isinstance(effects, list):
            continue
        matches = False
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
                and all(abs(float(a) - float(b)) <= 1 / 64 for a, b in zip(box, parent_box, strict=True))
            ):
                matches = True
                break
        if not matches:
            continue
        state = candidate_text_grayscale(pixels, item)
        if state is not None:
            found.add(state)
    if found == {True}:
        return True
    if found == {False}:
        return False
    return None
