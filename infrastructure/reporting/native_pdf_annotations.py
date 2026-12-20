"""Observe all actual PDF link regions, including unresolved overlapping actions."""

from __future__ import annotations

import math
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_pdf_crossref_roles import destination_observation


def page_identities(document: Any) -> dict[int, int]:
    """Resolve catalog page references only against unique native page objects."""
    identities = {}
    for number, page in enumerate(document.pages, 1):
        page_id = page.page_obj.pageid
        if type(page_id) is not int or page_id in identities:
            raise ValueError("PDF page object identity is missing or ambiguous")
        identities[page_id] = number
    return identities


def page_links(
    document: Any,
    page: Any,
    page_ids: dict[int, int],
    cache: dict[bytes, dict[str, Any] | None],
    *,
    deadline: float,
) -> list[dict[str, Any]]:
    """Retain per-annotation visibility outside the shared named-destination cache."""
    from pdfminer.pdftypes import resolve1

    rows = []
    for index, link in enumerate(page.annots):
        remaining(deadline)
        data = link["data"]
        if getattr(data.get("Subtype"), "name", None) != "Link":
            continue
        box = [float(link[key]) for key in ("x0", "top", "x1", "bottom")]
        if not all(math.isfinite(n) for n in box) or box[0] >= box[2] or box[1] >= box[3]:
            raise ValueError("native PDF Link annotation has invalid geometry")
        flags = resolve1(data.get("F", 0))
        if type(flags) is not int or not 0 <= flags < 1024:
            raise ValueError("native PDF Link annotation has unsupported flags")
        target = (
            {"uri": link["uri"]}
            if link.get("uri") is not None
            else destination_observation(document, data, page_ids, cache)
        )
        # An unsupported destination cannot satisfy a Source link. Its
        # region still competes with every link under it.
        rows.append(
            {
                "page": page.page_number,
                "annotation_index": index,
                "flags": flags,
                "box_pt": box,
                **(target or {"uri": ""}),
            }
        )
        if len(rows) > 100_000:
            raise ValueError("native PDF Link annotation census exceeds its finite budget")
    return rows


def visible(link: dict[str, Any]) -> bool:
    """Exclude Invisible, Hidden, NoView and ToggleNoView on either render."""
    return not (link.get("flags", 0) & (1 | 2 | 32 | 256))


def intersects(left: list[float], right: list[float]) -> bool:
    """A positive-area intersection can steal part of a glyph's click target."""
    return max(left[0], right[0]) < min(left[2], right[2]) and max(left[1], right[1]) < min(left[3], right[3])
