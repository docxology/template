"""HTML native endpoint projection helpers extracted from native_html_hydration_ordinals."""

from __future__ import annotations

import hashlib
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_tool_producer import NativeProducerOperation, current_native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def _held(value: dict[str, Any], reader: SnapshotReader) -> ArtifactSnapshot:
    snapshot = reader.read(value["path"])
    binding = {"path": snapshot.relative, "sha256": snapshot.sha256, "bytes": len(snapshot.content)}
    if value != {"path": snapshot.relative, "sha256": snapshot.sha256} and value != binding:
        raise ValueError("HTML ordinal evidence changed its complete held byte binding")
    return snapshot


def _node_at(document: Any, path: list[str | int]) -> Any:
    if len(path) > 100:
        raise ValueError("HTML ordinal native role exceeds its Source AST path bound")
    for member in path:
        document = document[member]
    return document


def _table_native_projection(
    original_id: str,
    projected_roles: list[dict[str, Any]],
    original_tables: list[dict[str, Any]],
    filtered_tables: list[dict[str, Any]],
    native_tables: list[dict[str, Any]],
    allocations: list[dict[str, Any]],
    observed_allocations: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Join two actual ordinal identities to every cell of their checked table."""
    index = [i for i, row in enumerate(original_tables) if row["source_id"] == original_id]
    if len(index) != 1 or len(original_tables) != len(filtered_tables):
        return None
    selected = index[0]
    expected = filtered_tables[selected]
    paths = [
        row["ast_path"]
        for row in projected_roles
        if row["kind"] == "Table" and "ast:" + "/".join(map(str, row["ast_path"])) == expected["source_id"]
    ]
    actual = [row for row in native_tables if row["source_id"] == expected["source_id"]]
    cells = [cell["source_id"] for row in expected["rows"] for cell in row["cells"]]
    if (
        len(paths) != 1
        or len(actual) != 1
        or not cells
        or [cell["source_id"] for cell in actual[0]["cells"]] != cells
        or [row["source_id"] for row in allocations] != [row["source_id"] for row in original_tables]
        or len(observed_allocations) != len(original_tables)
        or [row["source_digest"] for row in observed_allocations] != [row["digest"] for row in allocations]
    ):
        return None
    return {
        "role": "complete-HTML-Table",
        "original_table": original_tables[selected],
        "projected_table": expected,
        "table": actual[0],
        "filtered_ast_path": paths[0],
        "column_allocation": observed_allocations[selected],
    }


def html_native_endpoints(
    ast: bytes,
    mapping: dict[str, Any],
    observer: dict[str, Any],
    reader: SnapshotReader,
    *,
    ordinal_occurrence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project checked own-original ordinals to existing complete browser roles.

    Caller first performs its genuine whole browser replay. This DATA projection
    consumes that checked packet; it cannot authenticate a browser from JSON.
    Calibrated Source characters are reconstructed with the existing pure
    adapter from the already authenticated held reference, never recalibrated.
    """
    from infrastructure.reporting.native_code_native_endpoints import selected_ast_roles
    from infrastructure.reporting.native_format_html_glyph_contours import map_source_character_runs
    from infrastructure.reporting.native_format_html_style_calibration import apply_source_style_calibration
    from infrastructure.reporting.native_format_pdf_semantic_plan import strict_ast
    from infrastructure.reporting.native_format_joint_source import require_native_operation

    producer: NativeProducerOperation | None = reader.native_producer_operation
    if producer is not None:
        if current_native_producer_operation() is not producer:
            raise ValueError("HTML endpoints lost their actual live Source owner")
        producer.verify(reader, run_id=producer.run_id, deadline=producer.deadline)
        deadline = producer.deadline
    else:
        deadline = require_native_operation(reader).deadline
    remaining(deadline)
    document = strict_ast(ast)
    browser = observer["observation"]
    source = browser["source_fidelity"]
    if (
        not isinstance(source, dict)
        or source["original_ast_sha256"] != hashlib.sha256(ast).hexdigest()
        or source["characters"]["source_ast_sha256"] != hashlib.sha256(ast).hexdigest()
        or source["digest"] != canonical_digest({key: value for key, value in source.items() if key != "digest"})
        or (ordinal_occurrence is not None and ordinal_occurrence["original_ast"] != mapping)
    ):
        raise ValueError("HTML endpoints require their actual own pre-transform Source AST identity")
    roles = selected_ast_roles(ast, mapping)
    results = []
    residuals: list[str] = []
    projected_roles = []
    if ordinal_occurrence is not None:
        projected = ordinal_occurrence["contract_ast"]
        if projected["boundary_kind"] == "containing-table":
            projected_roles = [{"kind": "Table", "ast_path": projected["container_ast_path"]}]
    original_contract = observer["semantic_source"]["body"]["original_source"]["survival"]["contract"]
    original_math = observer["semantic_source"]["body"]["original_source"]["survival"]["contract"][
        "mathematical_sources"
    ]
    projected_math = observer["content_contract"]["mathematical_sources"]
    for viewport in browser["viewports"]:
        width = viewport["dom"]["width"]
        dom, fidelity = viewport["dom"], viewport["fidelity"]
        calibrated = source
        if fidelity.get("style_calibration") is not None:
            calibration = _held(fidelity["style_calibration"]["reference"]["native"], reader).json_object()
            calibrated = apply_source_style_calibration(source, calibration["dom"], deadline=deadline)
        characters = calibrated["characters"]
        mapped = map_source_character_runs(characters, dom)
        components, scene, ink = fidelity["components"], fidelity["components"]["glyph_scene"], fidelity["glyph_ink"]
        if components["source_digest"] != calibrated["digest"]:
            raise ValueError("HTML endpoint calibration changed the checked whole Source identity")
        if scene is not None and (
            scene["source_digest"] != characters["digest"]
            or scene["digest"] != canonical_digest({key: value for key, value in scene.items() if key != "digest"})
        ):
            raise ValueError("HTML native glyph scene belongs to another Source character contract")
        if ink is not None and (scene is None or ink["scene_digest"] != scene["digest"]):
            raise ValueError("HTML native glyph ink belongs to another complete Source scene")
        # Preserve actual full Source/semantic/style/paint failures. A located
        # containing role does not substitute for these independent predicates.
        residuals.extend(
            f"HTML:{width}:" + str(value)
            for value in [
                *viewport["findings"],
                *viewport["blockers"],
                *viewport["pixels"]["findings"],
                *viewport["pixels"]["blockers"],
                *fidelity["findings"],
                *fidelity["blockers"],
                *mapped["findings"],
                *mapped["blockers"],
            ]
        )
        run_by_id = {row["source_id"]: row for row in characters["runs"]}
        if len(run_by_id) != len(characters["runs"]):
            raise ValueError("HTML Source character contract repeated a run identity")
        for role in roles:
            path, kind = role["ast_path"], role["kind"]
            identity = "/".join(map(str, path))
            endpoints = []
            if kind in {"Str", "Code", "CodeBlock", "Space", "SoftBreak", "LineBreak"}:
                run = run_by_id.get("glyph-source:" + identity)
                if run is not None:
                    expected = [index for index, char in enumerate(run["text"]) if not char.isspace()]
                    actual = [row for row in mapped["characters"] if row.get("source_run_id") == run["source_id"]]
                    offsets = [row["source_character_offset"] for row in actual]
                    native_ok = offsets == expected and all(
                        dom["text"][row["text_index"]]["characters"][row["character_index"]]["character"]
                        == row["character"]
                        and row["character"] == run["text"][row["source_character_offset"]]
                        and dom["text"][row["text_index"]]["characters"][row["character_index"]]["boxes"]
                        == row["boxes"]
                        and dom["text"][row["text_index"]]["characters"][row["character_index"]]["offset_utf16"]
                        == row["offset_utf16"]
                        for row in actual
                    )
                    lines = (
                        []
                        if scene is None
                        else [
                            row
                            for row in scene["glyphs"]
                            if row.get("shaped_run", {}).get("source_run_id") == run["source_id"]
                        ]
                    )
                    observed = (
                        []
                        if ink is None
                        else [
                            row for row in ink["glyphs"] if any(row["source_id"] == line["source_id"] for line in lines)
                        ]
                    )
                    coverage = [
                        offset
                        for offset in expected
                        if sum(
                            line["shaped_run"]["source_start"] <= offset < line["shaped_run"]["source_end"]
                            for line in lines
                        )
                        == 1
                    ]
                    if (
                        native_ok
                        and expected
                        and coverage == expected
                        and [row["source_id"] for row in observed] == [row["source_id"] for row in lines]
                    ):
                        endpoints.append(
                            {
                                "role": "complete-HTML-Source-run",
                                "source_run": run,
                                "native_characters": actual,
                                "shaped_lines": lines,
                                "native_ink": observed,
                            }
                        )
                    elif native_ok and not expected and kind in {"Space", "SoftBreak", "LineBreak"}:
                        endpoints.append(
                            {
                                "role": "Source-nonpainting-space-in-complete-character-flow",
                                "source_run": run,
                                "flow": run["flow"],
                                "source_digest": characters["digest"],
                            }
                        )
            elif kind == "Table":
                table = _table_native_projection(
                    "ast:" + identity,
                    projected_roles,
                    original_contract["table_sources"],
                    observer["content_contract"]["table_sources"],
                    viewport["structure"]["tables"],
                    source["column_allocation"],
                    components["column_allocation"],
                )
                if table is not None and _node_at(document, path)["t"] == "Table":
                    endpoints.append(table)
            elif kind == "Math":
                # Exact complete ordered Source Math rosters select ordinals;
                # equal payloads never select a first matching native equation.
                expected = [tex for _, tex in original_math]
                regions = viewport["pixels"]["math_regions"]
                if (
                    expected == [tex for _, tex in projected_math] == dom["source_math"]
                    and len(dom["math"]) == len(expected)
                    and [row["math_index"] for row in regions] == list(range(len(expected)))
                ):
                    positions = [
                        index for index, (source_id, _) in enumerate(original_math) if source_id == "ast:" + identity
                    ]
                    if len(positions) == 1:
                        index = positions[0]
                        endpoints.append(
                            {
                                "role": "complete-HTML-ordered-Source-Math-location",
                                "source": original_math[index],
                                "projected": projected_math[index],
                                "native": dom["math"][index],
                                "native_ink_region": regions[index],
                                "claim_boundary": "native location; independent MathJax shaping/ink residuals retained",
                            }
                        )
            if endpoints:
                results.append({**role, "viewport_width": width, "endpoints": endpoints})
            else:
                residuals.append(f"selected-HTML-native-containing-role:{width}:{identity}:{kind}")
    remaining(deadline)
    if not reader.unchanged():
        raise ValueError("HTML endpoint Source/native evidence changed during complete projection")
    return {"roles": results, "residuals": residuals}
