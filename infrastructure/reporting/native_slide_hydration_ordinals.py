"""Prove a slide section's selected values against its actual resolved AST and paint."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from infrastructure.rendering.manuscript_ordinal_anchors import (
    annotate_manuscript_ordinals,
    require_complete_ordinal_ast_equivalence,
    require_unannotated_parser_bytes,
)
from infrastructure.reporting.native_code_native_endpoints import selected_ast_roles
from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool
from infrastructure.reporting.native_format_portable_custody import producer_path
from infrastructure.reporting.native_hydration_lineage import Site
from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime
from infrastructure.reporting.native_selected_manuscript_transforms import binding
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

PURPOSE = "source-hydration-ordinal-slide-ast"


def slide_assets(observer: dict[str, Any], scope: str, reader: SnapshotReader) -> list[tuple[str, dict[str, str]]]:
    """Resolve the exact chapter image occurrences under the Beamer figures policy."""
    contract = observer["manuscript_projection"]["source"]["contract"]
    source_paint = observer["observation"]["source_paint"]
    if source_paint["contract"] != contract:
        raise ValueError("slide image ledger changed the complete Source paint contract")
    result = []
    for item in contract["occurrences"]:
        if item["kind"] != "image":
            continue
        target = urlsplit(item["target"])
        filename = Path(target.path).name
        if (
            target.scheme
            or target.netloc
            or target.query
            or target.fragment
            or "\\" in target.path
            or filename in {"", ".", ".."}
        ):
            raise ValueError("slide image target escaped the actual figures directory")
        image = reader.read(f"projects/{scope}/output/figures/{filename}")
        result.append((item["identity"], {"path": image.relative, "sha256": image.sha256}))
    return result


def _normalized(output: str, has_bibliography: bool) -> bytes:
    """Apply exactly the metadata projection of observe_manuscript_slide_source."""
    document = json.loads(output)
    if has_bibliography:
        for name in ("bibliography", "suppress-bibliography"):
            document.get("meta", {}).pop(name, None)
    return (json.dumps(document, sort_keys=True, ensure_ascii=False) + "\n").encode()


def slide_paint_endpoints(ast: bytes, position: dict[str, Any], observer: dict[str, Any]) -> dict[str, Any]:
    """Join real structural sites to the section's complete instrumented native paint."""
    source = observer["manuscript_projection"]["source"]
    paint = observer["observation"]["source_paint"]
    if paint["contract"] != source["contract"] or paint["findings"] or paint["blockers"]:
        return {"roles": [], "residuals": ["selected-slide-complete-paint-unavailable"]}
    painted = {item["identity"]: item for item in paint["occurrences"]}
    if len(painted) != len(paint["occurrences"]):
        raise ValueError("slide native paint repeated a selected AST identity")
    roles = []
    residuals = []
    for role in selected_ast_roles(ast, position):
        if role["kind"] in {"Space", "SoftBreak", "LineBreak", "Table"}:
            # Structural separators have no individual glyph. The complete
            # resolved AST and every painted descendant are still checked.
            continue
        identity = "/".join(map(str, role["ast_path"]))
        if identity in painted:
            roles.append({**role, "endpoints": [painted[identity]]})
        else:
            residuals.append("selected-slide-native-containing-role:" + identity)
    if not roles:
        residuals.append("selected-slide-no-painted-occurrence")
    return {"roles": roles, "residuals": residuals}


def slide_ordinals(
    observer: dict[str, Any],
    selected: list[dict[str, Any]],
    sites: tuple[Site, ...],
    reader: SnapshotReader,
    run_id: str,
    *,
    runtime: CitationRuntime | None = None,
    retained: dict[str, Any] | None = None,
    custody: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Observe or independently reconstruct the one selected slide parser invocation."""
    source = observer["manuscript_projection"]["source"]
    plan = source["plan"]
    section = _file(plan["source"], reader)
    actual = _file(source["ast"], reader)
    parsed = source["parsed_contract"]
    if parsed["ast_sha256"] != actual.sha256 or parsed["sources"] != source["contract"]["sources"]:
        raise ValueError("slide native endpoint changed its independently parsed AST")
    tool = _file(source["tool_artifacts"][1], reader).json_object()
    bibliographies = plan["bibliographies"]
    if (
        tool["purpose"] != "resolved-source-ast"
        or tool["run_id"] != run_id
        or _normalized(tool["stdout"], bool(bibliographies)) != actual.content
        or [row["artifact"]["sha256"] for row in tool["consumed_input_artifacts"]]
        != [section.sha256, *(row["sha256"] for row in bibliographies)]
    ):
        raise ValueError("slide ordinal lacks the exact complete owned parser inputs")
    bodies, anchors = annotate_manuscript_ordinals((section.content,), sites)
    spans = require_unannotated_parser_bytes(bodies[0], section.content, anchors)
    if runtime is not None:
        owner = current_native_producer_operation()
        if owner is None or owner.run_id != run_id or owner.deadline != runtime.deadline or retained is not None:
            raise ValueError("slide parser requires the genuine active Source clock")
        markdown = runtime.freeze("ordinal-slide.md", bodies[0])
        frozen = tuple(Path(row["observation"]["path"]) for row in tool["consumed_input_artifacts"][1:])
        observed = runtime.tool(
            "pandoc",
            [str(markdown), *tool["command"][2:]],
            PURPOSE,
            cwd=Path(tool["cwd"]),
            input_paths=(markdown, *frozen),
        )
        tool_binding = runtime.tools[-1]
        owner.validate_tool(tool_binding, observed, reader, run_id=run_id)
        held = reader.read(markdown.relative_to(reader.root).as_posix())
    else:
        from infrastructure.reporting.native_tool_replay import validate_original_native_tool

        if retained is None or custody is None:
            raise ValueError("slide parser replay lacks original custody or its retained evidence")
        held = reader.read(retained["annotated_markdown"]["path"])
        tool_binding = retained["tool"]
        observed = _tool(
            tool_binding,
            reader,
            run_id,
            "pandoc",
            PURPOSE,
            [str(producer_path(custody, reader.root, held.path)), *tool["command"][2:]],
        )
        validate_original_native_tool(
            tool_binding,
            observed,
            reader,
            run_id=run_id,
            required_sdk_modules=(
                "reporting/native_tool_process.py",
                "reporting/native_pdf_citation_runtime.py",
                "reporting/native_slide_hydration_ordinals.py",
                "reporting/native_code_native_locations.py",
            ),
        )
    if (
        held.content != bodies[0]
        or any(observed[k] != tool[k] for k in ("cwd", "executable", "executable_sha256", "environment_digest"))
        or [row["artifact"]["sha256"] for row in observed["consumed_input_artifacts"]]
        != [held.sha256, *(row["sha256"] for row in bibliographies)]
    ):
        raise ValueError("slide ordinal changed the supplied Source, bibliography or actual parser runtime")
    annotated = _normalized(observed["stdout"], bool(bibliographies))
    mapping = require_complete_ordinal_ast_equivalence(annotated, actual.content, anchors)
    result = {
        "run_id": run_id,
        "comparison_completed": True,
        "tool": tool_binding,
        "actual_parser_ast": binding(actual),
        "annotated_markdown": binding(held),
        "occurrences": [
            {"hydration": item, "parser_byte_range": list(span), "ast": position}
            for item, span, position in zip(selected, spans, mapping, strict=True)
        ],
    }
    if retained is not None and result != retained:
        raise ValueError("slide ordinals changed the complete original occurrence map")
    return result
