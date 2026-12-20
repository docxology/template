"""Batch disjoint native PDF mutations without inventing per-case OS exits.

Rotations have distinct page identities. Paint cases can share a rendered PDF
only if every target has a separate 150 dpi pixel region from every other
case. Baseline, rotation and paint never share an execution. Selection is
deterministic from actual Source observations, including all unsupported rows.
"""

from __future__ import annotations

import math
from typing import Any

from infrastructure.project.public_reference_git import remaining

_SCALE = 150 / 72
_TILE = 64
_Rect = tuple[int, int, int, int]
_Index = dict[tuple[int, int, int], list[_Rect]]


def _regions(control: dict[str, Any]) -> _Index:
    cells: _Index = {}
    for target in control["target"]:
        x0, top, x1, bottom = target["box_pt"]
        page = target["page"]
        left, upper = math.floor(x0 * _SCALE), math.floor(top * _SCALE)
        right, lower = math.ceil(x1 * _SCALE), math.ceil(bottom * _SCALE)
        if not (type(page) is int and 1 <= page <= 500 and 0 <= left < right and 0 <= upper < lower):
            raise ValueError("whole PDF batch requires positive original raster regions")
        if (right - left) * (lower - upper) > 60_000_000:
            raise ValueError("whole PDF batch target exceeds the original pixel budget")
        for x in range(left // _TILE, (right - 1) // _TILE + 1):
            for y in range(upper // _TILE, (lower - 1) // _TILE + 1):
                cells.setdefault((page, x, y), []).append((left, upper, right, lower))
    return cells


def _overlap(existing: _Index, targets: _Index) -> bool:
    return any(
        x0 < right and left < x1 and top < lower and upper < bottom
        for key, boxes in targets.items()
        for x0, top, x1, bottom in boxes
        for left, upper, right, lower in existing.get(key, ())
    )


def whole_pdf_batches(controls: list[dict[str, Any]], *, deadline: float) -> list[dict[str, Any]]:
    """Partition the entire ordered supported roster, preserving every identity."""
    if not controls or controls[0]["identity"] != "baseline" or controls[0]["mutation"] != "baseline":
        raise ValueError("whole PDF batch selection requires an original baseline")
    groups: list[list[str]] = [[], []]
    indices: list[_Index] = []
    seen: set[str] = set()
    for row in controls:
        remaining(deadline)
        identity = row["identity"]
        if identity in seen:
            raise ValueError("whole PDF batch selection contains a duplicate control")
        seen.add(identity)
        if row["unsupported"] is not None:
            continue
        if row["mutation"] == "baseline":
            groups[0].append(identity)
        elif row["mutation"] == "page-rotation":
            groups[1].append(identity)
        elif row["mutation"] == "occurrence-white-paint" and row["target"]:
            regions = _regions(row)
            index = next((i for i, cells in enumerate(indices) if not _overlap(cells, regions)), len(indices))
            if index == len(indices):
                indices.append({})
                groups.append([])
            for key, boxes in regions.items():
                indices[index].setdefault(key, []).extend(boxes)
            groups[index + 2].append(identity)
        else:
            raise ValueError("whole PDF batch cannot select an unknown or unpositioned mutation")
    if groups[0] != ["baseline"] or not groups[1]:
        raise ValueError("whole PDF batch selection omitted a required baseline or page rotation")
    return [
        {
            "identity": "baseline" if i == 0 else "rotation" if i == 1 else f"paint-{i - 2:04d}",
            "members": members,
            "intended_diagnostic": None if i == 0 else "pdf.reference.layout" if i == 1 else "pdf.reference.pixels",
        }
        for i, members in enumerate(groups)
    ]


def batch_members(requirements: dict[str, Any], batch: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """Resolve exact members from the independently compiled requirements."""
    controls = {row["identity"]: row for row in requirements["controls"]}
    members = tuple(controls[name] for name in batch["members"])
    if not members or any(
        row["unsupported"] is not None or row["intended_diagnostic"] != batch["intended_diagnostic"] for row in members
    ):
        raise ValueError("whole PDF batch lost its Source-selected controls")
    return members


def batch_outcomes(
    members: tuple[dict[str, Any], ...], effect: dict[str, Any], parity: dict[str, Any]
) -> list[dict[str, Any]]:
    """Require a real change in every region and the intended diagnostic on each page."""
    pages = {row["page"]: row for row in effect["pages"]}
    codes = {(row["page"], row["code"]) for row in parity["findings"]}
    targets = effect["targets"]
    cursor = 0
    outcomes = []
    for control in members:
        diagnostic = control["intended_diagnostic"]
        if control["mutation"] == "baseline":
            required = sorted(pages)
            if parity["findings"] or parity["status"] != "pass" or any(pages[i]["changed_pixels"] for i in required):
                raise ValueError("whole PDF baseline acquired a native effect")
        elif control["mutation"] == "page-rotation":
            required = [control["target"]["page"]]
        else:
            required = sorted({row["page"] for row in control["target"]})
            for box in control["target"]:
                target = targets[cursor] if cursor < len(targets) else {}
                cursor += 1
                if (
                    target.get("target_ordinal") != cursor
                    or target.get("page") != box["page"]
                    or target.get("box_pt") != box["box_pt"]
                    or type(target.get("changed_pixels")) is not int
                    or target["changed_pixels"] <= 0
                ):
                    raise ValueError("whole PDF batch omitted an independently visible Source target")
        if (
            not required
            or diagnostic is not None
            and any((i, diagnostic) not in codes or pages[i]["changed_pixels"] <= 0 for i in required)
        ):
            raise ValueError("whole PDF batch lacks an intended diagnostic on every selected page")
        outcomes.append({"identity": control["identity"], "pages": required, "observed_diagnostic": diagnostic})
    if cursor != len(targets):
        raise ValueError("whole PDF batch added a native target")
    return outcomes
