"""Locate Pandoc's centered half-linewidth separators in measured text frames."""

from __future__ import annotations

import math
from typing import Any

from infrastructure.project.public_reference_git import remaining


def measured_rules(page: Any, words: list[dict[str, Any]]) -> list[list[float]]:
    """Use the writer's half-point pen and a text margin measured on this page."""
    rules = []
    # XeLaTeX expresses dimensions in TeX points. PDF coordinates use bp.
    pen = 0.5 * 72 / 72.27
    starts = {round(word["box"][0]) for word in words}
    for line in page.lines:
        width = line["width"]
        left = line["x0"] - width / 2
        if (
            line["stroke"]
            and not line.get("dash")
            and line["height"] == 0
            and abs(line["linewidth"] - pen) <= 0.001
            and abs(line["x0"] + line["x1"] - page.width) <= 0.1
            and width >= 0.15 * page.width
            and left > 0
            and any(round(left) + offset in starts for offset in (-1, 0, 1))
        ):
            rules.append([line["x0"], line["top"] - 1, line["x1"], line["top"] + 1])
    return rules


def painted_rules(gray: Any, candidates: list[list[float]]) -> list[list[float]]:
    """Keep only continuous visible ink across the rule interior at 150 dpi."""
    result = []
    scale = 150 / 72
    for box in candidates:
        x0, y0, x1, y1 = box
        left, right = math.ceil((x0 + 1) * scale), math.floor((x1 - 1) * scale)
        top, bottom = math.floor(y0 * scale), math.ceil(y1 * scale)
        if not (0 <= left < right <= gray.width and 0 <= top < bottom <= gray.height):
            continue
        if all(min(gray.getpixel((x, y)) for y in range(top, bottom)) <= 223 for x in range(left, right)):
            result.append(box)
    return result


def unique_rule(
    before: dict[str, Any],
    after: dict[str, Any],
    literal: dict[str, Any],
    reference: dict[str, Any],
    *,
    deadline: float,
) -> list[dict[str, Any]]:
    """Both original observations must contain the same sole separator between anchors."""
    hits = []
    for page in range(before["page"], after["page"] + 1):
        remaining(deadline)
        observed = literal["pages"][page - 1]
        rules = observed.get("horizontal_rules", [])
        if rules != reference["pages"][page - 1].get("horizontal_rules", []):
            return []
        top = before["box_pt"][3] if page == before["page"] else 0
        bottom = after["box_pt"][1] if page == after["page"] else observed["media_box_pt"][3]
        for box in rules:
            if top < box[1] < box[3] < bottom:
                hits.append({"page": page, "box_pt": box})
    return hits if len(hits) == 1 else []
