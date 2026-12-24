"""Join authenticated execution boundaries to exact manuscript and figure bytes.

Called independently for the original and fresh replay. The enclosing verifier
authenticates every stage, complete configured test result and source identity.
Here we identify *which* completed stage supplied each consumed body. Native
occurrence and visual checks are deliberately separate requirements.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
from typing import Any

from infrastructure.core.analysis_data_custody import MAX_FILE_BYTES
from infrastructure.core.analysis_data_custody import same_analysis_body as _same_body
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_figure_production import figure_inputs, figure_programs
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_hydration_lineage import verified_sites
from infrastructure.reporting.native_literature_inputs import (
    LITERATURE_SCOPES,
    literature_corpus,
    require_literature_variables,
)
from infrastructure.reporting.native_selected_manuscript_transforms import binding
from infrastructure.reporting.native_sia_metrics import require_sia_metrics
from infrastructure.reporting.native_source_external_admission import NativeSourceContext, SourceRecords
from infrastructure.reporting.native_transmission_lineage import transmission_lineage
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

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
Origin = tuple[str, dict[str, Any], dict[str, Any]]


def _index(boundary: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = boundary["records"]
    result = {row["path"]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError("analysis boundary repeated an actual input or output path")
    return result


def _read_semantics(reads: list[dict[str, Any]]) -> str:
    return canonical_digest(
        [{key: read[key] for key in ("ordinal", "path", "sha256", "bytes", "consumer", "origin")} for read in reads]
    )


def _observed_writes(
    stage: dict[str, Any],
    scope: str,
    inputs: dict[str, dict[str, Any]],
    outputs: dict[str, dict[str, Any]],
    prior: dict[str, Origin],
) -> dict[str, dict[str, Any]]:
    """Use authenticated completed operations, never an inventory delta.

    The upstream worker replayer has opened each event's blob and Source
    frame. Check the exact final write and temporal read prefix here. A
    prior read is an observed input, not by itself a scientific dependency.
    """
    graph = stage.get("registered_returned_reads")
    if graph is None:
        return {}
    reads = graph["records"]
    writes = graph["completed_writes"]["records"]
    if not writes:
        return {}
    raw_reads = [{k: v for k, v in row.items() if k not in {"retained", "consumer_source"}} for row in reads]
    # Auxiliary reads (for example probing a prior output) are temporal
    # observations only. Selected dependencies need a distinct same-run
    # origin and a matching earlier read, checked in _check_variable_domain.
    for index, read in enumerate(reads, 1):
        name = read["path"]
        if read["ordinal"] != index:
            raise ValueError("selected writer changed the order of its actual returned reads")
        if read["origin"] == "original-incoming-body":
            previous = inputs.get(name)
            if previous is None or not _same_body(previous, read):
                raise ValueError("selected incoming read differs from its original held body")
        elif read["origin"].startswith("actual-completed-Source-write:"):
            number = int(read["origin"].split(":")[1])
            if not 1 <= number <= len(writes):
                raise ValueError("selected input has no matching earlier completed write")
            previous = writes[number - 1]
            if (
                previous["ordinal"] != number
                or previous["prior_registered_read_count"] >= index
                or not _same_body(previous, read)
            ):
                raise ValueError("selected read differs from its earlier completed write")
        elif read["origin"] != "not-unchanged-selected-incoming-body; original-write-causality-unqualified":
            raise ValueError("selected read changed its actual origin classification")
    final = {row["path"]: row for row in writes}
    selected: dict[str, dict[str, Any]] = {}
    prefixes: dict[int, tuple[str, str]] = {}
    for name, event in final.items():
        row = outputs.get(name)
        if row is None or not _same_body(event, row):
            raise ValueError("selected completed write differs from the actual final stage body")
        if not name.startswith("output/"):
            raise ValueError("selected completed write escaped the output tree")
        producer = event["producer"]
        count = event["prior_registered_read_count"]
        if (
            not 1 <= event["ordinal"] <= len(writes)
            or writes[event["ordinal"] - 1] != event
            or not 0 <= count <= len(reads)
            or event["retained"] != {"path": row["retained"]["path"], "sha256": row["sha256"]}
            or event["producer_source"] != {"path": producer["source"], "sha256": producer["source_sha256"]}
            or not producer["source"].startswith(f"projects/{scope}/")
            or not producer["function"]
            or producer["line"] < 1
        ):
            raise ValueError("selected output lacks its own completed project Source write")
        if count not in prefixes:
            prefixes[count] = canonical_digest(raw_reads[:count]), _read_semantics(reads[:count])
        expected, semantic = prefixes[count]
        if event["prior_registered_read_prefix_digest"] != expected:
            raise ValueError("selected output changed its ordered registered read prefix")
        selected[name] = {
            "ordinal": event["ordinal"],
            "producer": producer,
            "prior_read_count": count,
            "read_semantics": semantic,
        }
        if name.startswith("output/figures/"):
            proof = figure_inputs(scope, name, stage, event, prior)
            if proof is not None:
                selected[name]["figure_inputs"] = proof
    return selected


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
        witnessed = _observed_writes(stage, scope, inputs, outputs, latest)
        for name in inputs.keys() - outputs.keys():
            latest.pop(name, None)
        for name, row in outputs.items():
            if not name.startswith("output/") or inputs.get(name) == row and name not in witnessed:
                continue
            retained = row["retained"]
            if (
                retained["path"] != f"projects/{scope}/{row['retained_path']}"
                or retained["sha256"] != row["sha256"]
                or retained["bytes"] != row["bytes"]
                or not row["native_identity"]
            ):
                raise ValueError("completed producer lost its exact retained output body")
            if name in witnessed:
                latest[name] = (key, row, witnessed[name])
            else:
                # A touch, unobserved rewrite or an unrelated process cannot
                # inherit the last registered output merely by retaining bytes.
                latest.pop(name, None)
        previous = outputs
    return latest, hydration


def _origin(
    body: dict[str, Any], project: PurePosixPath, latest: dict[str, Origin], reader: SnapshotReader
) -> dict[str, Any]:
    name = PurePosixPath(body["path"]).relative_to(project).as_posix()
    if name not in latest:
        raise ValueError("selected generated input has no successful same-run producer: " + name)
    stage, row, write = latest[name]
    actual = reader.read(body["path"], max_bytes=MAX_FILE_BYTES)
    held = reader.read(row["retained"]["path"], max_bytes=MAX_FILE_BYTES)
    if binding(actual) != body or binding(held) != row["retained"] or actual.content != held.content:
        raise ValueError("selected generated body differs from its original retained output: " + name)
    return {"producer_stage": stage, "body": body, "original_retained": row["retained"], "completed_write": write}


def require_completed_selection(
    analysis: dict[str, Any], execution: dict[str, Any], variables: dict[str, Any] | None
) -> None:
    """Rejoin every asserted witness to the independently replayed stage graph."""
    scope = analysis["scope"]
    latest, bridge = completed_origins(analysis["ordered_stages"], scope, transmission=execution["transmission"])
    project = PurePosixPath("projects") / scope

    def witnessed(body: dict[str, Any]) -> dict[str, Any]:
        name = PurePosixPath(body["path"]).relative_to(project).as_posix()
        if name not in latest:
            raise ValueError("selected input lacks its actual completed write: " + name)
        key, row, write = latest[name]
        if body["sha256"] != row["sha256"] or body["bytes"] != row["bytes"]:
            raise ValueError("selected input changed its actual completed body: " + name)
        return {"producer_stage": key, "body": body, "original_retained": row["retained"], "completed_write": write}

    expected = [
        witnessed(row["body"])
        for row in analysis["produced_current_bodies"]
        if PurePosixPath(row["body"]["path"]).is_relative_to(project / "output/figures")
        and PurePosixPath(row["body"]["path"]).relative_to(project).as_posix() in latest
    ]
    if (
        execution["hydration_bridge"] is not bridge
        or execution.get("variables") != (witnessed(variables) if variables is not None else None)
        or execution.get("observed_figures") != expected
    ):
        raise ValueError("selected inputs changed their registered write, read prefix or producer correspondence")


def _code_clock_prefix(
    reads: list[dict[str, Any]],
    write: dict[str, Any],
    observation: ArtifactSnapshot,
    origin: dict[str, Any],
) -> str:
    """Project one already authenticated metadata read, preserving the entire prefix."""
    read = origin["observation_returned_read"]
    observed = origin["observation_completed_write"]
    final = origin["variables_completed_write"]
    prefix = reads[: write["prior_read_count"]]
    index = read["ordinal"] - 1
    captured = observation.json_object()
    if (
        write["ordinal"] != final["ordinal"]
        or write["prior_read_count"] != final["prior_registered_read_count"]
        or not 0 <= index < len(prefix)
        or prefix[index] != read
        or read["origin"] != f"actual-completed-Source-write:{observed['ordinal']}"
        or canonical_digest(captured) != observation.sha256
        or (read["sha256"], read["bytes"]) != (observation.sha256, len(observation.content))
        or _read_semantics(prefix) != write["read_semantics"]
    ):
        raise ValueError("Code variable prefix differs from its authenticated metadata write and read")
    # The Source writer serializes compact sorted JSON. The clock brackets are
    # actual run observations. Retain epoch, returned timestamp, runtime and
    # every census member exactly. A fresh slice leaves the real read intact.
    captured["timestamp"].update(before_utc=None, after_utc=None)
    projected = json.dumps(captured, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    prefix[index] = {**read, "sha256": hashlib.sha256(projected).hexdigest(), "bytes": len(projected)}
    return _read_semantics(prefix)


def comparable_code_variable_write(
    source: NativeSourceContext,
    reader: SnapshotReader,
    analysis: dict[str, Any],
    hydration: dict[str, Any],
    execution: dict[str, Any],
    *,
    deadline: float,
) -> dict[str, Any]:
    """Recheck one real role before comparing its Code variable writer across runs."""
    from infrastructure.reporting.native_code_metadata_domains import (
        METADATA_KEYS,
        OBSERVATION,
        PROJECT,
        VARIABLES,
        selected_metadata_domains,
    )

    remaining(deadline)
    variables = reader.read(PROJECT + "/" + VARIABLES, max_bytes=4 * 1024 * 1024)
    if (
        source.bindings.current_root != reader.root
        or analysis["scope"] != "templates/template_code_project"
        or analysis["source_binding"] != [source.reference.commit, source.reference.source_identity]
        or hydration["variables"] != binding(variables)
        or not execution["variables"]
        or execution["variables"]["producer_stage"] != HYDRATION_STAGE
    ):
        raise ValueError("Code variable comparison requires its exact Source and supervised hydration")
    # Replay the unmodified registered reads, completed writes and their raw
    # digests before deriving any equality-only representation.
    require_completed_selection(analysis, execution, hydration["variables"])
    _, origin, missing = selected_metadata_domains(
        source, reader, analysis, variables, variables.json_object(), METADATA_KEYS, deadline=deadline
    )
    if missing or origin is None:
        raise ValueError("Code variable comparison lacks the actual completed metadata write/read chain")
    observation = reader.read(PROJECT + "/" + OBSERVATION, max_bytes=1024 * 1024)
    stage = next(row for row in analysis["ordered_stages"] if row["stage_key"] == HYDRATION_STAGE)
    write = execution["variables"]["completed_write"]
    prefix = _code_clock_prefix(stage["registered_returned_reads"]["records"], write, observation, origin)
    if not reader.unchanged():
        raise ValueError("Code variable comparison changed its held graph or source evidence")
    remaining(deadline)
    return {**write, "read_semantics": prefix}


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


def web_figure_origins(
    hydration: dict[str, Any],
    commands: list[dict[str, Any]],
    renderers: list[dict[str, Any]],
    reader: SnapshotReader,
) -> list[dict[str, Any]]:
    """Join the authenticated web writer's own lexical ordinals, never PDF positions."""
    from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, _normalise_mermaid_source, _source_hash
    from infrastructure.rendering._web_mermaid_source import WEB_MERMAID_RASTER_SUBDIR

    projected = [row for row in renderers if "web_projection" in row]
    web = [row for row in commands if row.get("consumer") == "web"]
    if not projected and not web:
        return []
    if len(projected) != 1 or projected[0]["writer"] != "html" or not projected[0]["stage_key"]:
        raise ValueError("Web Mermaid lacks its unique same-stage HTML writer")
    stage = projected[0]
    projection = stage["web_projection"]
    occurrences = projection["occurrences"]
    if len(occurrences) != len(web):
        raise ValueError("Web Mermaid lost its actual ordered writer command roster")
    content = _file(projection["canonical"], reader).content.decode()
    fences = list(_MERMAID_BLOCK_RE.finditer(content))
    previous = 0
    results = []
    for item, command in zip(occurrences, web, strict=True):
        ordinal = item["ordinal"]
        if type(ordinal) is not int or not previous < ordinal <= len(fences):
            raise ValueError("Web Mermaid changed its exact lexical writer ordinal")
        previous = ordinal
        fence = fences[ordinal - 1]
        raw = fence.group("source")
        literal = content[content.index("\n", fence.start()) + 1 : fence.end("source")].removesuffix("\n")
        normalized = _normalise_mermaid_source(raw.strip())
        name = f"inline_mermaid_{ordinal:04d}_{_source_hash(normalized)}.png"
        figure = f"figures/mermaid_inline/{WEB_MERMAID_RASTER_SUBDIR}/{name}"
        path = f"projects/{hydration['scope']}/output/{figure}"
        if (
            command["role"] != "inline"
            or command["scope"] != hydration["scope"]
            or command["source_binding"] != hydration["source_binding"]
            or command["output_before"] is not None
            or not command["output_label"].endswith("/" + path)
            or item["png"]["path"] != path
            or item["raster_uri"] != "../" + figure
            or item["range"] != list(fence.span())
            or item["source_sha256"] != hashlib.sha256(fence.group().encode()).hexdigest()
            or item["raw_dsl_sha256"] != hashlib.sha256(literal.encode()).hexdigest()
            or item["normalized_dsl_sha256"] != hashlib.sha256(normalized.encode()).hexdigest()
            or _file(command["raw_source"], reader).content != raw.encode()
            or _file(command["normalized_source"], reader).content != (normalized + "\n").encode()
            or len(command["tool_artifacts"]) != 1
        ):
            raise ValueError("Web Mermaid command differs from its exact DSL, path or ordinal")
        tool = _file(command["tool_artifacts"][0], reader).json_object()
        png = _file(item["png"], reader)
        if (
            tool["run_id"] != command["run_id"]
            or tool["command"] != command["command"]
            or tool["original_exit_code"] != 0
            or tool["exit_code"] != 0
            or tool["timed_out"] is not False
            or tool["custody_refused"] is not False
            or not png.content.startswith(b"\x89PNG\r\n\x1a\n")
            or _file(command["output"], reader).content != png.content
        ):
            raise ValueError("Web Mermaid raster lacks its own successful observed production")
        results.append({"body": binding(png), "producer_stage": stage["stage_key"], "web_occurrence": item})
    return results


def standalone_figure_origins(
    analysis: dict[str, Any], commands: list[dict[str, Any]], reader: SnapshotReader
) -> list[dict[str, Any]]:
    """Join already audited Node PNGs to the exact Pitch analysis leaf and DSL."""
    from infrastructure.reporting.native_mermaid_production_output import production_consumer
    from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams

    if analysis["scope"] != "templates/template_pitch_deck":
        return []
    key = "analysis:scripts/15_generate_diagrams.py"
    stages = [stage for stage in analysis["ordered_stages"] if stage["stage_key"] == key]
    selected = [item for item in commands if item.get("consumer") == "standalone"]
    if not stages and not selected:
        return []
    if len(stages) != 1:
        raise ValueError("Pitch standalone diagrams lack their unique original producer")
    stage = stages[0]
    project = "projects/" + analysis["scope"] + "/"
    script = reader.read(project + key.partition(":")[2])
    sources = _declared_diagrams(script.content)
    if not sources or stage["script"] != binding(script) or len(selected) != len(sources):
        raise ValueError("Pitch standalone diagram roster differs from its declared source table")
    result = []
    outputs = _index(stage["outgoing"])
    for ordinal, ((name, raw), command) in enumerate(zip(sources.items(), selected, strict=True), 1):
        path = "output/figures/" + name
        image = reader.read(project + path)
        native = command["native_output"]
        if (
            command["role"] != "standalone"
            or production_consumer(command) != "standalone"
            or command["source_binding"] != analysis["source_binding"]
            or command["scope"] != analysis["scope"]
            or command["owner_pid"] != stage["native_stage_original"]["worker_pid"]
            or not command["output_label"].endswith("/" + image.relative)
            or _file(command["raw_source"], reader).content != raw
            or _file(command["normalized_source"], reader).content != raw + b"\n"
            or _file(command["output"], reader).content != image.content
            or native["png_sha256"] != image.sha256
            or native["consumer"] != "standalone"
            or path not in outputs
            or outputs[path]["sha256"] != image.sha256
            or outputs[path]["bytes"] != len(image.content)
            or len(command["tool_artifacts"]) != 1
        ):
            raise ValueError("Pitch standalone diagram changed its source, stage or native output")
        tool = _file(command["tool_artifacts"][0], reader).json_object()
        if (
            tool["run_id"] != command["run_id"]
            or tool["owner_pid"] != command["owner_pid"]
            or tool["command"] != command["command"]
            or command["selected_command"][1:] != tool["command"][1:]
            or tool["original_exit_code"] != 0
            or tool["exit_code"] != 0
            or tool["timed_out"] is not False
            or tool["custody_refused"] is not False
            or tool.get("diagnostic")
        ):
            raise ValueError("Pitch standalone diagram lacks its authenticated completed command")
        result.append(
            {
                "body": binding(image),
                "producer_stage": key,
                "ordinal": ordinal,
                "source_sha256": hashlib.sha256(raw).hexdigest(),
                "script": stage["script"],
            }
        )
    return result


def _entropy_check(trace: dict[str, Any], stats: dict[str, Any], values: dict[str, Any]) -> None:
    """Derive the signed T-maze change independently of both published summaries."""
    import math

    steps = trace["steps"]
    if not isinstance(steps, list) or not steps:
        raise ValueError("selected Active entropy needs the original nonempty ordered trace")
    sequence = [step["belief_entropy"] for step in steps]
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in sequence):
        raise ValueError("selected Active trace has an invalid belief entropy")
    initial, terminal = float(sequence[0]), float(sequence[-1])
    drop = initial - terminal
    expected = {
        "entropy_initial": initial,
        "entropy_terminal": terminal,
        "entropy_drop": drop,
        "entropy_min": float(min(sequence)),
        "entropy_max": float(max(sequence)),
    }
    if (
        any(
            type(stats.get(key)) is not float
            or type(values.get("si_" + key)) is not float
            or stats[key].hex() != value.hex()
            or values["si_" + key].hex() != value.hex()
            for key, value in expected.items()
        )
        or values.get("si_entropy_drop_formatted") != f"{drop:.4f}"
    ):
        raise ValueError("selected Active entropy sign, units or formatting differ from the actual trace")


def _prose_check(report: dict[str, Any], title: str, values: dict[str, Any]) -> None:
    """Recompute the manuscript's counts and signed scores from the observed report."""
    counts = [file["metrics"]["word_count"] for file in report["files"]]
    if any(type(value) is not int or value < 0 for value in counts):
        raise ValueError("selected Prose report contains an invalid section count")
    expected = {
        "config_title": title,
        "total_words": report["total_words"],
        "total_sentences": report["total_sentences"],
        "total_paragraphs": report["total_paragraphs"],
        "avg_grade_level": float(report["avg_flesch_kincaid_grade"]),
        "avg_reading_ease": float(report["avg_flesch_reading_ease"]),
        "avg_gunning_fog": float(report["avg_gunning_fog"]),
        "citation_count": len(report["citation_keys"]),
        "files_analysed": len(counts),
        "longest_section_words": max(counts, default=0),
        "shortest_section_words": min(counts, default=0),
    }
    if canonical_digest(values) != canonical_digest(expected) or sum(counts) != values["total_words"]:
        raise ValueError("selected Prose metrics differ from the original analysis report")


def _prose_inputs(
    report: dict[str, Any],
    report_writer: dict[str, Any],
    variable_writer: dict[str, Any],
    stages: dict[str, dict[str, Any]],
    reader: SnapshotReader,
) -> str:
    """Recompute the exact ordered report from the chapters consumed before its write."""
    import yaml

    from infrastructure.prose.report import analyze_files

    project = "projects/templates/template_prose_project/"
    key = "analysis:scripts/run_prose_pipeline.py"
    if report_writer["producer_stage"] != key:
        raise ValueError("selected Prose measurement was not produced by its declared analysis stage")
    stage = stages[key]
    frame = report_writer["completed_write"]["producer"]
    if (
        frame["source"] != project + "src/template_prose_project/pipeline/__init__.py"
        or frame["function"] != "run_prose_pipeline"
    ):
        raise ValueError("selected Prose report lacks its genuine measurement writer")
    config = reader.read(project + "manuscript/config.yaml")
    settings = yaml.safe_load(config.content)
    if settings.get("manuscript_dir", "manuscript") != "manuscript":
        raise ValueError("selected Prose measurement changed its authored manuscript root")
    for writer in (report_writer, variable_writer):
        operation = stages[writer["producer_stage"]]
        inputs = _index(operation["incoming"])
        limit = writer["completed_write"]["prior_read_count"]
        prefix = operation["registered_returned_reads"]["records"][:limit]
        if not any(
            row["path"] == "manuscript/config.yaml"
            and row["origin"] == "original-incoming-body"
            and row["sha256"] == config.sha256
            and _same_body(row, inputs[row["path"]])
            and row["consumer"]["source"] == project + "src/template_prose_project/pipeline/config.py"
            and row["consumer"]["function"] == "load_project_config"
            for row in prefix
        ):
            raise ValueError("selected Prose report or variables lack an earlier actual configuration read")
    incoming = _index(stage["incoming"])
    excluded = {"preamble.md", "AGENTS.md", "README.md", "SYNTAX.md"}
    expected = sorted(
        name
        for name in incoming
        if PurePosixPath(name).parent == PurePosixPath("manuscript")
        and name.endswith(".md")
        and PurePosixPath(name).name not in excluded
    )
    before = report_writer["completed_write"]["prior_read_count"]
    chapters = [
        row
        for row in stage["registered_returned_reads"]["records"][:before]
        if row["path"].endswith(".md") and row["path"].startswith("manuscript/")
    ]
    if (
        not expected
        or [row["path"] for row in chapters] != expected
        or ["manuscript/" + entry["name"] for entry in report["files"]] != expected
    ):
        raise ValueError("selected Prose report lacks its exact ordered measured chapters")
    measured = {}
    for row in chapters:
        name = row["path"]
        consumer = row["consumer"]
        chapter = reader.read(project + name)
        if (
            row["origin"] != "original-incoming-body"
            or not _same_body(row, incoming[name])
            or chapter.sha256 != row["sha256"]
            or len(chapter.content) != row["bytes"]
            or consumer["source"] != stage["script"]["path"]
            or consumer["source_sha256"] != stage["script"]["sha256"]
            or consumer["function"] != "main"
        ):
            raise ValueError("selected Prose chapter differs from the actual measured source")
        measured[PurePosixPath(name).name] = chapter.content.decode("utf-8")
    threshold = settings.get("prose", {}).get("long_sentence_threshold", 35)
    rebuilt = analyze_files(measured, long_sentence_threshold=threshold).to_dict()
    if canonical_digest(rebuilt) != canonical_digest(report):
        raise ValueError("selected Prose report differs from recomputed chapter measurements")
    return str(settings["paper"]["title"])


def _template_check(values: dict[str, Any]) -> None:
    """Check count signs and arithmetic before comparing against the held inventory."""
    counts = {k: v for k, v in values.items() if k.endswith("_count")}
    if any(type(v) not in (int, str) or not str(v).isascii() or not str(v).isdecimal() for v in counts.values()):
        raise ValueError("selected Template count must be a nonnegative integer")
    projects = [int(v) for k, v in counts.items() if k.startswith("project_") and k.endswith("_test_count")]
    modules = [int(v) for k, v in counts.items() if k.startswith("module_") and k.endswith("_python_file_count")]
    if (
        len(projects) != values["project_count"]
        or len(modules) != values["module_count"]
        or sum(projects) != values["all_projects_test_count"]
        or sum(projects) + values["infra_test_count"] != values["total_test_count"]
        or f"{values['total_test_count']:,}" != values["total_test_count_approx"]
        or f"{values['infra_test_count']:,}" != values["infra_test_count_approx"]
    ):
        raise ValueError("selected Template counts differ from the complete project and module inventory")


# Mirror Template's core/introspection.py discovery policy independently. Only
# immediate module names skip leading dots and underscores. Nested paths apply
# the explicit exclusions, including infrastructure/validation/output.
_TEMPLATE_EXCLUDED = frozenset(
    {
        "__pycache__",
        ".venv",
        ".git",
        ".cursor",
        ".claude",
        ".codex",
        ".agents",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "node_modules",
        "htmlcov",
        "output",
        "dist",
        "build",
        "working",
        "ongoing",
        "active",
        "archive",
    }
)


def _require_template_inventory(values: dict[str, Any], records: SourceRecords) -> None:
    """Recount every published module from the admitted directory and file records."""
    _template_check(values)
    modules: set[str] = set()
    packages: set[str] = set()
    counts: dict[str, int] = {}
    for path, kind, _ in records:
        if not path.startswith("infrastructure/"):
            continue
        name, separator, nested = path.removeprefix("infrastructure/").partition("/")
        if name.startswith((".", "_")):
            continue
        if not separator and kind == "directory":
            modules.add(name)
        if kind != "file" or not nested.endswith(".py"):
            continue
        if nested == "__init__.py":
            packages.add(name)
        if name not in _TEMPLATE_EXCLUDED and _TEMPLATE_EXCLUDED.isdisjoint(nested.split("/")):
            counts[name] = counts.get(name, 0) + 1

    expected = {
        f"module_{name.replace('.', '_').replace('-', '_')}_python_file_count": counts.get(name, 0) for name in modules
    }
    actual = {key for key in values if key.startswith("module_") and key.endswith("_python_file_count")}
    if not modules or len(expected) != len(modules) or actual != expected.keys():
        raise ValueError("selected Template module keys differ from the held Source directories")
    expected.update(
        module_count=len(modules),
        importable_package_count=len(packages),
        total_infra_python_files=sum(counts.values()),
    )
    for key, count in expected.items():
        if type(values.get(key)) is not int or values[key] != count:
            raise ValueError(f"selected Template {key} differs from the held Source inventory")


def _check_variable_domain(
    scope: str,
    variable: dict[str, Any],
    stages: list[dict[str, Any]],
    latest: dict[str, Origin],
    reader: SnapshotReader,
    source: NativeSourceContext,
) -> None:
    """Require the appropriate selected producer/read role for independent signed checks."""
    project = PurePosixPath("projects") / scope
    selected = {stage["stage_key"]: stage for stage in stages}
    positions = {key: position for position, key in enumerate(selected)}
    values = reader.read(variable["body"]["path"]).json_object()

    def input_json(name: str, consumer: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        data = reader.read((project / name).as_posix(), max_bytes=MAX_FILE_BYTES)
        observed = _origin(binding(data), project, latest, reader)
        records = selected[consumer["producer_stage"]]["registered_returned_reads"]["records"]
        before = records[: consumer["completed_write"]["prior_read_count"]]
        writer = observed["producer_stage"]
        target = consumer["producer_stage"]
        if positions[writer] > positions[target]:
            raise ValueError("selected variable input was produced after its consumer: " + name)
        origin = (
            f"actual-completed-Source-write:{observed['completed_write']['ordinal']}"
            if writer == target
            else "original-incoming-body"
        )
        if not any(read["origin"] == origin and _same_body(read, latest[name][1]) for read in before):
            raise ValueError("selected variable input lacks a matching actual earlier read: " + name)
        return data.json_object(), observed

    if scope == "templates/template_active_inference":
        stats, writer = input_json("output/data/analysis_statistics.json", variable)
        trace, _ = input_json("output/data/si_tmaze_trace.json", writer)
        _entropy_check(trace, stats["si_tmaze"], values)
    elif scope == "templates/template_sia":
        summary, producer = input_json("output/runs/run_1/run_summary.json", variable)
        if producer["producer_stage"] != "analysis:scripts/run_sia_loop.py":
            raise ValueError("SIA metrics must originate in the supervised loop")
        require_sia_metrics(summary, values)
    elif scope == "templates/template_prose_project":
        report, writer = input_json("output/manuscript_report.json", variable)
        _prose_check(report, _prose_inputs(report, writer, variable, selected, reader), values)
    elif scope == "templates/template_template":
        _require_template_inventory(values, source.source_records)
    elif scope in LITERATURE_SCOPES:
        require_literature_variables(
            scope, stages, latest, values, records=source.reference.records, read=source.reference.read
        )


def executed_manuscript_inputs(
    source: NativeSourceContext,
    reader: SnapshotReader,
    analysis: dict[str, Any],
    hydration: dict[str, Any],
    *,
    deadline: float,
    mermaid_commands: list[dict[str, Any]] | None = None,
    renderers: list[dict[str, Any]] | None = None,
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
    if scope in LITERATURE_SCOPES:
        literature_corpus(scope, stages, source.reference.read)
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
    original = _origin(variable, project, latest, reader) if occurrences else None
    if original is not None and bridge and original["producer_stage"] != HYDRATION_STAGE:
        raise ValueError("selected variables were not produced by the supervised hydration stage")
    if original is not None:
        _check_variable_domain(scope, original, stages, latest, reader, source)
    observed_figures = []
    # The inventory includes metadata-only changes and auxiliary manuscript
    # files. Preserve the checked DATA roster separately from actual writes.
    for row in analysis["produced_current_bodies"]:
        remaining(deadline)
        name = PurePosixPath(row["body"]["path"]).relative_to(project).as_posix()
        if name.startswith("output/figures/") and name in latest:
            checked = _origin(row["body"], project, latest, reader)
            if {k: v for k, v in checked.items() if k != "completed_write"} != row:
                raise ValueError("selected figure differs from its latest actual completed producer")
            observed_figures.append(checked)
    inline = inline_figure_origins(hydration, mermaid_commands or [], reader)
    web = web_figure_origins(hydration, mermaid_commands or [], renderers or [], reader)
    standalone = standalone_figure_origins(analysis, mermaid_commands or [], reader)
    programs = figure_programs(
        scope,
        observed_figures,
        source_identity=source.reference.source_identity,
        records=source.reference.records,
        read=source.reference.read,
    )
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
        "generated": analysis["produced_current_bodies"],
        "observed_figures": observed_figures,
        "figure_programs": programs,
        "hydration_bridge": bridge,
        "transmission": transmission,
        "inline_figures": inline,
        "web_figures": web,
        "standalone_figures": standalone,
    }
    return {**body, "content_digest": canonical_digest(body)}
