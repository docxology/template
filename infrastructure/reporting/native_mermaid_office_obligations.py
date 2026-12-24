"""Join independently replayed Office source and native diagram witnesses.

Called only after the real Office observer or its full reader has admitted the
original source, process records and every page. The joins below cannot supply
that admission. Keep the source-only record's own residual list immutable.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from infrastructure.reporting.native_mermaid_paint_runtime import (
    APPLICATION_FLAG,
    checked_mermaid_images,
    checked_node_images,
    original_streams_complete,
)
from infrastructure.reporting.native_mermaid_source_reference import (
    REMAINING_ADMISSION,
    SCHEMA,
    _source11_live_node_reports,
)
from infrastructure.reporting.native_office_diagram_geometry import MAX_HEIGHT_PT
from infrastructure.reporting.native_office_diagram_visibility import SCHEMA as VISIBILITY_SCHEMA

_SOURCE, _LIBRARIES, _INK, _PLACEMENT = REMAINING_ADMISSION
_ABSENT = ("Office selected Source-only Mermaid reference obligations are unavailable",)


def _source_occurrences(
    source: dict[str, Any], projection: dict[str, Any], reference: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    """Bind the exact original fences, Pandoc nodes, SDK processes and painted bytes."""
    ast = source.get("original_mermaid_occurrences")
    rows = reference.get("occurrences")
    projected = projection.get("occurrences")
    if (
        not source.get("sources")
        or not source.get("original_source")
        or not source.get("original_source_ast")
        or not source.get("original_source_tool")
        or source.get("blockers") != []
        or reference.get("blockers") != []
        or not reference.get("runtime_process")
        or not isinstance(ast, list)
        or not isinstance(rows, list)
        or not isinstance(projected, list)
        or not (ast and rows and projected)
    ):
        return {}
    if (
        source["original_source"]["sha256"] != projection["original_source_sha256"]
        or source["original_source_tool"]["original_exit_code"] != 0
        or not source["original_source_tool"]["artifact"]
        or not source["run_id"]
        or source["run_id"] != reference["run_id"]
        or not 0 < len(ast) == len(rows) == len(projected) <= 100
    ):
        raise ValueError("Office Mermaid original source, run or occurrence roster differs")
    by_pixels: dict[str, list[dict[str, Any]]] = {}
    seen = set()
    for ordinal, (node, image, row) in enumerate(zip(ast, projected, rows, strict=True)):
        identity = row["identity"]
        digest = row["source"]["sha256"]
        paint = row["paint"]
        parity = row["pixel_parity"]
        pixels = parity["native_paint"]
        if (
            identity in seen
            or not identity.endswith(f":mermaid:{ordinal:04d}:{digest}")
            or node["identity"] != identity
            or node["source_sha256"] != digest
            or not node["ast_location"]
            or image["ordinal"] != ordinal
            or image["identity"] != identity
            or image["source_sha256"] != digest
            or image["png"] != row["artifacts"]["png"]
            or image["svg"] != row["artifacts"]["svg"]
            or pixels["png_sha256"] != image["png"]["sha256"]
            or parity["source_svg_sha256"] != image["svg"]["sha256"]
            or parity["source_paint"] != paint["paint"]
            or pixels["rgb_sha256"] != paint["paint"]["rgb_sha256"]
            or row["topology"]["status"] != "pass"
            or row["paint_process"]["pid"] != paint["browser_pid"]
            or row["paint_process"]["run_id"] != source["run_id"]
            or any(row["processes"][kind]["run_id"] != source["run_id"] for kind in ("svg", "png"))
        ):
            raise ValueError("Office Mermaid reference differs from the checked original Source occurrence")
        seen.add(identity)
        by_pixels.setdefault(pixels["rgb_sha256"], []).append(row)
    return by_pixels


def _complete_libraries(reference: dict[str, Any]) -> bool:
    """Join only the actual, already authenticated process and browser observations."""
    runtime = reference.get("runtime_before")
    if not runtime or runtime.get("version") != "12.2.0" or runtime != reference.get("runtime_after"):
        return False
    chrome = runtime["chrome"]
    version = reference["runtime_process"]["process"]["stdout"].strip()
    held: dict[str, dict[str, Any]] = {}

    def unchanged(images: dict[str, Any]) -> bool:
        # Browser roles can differ, but shared physical modules cannot.
        for name, body in images["before"]["modules"].items():
            if held.setdefault(name, body) != body:
                return False
        return True

    for row in reference["occurrences"]:
        process = row["paint_process"]
        paint = row["paint"]
        images = paint.get("browser_images")
        if (
            not images
            or not original_streams_complete(process)
            or process["executable"] != chrome["executable"]
            or paint["runtime_before"] != chrome
            or paint["runtime_after"] != chrome
            or "unavailable" in checked_mermaid_images(images, chrome)
            or not unchanged(images)
        ):
            return False
        for kind in ("svg", "png"):
            node = row["processes"][kind]
            if not original_streams_complete(node) or node["command"][-1] != APPLICATION_FLAG + chrome["digest"]:
                return False
            reports = _source11_live_node_reports(node, version="12.2.0")
            if (
                reports[0]["node_version"] != version
                or "unavailable" in checked_node_images(reports, chrome)
                or not unchanged(reports[1]["browser_images"])
            ):
                return False
    return bool(held)


def _visible_ink(observation: dict[str, Any], expected: str, native: str) -> bool:
    return (
        type(observation["source_ink_pixels"]) is int
        and type(observation["changed_source_pixels"]) is int
        and observation["status"] == "pass"
        and observation["findings"] == []
        and observation["blockers"] == []
        and observation["expected_png_sha256"] == expected
        and observation["native_page_png_sha256"] == native
        and observation["source_ink_pixels"] > 0
        and bool(observation["changed_source_pixels"] == 0)
    )


def _complete_placement(complete: dict[str, Any], groups: dict[str, list[dict[str, Any]]]) -> bool:
    """A repeated raster identifies an equivalence class, never a guessed individual occurrence."""
    visibility = complete.get("diagram_visibility")
    if not isinstance(visibility, dict) or set(visibility) != {"reference", "candidate"}:
        return False
    summary = complete["observation"]
    parity = summary["native_page_parity"]
    pages = parity["reference_pages"]
    if (
        summary["findings"]
        or summary["blockers"]
        or parity["findings"]
        or not pages
        or pages != parity["candidate_pages"]
        or [page["page"] for page in pages] != list(range(1, len(pages) + 1))
    ):
        return False
    counts = {digest: len(rows) for digest, rows in groups.items()}
    for name, result in visibility.items():
        native = complete["native"][name]
        rasters = native["raster"]["rasters"]
        geometry, stencils = result["geometry"], result["stencils"]
        placements = geometry["placements"]
        if (
            result["schema_version"] != VISIBILITY_SCHEMA
            or result["run_id"] != complete["reference"]["source"]["run_id"]
            or result["pdf_sha256"] != native["conversion"]["pdf"]["sha256"]
            or result["pdf_sha256"] != geometry["pdf_sha256"]
            or len(rasters) != len(pages)
            or any(row["status"] != "pass" or row["findings"] or row["blockers"] for row in (result, geometry))
            or geometry["height_limit_pt"] != MAX_HEIGHT_PT
            or geometry["source_counts"] != counts
            or geometry["native_counts"] != counts
            or Counter(item["rgb_sha256"] for item in placements) != counts
            or len(placements) != len(stencils)
        ):
            return False
        for ordinal, (placement, stencil) in enumerate(zip(placements, stencils, strict=True)):
            matches = groups[placement["rgb_sha256"]]
            page = placement["page"]
            independent = stencil["pdfium"]
            if (
                not 1 <= page <= len(pages)
                or placement["source_identities"] != [row["identity"] for row in matches]
                or stencil["ordinal"] != ordinal
                or stencil["placement"] != placement
                or not any(
                    stencil["source_png_sha256"] == row["artifacts"]["png"]["sha256"]
                    and stencil["source_svg_sha256"] == row["artifacts"]["svg"]["sha256"]
                    for row in matches
                )
                or not _visible_ink(stencil["observation"], stencil["raster"]["sha256"], rasters[page - 1]["sha256"])
                or not _visible_ink(
                    independent["observation"],
                    independent["artifacts"]["source"]["sha256"],
                    independent["artifacts"]["native"]["sha256"],
                )
            ):
                return False
    return True


def office_mermaid_obligations(observer: dict[str, Any]) -> tuple[str, ...]:
    """Resolve only the roles actually witnessed by the checked enclosing document."""
    complete = observer.get("office_complete_source") or {}
    source = (complete.get("reference") or {}).get("source") or {}
    projection = source.get("mermaid") or {}
    reference = projection.get("reference") or {}
    remaining = reference.get("remaining_admission")
    if remaining is None:
        return _ABSENT
    if (
        not isinstance(remaining, list)
        or not remaining
        or any(not isinstance(row, str) or not row for row in remaining)
    ):
        raise ValueError("checked Office Mermaid reference changed its explicit residual roster")
    if reference.get("schema_version") != SCHEMA:
        return tuple(remaining)
    if remaining != list(REMAINING_ADMISSION):
        raise ValueError("checked Office Mermaid reference changed its explicit residual roster")
    try:
        groups = _source_occurrences(source, projection, reference)
        if not groups:
            return REMAINING_ADMISSION
        pending = [] if _complete_libraries(reference) else [_LIBRARIES]
        for row in reference["occurrences"]:
            paint = row["paint"]
            ink = paint.get("source_ink")
            if (
                not ink
                or ink["schema_version"] != "template-native-original-source-mermaid-ink-v1"
                or ink["svg_sha256"] != row["artifacts"]["svg"]["sha256"]
                or ink["primitive_count"] <= 0
                or not 0 < ink["label_count"] == len(paint["text_owners"])
                or ink["blockers"] != []
            ):
                pending.append(_INK)
                break
        if not _complete_placement(complete, groups):
            pending.append(_PLACEMENT)
    except (AttributeError, KeyError, TypeError, IndexError) as error:
        raise ValueError("Office Mermaid checked source or paired placement evidence is incomplete") from error
    return tuple(pending)
