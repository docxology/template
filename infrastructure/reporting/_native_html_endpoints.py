"""HTML native endpoint projection helpers extracted from native_html_hydration_ordinals."""

from __future__ import annotations

import hashlib
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_semantic_equations import NumberedDisplay
from infrastructure.reporting.native_html_math_ordinals import math_ordinals, numbered_role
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
    """Project one authenticated occurrence through its own resolved page."""
    if ordinal_occurrence is None or ordinal_occurrence["original_ast"] != mapping:
        raise ValueError("HTML endpoints require the paired original and resolved ordinal")
    return html_endpoint_rows(ast, [ordinal_occurrence], observer, reader)[0]


def _projected_page(observer: dict[str, Any], source: dict[str, Any], reader: SnapshotReader) -> bytes:
    """Rebuild the exact page of the authenticated whole-document parser."""
    from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
    from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition
    from infrastructure.reporting.native_format_semantic_source import semantic_contract_ast, semantic_source_index

    body = observer["semantic_source"]["body"]
    raw = _held(body["ast"], reader)
    selection = source["source_admission"]["consumption"]
    artifact = NativeArtifact(observer["id"], "html", observer["input"]["path"])
    if selection["artifact_id"] != artifact.id:
        raise ValueError("HTML ordinal is bound to a different selected artifact")
    entries = source["source_bytes"]
    count = len(entries) - len(body["bibliographies"])
    if count < 1 or entries[count:] != body["bibliographies"]:
        raise ValueError("HTML ordinal lost its checked source and bibliography order")
    inputs = tuple(_held(row, reader) for row in entries[:count])
    sources = tuple((item.relative, item.content) for item in inputs)
    scope = selection["scope"]
    index = semantic_source_index(reader.root, scope, artifact, sources)
    owned = inputs if index is None else (inputs[index],)
    if selection["source_inputs"] != [
        {"path": item.relative, "sha256": item.sha256, "bytes": len(item.content)} for item in owned
    ]:
        raise ValueError("HTML ordinal changed the selected manuscript source roster")
    page = semantic_contract_ast(reader.root, scope, artifact, sources, raw.content)
    edition = resolve_text_edition(raw.content, tuple(item.content for item in inputs), index, page)
    characters = source["characters"]
    if (
        source["projected_ast_sha256"] != edition.page_sha256
        or characters["source_ast_sha256"] != edition.page_sha256
        or characters.get("edition") != edition.describe()
        or characters["digest"]
        != canonical_digest({key: value for key, value in characters.items() if key != "digest"})
    ):
        raise ValueError("HTML glyph runs lost their exact resolved writer edition")
    return page


def _visible_text(node: dict[str, Any]) -> str | None:
    kind = node["t"]
    if kind == "Str":
        return str(node["c"])
    if kind in {"Code", "CodeBlock"}:
        return str(node["c"][1])
    if kind in {"Space", "SoftBreak", "LineBreak"}:
        return "\n" if kind == "LineBreak" else " "
    return None


def _paired_roles(
    original: bytes,
    projected: bytes,
    occurrences: list[dict[str, Any]],
    *,
    equations: dict[str, NumberedDisplay] | None = None,
) -> list[list[tuple[dict[str, Any], dict[str, Any]]]]:
    """Pair two independently annotated parses by anchor and structural order.

    A preceding citation can change block and inline indices. Equal values
    confer no authority to choose a different run or to reverse two sites.
    """
    from infrastructure.reporting.native_code_native_endpoints import selected_ast_role_groups
    from infrastructure.reporting.native_format_pdf_semantic_plan import strict_ast

    left, right = strict_ast(original), strict_ast(projected)
    fields = ("input_index", "ordinal", "key", "payload_sha256", "input_payload_byte_range", "boundary_kind")
    forward: dict[tuple[Any, ...], tuple[Any, ...]] = {}
    reverse: dict[tuple[Any, ...], tuple[Any, ...]] = {}
    result = []
    originals = selected_ast_role_groups(left, [item["original_ast"] for item in occurrences])
    pages = selected_ast_role_groups(right, [item["contract_ast"] for item in occurrences])
    unchanged_blocks = left["blocks"] == right["blocks"]
    for occurrence, original_roles, resolved_roles in zip(occurrences, originals, pages, strict=True):
        source, page = occurrence["original_ast"], occurrence["contract_ast"]
        if (
            any(source[key] != page[key] for key in fields)
            or source["payload_sha256"] != occurrence["hydration"]["replacement_sha256"]
            or source["ordinal"] != occurrence["hydration"]["ordinal"]
            or source["key"] != occurrence["hydration"]["key"]
            or any(
                (source[side]["kind"], source[side]["offset"]) != (page[side]["kind"], page[side]["offset"])
                for side in ("start", "end")
                if source[side]["kind"] == "literal-codepoint" or page[side]["kind"] == "literal-codepoint"
            )
        ):
            raise ValueError("HTML ordinal changed its selected payload or literal boundaries")
        if occurrence["original_ast"].get("boundary_kind") == "containing-table":
            # A hydrated table token replaces a complete source table block.
            # Its descendants include the writer's crossref-numbered caption
            # and link rewrite, which are checked by the complete table and
            # semantic survival witnesses rather than paired glyph-by-glyph.
            original_roles = [role for role in original_roles if role["kind"] == "Table"]
            resolved_roles = [role for role in resolved_roles if role["kind"] == "Table"]
        if len(original_roles) != len(resolved_roles):
            raise ValueError("HTML ordinal has ambiguous original and projected roles")
        pairs = []
        for a, b in zip(original_roles, resolved_roles, strict=True):
            src_path, dst_path = tuple(a["ast_path"]), tuple(b["ast_path"])
            original_node = _node_at(left, a["ast_path"])
            projected_node = _node_at(right, b["ast_path"])
            if (
                a["kind"] != b["kind"]
                or unchanged_blocks
                and src_path != dst_path
                or _visible_text(original_node) != _visible_text(projected_node)
                or a["kind"] in {"Math", "RawInline", "RawBlock"}
                and original_node != projected_node
                and not (
                    a["kind"] == "Math" and equations and numbered_role(left, right, src_path, dst_path, equations)
                )
                or forward.setdefault(src_path, dst_path) != dst_path
                or reverse.setdefault(dst_path, src_path) != src_path
            ):
                raise ValueError("HTML ordinal changed an exact source role, sign, text or projected location")
            pairs.append((a, b))
        result.append(pairs)

    # These are corresponding actual Pandoc structural positions. The caller
    # has already replayed both annotated ASTs; this additional check refuses
    # exchanged duplicates even if all their literal text is identical.
    def order(path: tuple[Any, ...]) -> tuple[Any, ...]:
        return tuple((0, item) if isinstance(item, int) else (1, item) for item in path)

    if [forward[path] for path in sorted(forward, key=order)] != sorted(reverse, key=order):
        raise ValueError("HTML ordinal reversed the projected order of selected source occurrences")
    return result


def html_endpoint_rows(
    ast: bytes, occurrences: list[dict[str, Any]], observer: dict[str, Any], reader: SnapshotReader
) -> list[dict[str, Any]]:
    """Project checked own-original ordinals to existing complete browser roles.

    Caller first performs its genuine whole browser replay. This DATA projection
    consumes that checked packet; it cannot authenticate a browser from JSON.
    Calibrated Source characters are reconstructed with the existing pure
    adapter from the already authenticated held reference, never recalibrated.
    """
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
    if "observation" in browser:
        browser = browser["observation"]
    source = browser["source_fidelity"]
    if (
        not isinstance(source, dict)
        or source["original_ast_sha256"] != hashlib.sha256(ast).hexdigest()
        or source["digest"] != canonical_digest({key: value for key, value in source.items() if key != "digest"})
    ):
        raise ValueError("HTML endpoints require their actual own pre-transform Source AST identity")
    projected = _projected_page(observer, source, reader)
    resolved = strict_ast(projected)
    survival = observer["semantic_source"]["body"]["original_source"]["survival"]
    equations = survival.get("numbered_displays", {})
    paired = _paired_roles(ast, projected, occurrences, equations=equations)
    outputs: list[dict[str, Any]] = [{"roles": [], "residuals": []} for _ in occurrences]
    original_contract = survival["contract"]
    original_math = original_contract["mathematical_sources"]
    projected_math = observer["content_contract"]["mathematical_sources"]
    math_positions = math_ordinals(original_math, projected_math, equations)
    expected_math = [tex for _, tex in projected_math]
    for viewport in browser["viewports"]:
        width = viewport["dom"]["width"]
        dom, fidelity = viewport["dom"], viewport["fidelity"]
        regions = viewport["pixels"]["math_regions"] if math_positions else []
        complete_math = (
            bool(math_positions)
            and expected_math == dom["source_math"]
            and len(dom["math"]) == len(expected_math)
            and [row["math_index"] for row in regions] == list(range(len(expected_math)))
        )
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
        viewport_residuals = list(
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
        glyph_rows: dict[str, list[dict[str, Any]]] = {}
        shaped: dict[str, list[dict[str, Any]]] = {}
        for character in mapped["characters"]:
            glyph_rows.setdefault(character["source_run_id"], []).append(character)
        for line in scene["glyphs"] if scene else ():
            if "shaped_run" in line:
                shaped.setdefault(line["shaped_run"]["source_run_id"], []).append(line)
        ink_rows = {} if ink is None else {row["source_id"]: row for row in ink["glyphs"]}
        if ink is not None and len(ink_rows) != len(ink["glyphs"]):
            raise ValueError("HTML native ink contains duplicate glyph witnesses")
        for output, pairs in zip(outputs, paired, strict=True):
            output["residuals"].extend(viewport_residuals)
            for role, projected_role in pairs:
                path, kind = role["ast_path"], role["kind"]
                identity = "/".join(map(str, path))
                projected_path = projected_role["ast_path"]
                projected_id = "/".join(map(str, projected_path))
                endpoints = []
                if kind in {"Str", "Code", "CodeBlock", "Space", "SoftBreak", "LineBreak"}:
                    run = run_by_id.get("glyph-source:" + projected_id)
                    if run is not None:
                        if (
                            run["text"] != _visible_text(_node_at(resolved, projected_path))
                            or run["text_sha256"] != hashlib.sha256(run["text"].encode()).hexdigest()
                        ):
                            raise ValueError("HTML endpoint run differs from its projected AST text")
                        expected = [index for index, char in enumerate(run["text"]) if not char.isspace()]
                        actual = glyph_rows.get(run["source_id"], [])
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
                        lines = shaped.get(run["source_id"], [])
                        observed = [ink_rows[line["source_id"]] for line in lines if line["source_id"] in ink_rows]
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
                        [projected_role],
                        original_contract["table_sources"],
                        observer["content_contract"]["table_sources"],
                        viewport["structure"]["tables"],
                        source["column_allocation"],
                        components["column_allocation"],
                    )
                    if table is not None and _node_at(document, path)["t"] == "Table":
                        endpoints.append(table)
                elif kind == "Math" and complete_math:
                    position = math_positions.get(("ast:" + identity, "ast:" + projected_id))
                    if position is not None:
                        endpoints.append(
                            {
                                "role": "complete-HTML-ordered-Source-Math-location",
                                "source": original_math[position],
                                "projected": projected_math[position],
                                "native": dom["math"][position],
                                "native_ink_region": regions[position],
                                "claim_boundary": "native location; independent MathJax shaping/ink residuals retained",
                            }
                        )
                if endpoints:
                    output["roles"].append(
                        {**role, "projected_ast_path": projected_path, "viewport_width": width, "endpoints": endpoints}
                    )
                else:
                    output["residuals"].append(f"selected-HTML-native-containing-role:{width}:{identity}:{kind}")
    remaining(deadline)
    if not reader.unchanged():
        raise ValueError("HTML endpoint Source/native evidence changed during complete projection")
    return outputs
