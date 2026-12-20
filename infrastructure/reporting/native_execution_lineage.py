"""Join authenticated execution boundaries to exact manuscript and figure bytes.

Called independently for the original and fresh replay. The enclosing verifier
authenticates every stage, complete configured test result and source identity.
Here we identify *which* completed stage supplied each consumed body. Native
occurrence and visual checks are deliberately separate requirements.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from infrastructure.core.analysis_data_custody import MAX_FILE_BYTES
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_hydration_lineage import verified_sites
from infrastructure.reporting.native_selected_manuscript_transforms import binding
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.native_transmission_lineage import transmission_lineage
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

BOUNDARY_EDGE = "analysis-to-render-hydration-boundary-intervening-metadata-and-resource-custody"
INLINE_EDGE = "actual-inline-mermaid-render-cache-origin-and-consuming-native-asset-lineage"
HYDRATION_STAGE = "hydration:scripts/z_generate_manuscript_variables.py"
# Exact Stage 03 mutable_artifacts in infrastructure/core/pipeline/pipeline.yaml.
_RENDER_METADATA = frozenset(
    {
        "output/data/artifact_contract_index.json",
        "output/data/artifact_provenance.json",
        "output/data/manuscript_metadata.json",
    }
)
Origin = tuple[str, dict[str, Any]]


def _index(boundary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = boundary["records"]
    result = {row["path"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("analysis boundary repeated an actual input or output path")
    return result


def completed_origins(
    stages: list[dict[str, Any]], scope: str, *, transmission: dict[str, Any] | None = None
) -> tuple[dict[str, Origin], bool]:
    """Trace the last successful writer without attributing cached or intervening files."""
    # The render pipeline regenerates both boundaries before hydration.
    # Require every such input to match the independently replayed product.
    products = {}
    if transmission is not None:
        products = {
            PurePosixPath(item["path"]).relative_to(PurePosixPath("projects") / scope).as_posix(): item
            for item in (*transmission["boundaries"], *transmission["figures"], transmission["manifest"])
        }
    latest: dict[str, Origin] = {}
    previous: dict[str, dict[str, Any]] | None = None
    hydration = False
    seen = set()
    for stage in stages:
        key = stage["stage_key"]
        process = stage["observed_process"]
        native = stage["native_stage_original"]
        status = (
            process["original_exit_code"],
            process["observed_exit_code"],
            native["actual_signed_os_exit"],
            native["script_completion_intent"],
        )
        if (
            hydration
            or key in seen
            or not (key.startswith("analysis:") or key == HYDRATION_STAGE)
            or stage["script"]["path"] != f"projects/{scope}/{key.partition(':')[2]}"
            or process["pid"] != native["worker_pid"]
            or not process["request_digest"]
            or not process["analysis_nonce"]
            or process["timed_out"] is not False
            or process["custody_refused"] is not False
            or any(type(code) is not int or code != 0 for code in status)
        ):
            raise ValueError("generated manuscript inputs require a completed successful original stage")
        seen.add(key)
        inputs, outputs = _index(stage["incoming"]), _index(stage["outgoing"])
        hydration = key == HYDRATION_STAGE
        if previous is not None:
            # Metadata reports are separate Core outputs. Demand continuity
            # for every data, figure, manuscript, config and resource input.
            changed = {name for name in previous.keys() | inputs.keys() if previous.get(name) != inputs.get(name)}
            for name in changed:
                if not hydration or (
                    name not in _RENDER_METADATA
                    and (
                        name not in products
                        or name not in inputs
                        or any(inputs[name][key] != products[name][key] for key in ("sha256", "bytes"))
                    )
                ):
                    raise ValueError("supervised analysis lost custody of a hydration input or resource")
                latest.pop(name, None)
        for name in inputs.keys() - outputs.keys():
            latest.pop(name, None)
        for name, row in outputs.items():
            if not name.startswith("output/") or inputs.get(name) == row:
                continue
            retained = row["retained"]
            if (
                retained["path"] != f"projects/{scope}/{row['retained_path']}"
                or retained["sha256"] != row["sha256"]
                or retained["bytes"] != row["bytes"]
                or not row["native_identity"]
            ):
                raise ValueError("completed producer lost its exact retained output body")
            latest[name] = (key, row)
        previous = outputs
    return latest, hydration


def _origin(
    body: dict[str, Any], project: PurePosixPath, latest: dict[str, Origin], reader: SnapshotReader
) -> dict[str, Any]:
    name = PurePosixPath(body["path"]).relative_to(project).as_posix()
    if name not in latest:
        raise ValueError("selected generated input has no successful same-run producer: " + name)
    stage, row = latest[name]
    actual = reader.read(body["path"], max_bytes=MAX_FILE_BYTES)
    held = reader.read(row["retained"]["path"], max_bytes=MAX_FILE_BYTES)
    if binding(actual) != body or binding(held) != row["retained"] or actual.content != held.content:
        raise ValueError("selected generated body differs from its original retained output: " + name)
    return {"producer_stage": stage, "body": body, "original_retained": row["retained"]}


def inline_figure_origins(
    hydration: dict[str, Any], commands: list[dict[str, Any]], reader: SnapshotReader
) -> list[dict[str, Any]]:
    """Match exact inline positions to authenticated signed renderer returns.

    Production disables cache reuse under its native owner. Multiple formats
    may render the same stem. Every retained writer must agree on its bytes.
    Caller admission separately authenticates the loader and actual process.
    """
    rows = hydration["pdf_recomposition"]["mermaid_transformations"]
    result = []
    for row in rows:
        if "png" not in row or "source" not in row:
            continue
        image = reader.read(row["png"]["path"])
        source = reader.read(row["source"]["path"])
        if binding(image) != row["png"] or binding(source) != row["source"]:
            raise ValueError("inline Mermaid selected bytes changed after source reconstruction")
        matches = [
            item
            for item in commands
            if item["role"] == "inline" and item["output_label"].endswith("/" + image.relative)
        ]
        if not matches:
            continue
        for command in matches:
            tools = command["tool_artifacts"]
            if len(tools) != 1:
                raise ValueError("inline Mermaid lacks the exact actual output writer")
            tool = _file(tools[0], reader).json_object()
            if (
                command["scope"] != hydration["scope"]
                or command["source_binding"] != hydration["source_binding"]
                or tool["run_id"] != command["run_id"]
                or tool["command"] != command["command"]
                or tool["original_exit_code"] != 0
                or tool["exit_code"] != 0
                or tool["timed_out"] is not False
                or tool["custody_refused"] is not False
                or _file(command["raw_source"], reader).sha256 != row["raw_fence_body_sha256"]
                or _file(command["normalized_source"], reader).content != source.content
                or _file(command["output"], reader).content != image.content
            ):
                raise ValueError("inline Mermaid asset lacks its exact successful original production")
        result.append({"body": row["png"], "producer_stage": "render:inline-mermaid", "ordinal": row["ordinal"]})
    return result


def executed_manuscript_inputs(
    source: NativeSourceContext,
    reader: SnapshotReader,
    analysis: dict[str, Any],
    hydration: dict[str, Any],
    *,
    deadline: float,
    mermaid_commands: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Recompute writer output and retained byte provenance under the calling role."""
    remaining(deadline)
    scope = analysis["scope"]
    if (
        reader.root != source.bindings.current_root
        or analysis["source_binding"] != [source.reference.commit, source.reference.source_identity]
        or any(analysis[key] != hydration[key] for key in ("scope", "pipeline_run_id", "source_binding", "plan_digest"))
    ):
        raise ValueError("execution lineage requires the same held Source and supervised run")
    project = PurePosixPath("projects") / scope
    stages = analysis["ordered_stages"]
    transmission = transmission_lineage(scope, hydration, stages, reader)
    latest, bridge = completed_origins(stages, scope, transmission=transmission)
    for stage in stages:
        script = reader.read(stage["script"]["path"])
        if binding(script) != stage["script"] or script.content != source.reference.read(script.relative):
            raise ValueError("selected producer script changed from its independently admitted Source")
    inputs = [item["consumed"] for item in hydration["ordered_inputs"]]
    sources = tuple((item["path"], reader.read(item["path"]).content) for item in inputs)
    _, occurrences = verified_sites(sources, hydration, reader, source)
    variable = hydration["variables"]
    if occurrences and variable is None:
        raise ValueError("selected generated values lack their original variable payload")
    original = None if variable is None else _origin(variable, project, latest, reader)
    if original is not None and bridge and original["producer_stage"] != HYDRATION_STAGE:
        raise ValueError("selected variables were not produced by the supervised hydration stage")
    generated = []
    for row in analysis["produced_current_bodies"]:
        remaining(deadline)
        checked = _origin(row["body"], project, latest, reader)
        if checked != row:
            raise ValueError("selected role does not match its latest completed original producer")
        generated.append(checked)
    inline = inline_figure_origins(hydration, mermaid_commands or [], reader)
    if not reader.unchanged():
        raise ValueError("selected manuscript execution inputs changed before closing custody")
    remaining(deadline)
    body = {
        "scope": scope,
        "source_binding": analysis["source_binding"],
        "pipeline_run_id": analysis["pipeline_run_id"],
        "plan_digest": analysis["plan_digest"],
        "analysis_digest": analysis["content_digest"],
        "hydration_digest": hydration["content_digest"],
        "source_inputs": inputs,
        "variables": original,
        "occurrences_digest": canonical_digest(occurrences),
        "generated": generated,
        "hydration_bridge": bridge,
        "transmission": transmission,
        "inline_figures": inline,
    }
    return {**body, "content_digest": canonical_digest(body)}
