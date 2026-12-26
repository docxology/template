"""Authenticate the projected Web operand for independent HTML observers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.rendering._web_mermaid_source import (
    WEB_MERMAID_RASTER_SUBDIR,
    WEB_MERMAID_WRITER_RELATIVE,
    WebMermaidSource,
    project_web_mermaid_figures,
    web_mermaid_sources,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_stage_child_custody import NativeStageChildReaderOperation
from infrastructure.reporting.native_stage_child_scope import WEB_RENDERER_SCHEMA
from infrastructure.reporting.native_web_mermaid_projection import reconstruct_web_mermaid_writer
from infrastructure.reporting.native_web_mermaid_source_call import (
    FROZEN_SOURCE_NAME,
    SCHEMA as WEB_PARSER_SCHEMA,
    replay_source_native_web_mermaid_parsers,
)
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact

_WRITER_MODULES = (
    "reporting/native_renderer_source_call.py",
    "rendering/web_renderer.py",
    "rendering/_web_mermaid_writer.py",
    "rendering/combined_native_commands.py",
)


def _binding(item: ArtifactSnapshot) -> dict[str, str]:
    return {"path": item.relative, "sha256": item.sha256}


@dataclass(frozen=True)
class WebSemanticInput:
    """Data from a genuine render stage and independently recomposed Source."""

    writer: ArtifactSnapshot
    canonical: ArtifactSnapshot
    renderer: ArtifactSnapshot
    occurrences: tuple[dict[str, Any], ...]
    pandoc_identity: tuple[str, str]

    def binding(self) -> dict[str, Any]:
        return {
            "writer": _binding(self.writer),
            "canonical": _binding(self.canonical),
            "renderer": _binding(self.renderer),
            "occurrences": list(self.occurrences),
            "pandoc": list(self.pandoc_identity),
        }


def _actual_stage(
    scope: str,
    run_id: str,
    reader: SnapshotReader,
) -> tuple[NativeStageChildReaderOperation, SnapshotReader]:
    from infrastructure.reporting.native_format_joint_source import require_native_operation
    from infrastructure.reporting.native_tool_producer import current_native_producer_operation

    current = reader.native_control_operation
    if type(current) is NativeStageChildReaderOperation:
        stage = current
        stage_reader = reader
    else:
        owner = current_native_producer_operation()
        if owner is not None and reader.native_producer_operation is owner and reader.native_operation is None:
            from infrastructure.reporting.native_stage_child_custody import live_stage_source_interval

            with live_stage_source_interval(owner, reader, run_id=run_id, deadline=owner.deadline):
                stage = NativeStageChildReaderOperation(
                    owner.source,
                    reader,
                    list(owner._stage_children_data(SnapshotReader(reader.root))),
                    scope=scope,
                    run_id=run_id,
                    deadline=owner.deadline,
                )
                stage_reader = SnapshotReader(
                    reader.root,
                    native_operation=reader.native_operation,
                    native_producer_operation=reader.native_producer_operation,
                    native_control_operation=stage,
                )
                if stage.scope != scope or stage.run_id != run_id:
                    raise ValueError("projected Web semantics requires the exact same render scope and run")
                stage.verify(stage_reader)
            return stage, stage_reader
        else:
            operation = require_native_operation(reader)
            original = operation.originals.get(scope)
            if original is None or original.run_id != run_id:
                raise ValueError("projected Web semantics requires the exact externally held original scope/run")
            execution = _file(
                {
                    "path": original.native_execution_relative,
                    "sha256": original.native_execution_sha256,
                },
                reader,
            ).json_object()
            if execution.get("scope") != scope or execution.get("run_id") != run_id:
                raise ValueError("projected Web semantics source changed its actual original execution scope")
            stage = NativeStageChildReaderOperation(
                operation.source,
                reader,
                execution["stage_children"],
                scope=scope,
                run_id=run_id,
                deadline=operation.deadline,
            )
        stage_reader = SnapshotReader(
            reader.root,
            native_operation=reader.native_operation,
            native_producer_operation=reader.native_producer_operation,
            native_control_operation=stage,
        )
    if stage.scope != scope or stage.run_id != run_id:
        raise ValueError("projected Web semantics requires the exact same render scope and run")
    stage.verify(stage_reader)
    return stage, stage_reader


def admitted_web_semantic_input(
    scope: str,
    artifact: NativeArtifact,
    reader: SnapshotReader,
    canonical: bytes,
    *,
    run_id: str,
) -> WebSemanticInput | None:
    """Hold only exact projected manuscript and owned section writer input."""
    from infrastructure.reporting.native_mermaid_production_tool import SCHEMA as MERMAID_SCHEMA
    from infrastructure.reporting.native_mermaid_production_tool import replay_source_native_mermaid_command
    from infrastructure.reporting.native_tool_replay import validate_original_native_tool

    if artifact.id != "manuscript:html" and not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        return None
    relative = f"projects/{scope}/output/{WEB_MERMAID_WRITER_RELATIVE}"
    if not reader.public_path(relative).exists():
        return None
    writer = reader.read(relative)
    if writer.content == canonical:
        return None  # No Mermaid substitution is requested by this source.
    from infrastructure.reporting.native_stage_child_custody import stage_live_source_interval

    stage, held_reader = _actual_stage(scope, run_id, reader)
    result = None
    with stage_live_source_interval(stage, held_reader):
        for _, authority in stage._authenticated_descendants(held_reader):
            original_project = Path(authority["source"]["current_mirror"]["root"]) / "projects" / scope
            raster_dir = original_project / "output/figures/mermaid_inline" / WEB_MERMAID_RASTER_SUBDIR
            parsers = None
            producers: list[dict[str, Any]] = []
            for binding in authority["event"].json_object()["stage_artifacts"]:
                selected = _file(binding, held_reader)
                raw = selected.json_object()
                schema = raw.get("schema_version")
                if schema == WEB_PARSER_SCHEMA:
                    if parsers is not None or result is not None:
                        raise ValueError("semantic Web parser cohort is repeated or follows the declared writer")
                    parsers = replay_source_native_web_mermaid_parsers(binding, held_reader, stage)
                elif schema == MERMAID_SCHEMA and Path(raw["output_label"]).is_relative_to(raster_dir):
                    if result is not None:
                        raise ValueError("semantic Web producer cohort follows the declared writer")
                    producers.append(replay_source_native_mermaid_command(binding, held_reader, stage))
                elif schema == WEB_RENDERER_SCHEMA:
                    if result is not None:
                        raise ValueError("semantic Web input is declared by more than one writer")
                    actual = stage.authenticate_artifact(
                        binding,
                        held_reader,
                        run_id=run_id,
                        required_sdk_modules=_WRITER_MODULES,
                    )
                    final_binding = raw["tool_artifacts"][-1]
                    final = _file(final_binding, held_reader).json_object()
                    validate_original_native_tool(
                        final_binding, final, held_reader, run_id=run_id, required_sdk_modules=_WRITER_MODULES
                    )
                    source = _file(raw["web_source"], held_reader)
                    label = str(original_project / "output" / WEB_MERMAID_WRITER_RELATIVE)
                    inputs = [row for row in final["consumed_input_artifacts"] if row["observation"]["path"] == label]
                    if (
                        actual["event"] != selected
                        or raw["writer"] != "html"
                        or raw["render_inputs"][0] != _binding(writer)
                        or source.path != selected.path.parent / FROZEN_SOURCE_NAME
                        or source.content != canonical
                        or final["tool"] != "pandoc"
                        or final["purpose"] != "source-renderer"
                        or final["command"] != raw["command"]
                        or final["cwd"] != raw["cwd"]
                        or len(final["command"]) < 2
                        or final["command"][1] != label
                        or len(inputs) != 1
                        or _file(inputs[0]["artifact"], held_reader).content != writer.content
                    ):
                        raise ValueError(
                            "semantic Web evidence differs from actual canonical and consumed Pandoc operands"
                        )
                    identity = (final["executable"], final["executable_sha256"])
                    occurrences = reconstruct_web_mermaid_writer(
                        canonical,
                        writer,
                        held_reader,
                        original_project=original_project,
                        parsers=parsers,
                        producers=producers,
                        pandoc_identity=identity,
                    )
                    if not occurrences:
                        raise ValueError("changed semantic Web operand omitted a genuine Mermaid transition")
                    result = WebSemanticInput(writer, source, selected, tuple(occurrences), identity)
        if result is None or not held_reader.unchanged() or not reader.unchanged():
            raise ValueError("projected semantic Web operand lacks one unchanged genuine render-stage witness")
        stage.verify(held_reader)
    return result


def authored_mermaid_comparison(
    raw: str,
    first: bytes,
    second: bytes,
    web: WebSemanticInput,
) -> str:
    """Derive the comparison view using exact corresponding authored ranges."""
    admitted = {row["ordinal"]: row for row in web.occurrences}
    if len(admitted) != len(web.occurrences):
        raise ValueError("semantic Web input repeats an authored Mermaid occurrence")
    selected: dict[WebMermaidSource, str] = {}
    for source in web_mermaid_sources(raw, first, second):
        row = admitted.get(source.producer_ordinal)
        if row is None:
            continue
        if (
            row["source_sha256"] != source.source_sha256
            or row["raw_dsl_sha256"] != source.original_dsl_sha256
            or row["normalized_dsl_sha256"] != source.normal_dsl_sha256
            or row["raster_uri"] != source.raster_uri
        ):
            raise ValueError("semantic Web Mermaid occurrence differs from exact original source range")
        selected[source] = source.raster_uri
    if len(selected) != len(admitted):
        raise ValueError("semantic Web source omitted an independently admitted original Mermaid occurrence")
    return project_web_mermaid_figures(raw, first, second, selected)
