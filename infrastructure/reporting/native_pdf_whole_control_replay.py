"""Independent whole-PDF control replay under genuine original Source custody.

Every child is authenticated before its observations are interpreted. Complete
current Source reconstruction and actual original native effects cannot replace
unresolved scientific, renderer, runtime or writer obligations.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_contracts import (
    NativeArtifact,
    create_private_native_directory,
    native_artifact_contract,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file, _raster, _tool
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
from infrastructure.reporting.native_format_joint_source import require_native_operation
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs, pdf_source_inputs
from infrastructure.reporting.native_hydration_reconstruction import replay_native_pdf_recomposition
from infrastructure.reporting.native_pdf_whole_cohort import WholePDFReference
from infrastructure.reporting.native_pdf_whole_control_effect import inspect_whole_pdf_native_effect
from infrastructure.reporting.native_pdf_whole_control_run import SCHEMA as OBSERVATION_SCHEMA
from infrastructure.reporting.native_pdf_whole_control_run import raster_bytes
from infrastructure.reporting.native_pdf_whole_batches import batch_members, batch_outcomes
from infrastructure.reporting.native_pdf_whole_control_supervisor import SUITE_SCHEMA
from infrastructure.reporting.native_pdf_whole_diagnostics import pdf_status, projection_digest, writer_controls
from infrastructure.reporting.native_pdf_whole_controls import mutate_whole_pdf_native
from infrastructure.reporting.native_pdf_whole_source_witness import observe_whole_pdf_source_predicates
from infrastructure.reporting.native_print_child_custody import WholePDFControlReaderOperation
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.native_tool_replay import authenticate_original_native_artifact
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

_SOURCE_FIELDS = {
    "schema_version",
    "source_inputs",
    "markdown",
    "ast",
    "parser_artifact",
    "citation_engine",
    "blockers",
    "contract",
}
_BASELINE_FIELDS = {
    "scope",
    "run_id",
    "artifact",
    "declared_formats",
    "pdf",
    "ordered_pdf_contract",
    "source",
    "hydration_reconstruction",
    "reference",
    "native_raster",
    "every_page_parity",
    "source_predicates",
}
_OBSERVATION_FIELDS = {
    "schema_version",
    "scope",
    "run_id",
    "name",
    "baseline_artifact",
    "outcomes",
    "selected_control",
    "mutant",
    "native_effect",
    "every_page_parity",
    "source_predicates",
    "intended_diagnostic",
    "oracle_exit_code",
    "remaining",
    "worker_pid",
    "worker_platform",
}


def _source_inputs(inputs: PDFSourceInputs) -> list[dict[str, str]]:
    return [
        {"role": role, "path": path, "sha256": hashlib.sha256(content).hexdigest()}
        for role, values in (
            ("manuscript", inputs.sources),
            ("config", (inputs.config,)),
            ("preamble", (inputs.preamble,) if inputs.preamble else ()),
            ("bibliography", inputs.bibliographies),
            ("auxiliary", inputs.auxiliary),
        )
        for path, content in values
    ]


def _replay_source(
    root: Path,
    scope: str,
    source: dict[str, Any],
    inputs: PDFSourceInputs,
    reader: SnapshotReader,
    authority: dict[str, Any],
    *,
    run_id: str,
    env: dict[str, str],
    deadline: float,
) -> bytes:
    """Authenticate the actual original parser and independently run current Source."""
    if (
        set(source) != _SOURCE_FIELDS
        or source["schema_version"] != "template-native-pdf-source-only-v1"
        or source["source_inputs"] != _source_inputs(inputs)
        or source["blockers"] != list(inputs.blockers)
        or source["citation_engine"] != "natbib/plainnat (original AST has no citeproc)"
        or _file(source["markdown"], reader).content != inputs.content
    ):
        raise ValueError("whole PDF control Source input census differs from genuine complete current Source")
    original_root = Path(authority["source"]["current_mirror"]["root"])
    original_parser = _tool(
        source["parser_artifact"],
        reader,
        run_id,
        "pandoc",
        "pdf-source-original-ast",
        [
            str(original_root / source["markdown"]["path"]),
            "--from=markdown+tex_math_dollars+raw_tex+header_attributes",
            "--to=json",
        ],
    )
    with current_pandoc_reader(root, reader, env=env, deadline=deadline, purpose="whole-pdf-control-ast") as current:
        frozen = current.runtime.freeze("source.md", inputs.content)
        parsed = current.tool(
            "pandoc",
            [str(frozen), "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
            "whole-control-current-source-ast",
        )
        stdout = parsed["stdout"]
        if not isinstance(stdout, str):
            raise ValueError("whole PDF current Source parser stdout is not text")
        ast = stdout.encode()
    if (
        original_parser["stdout"].encode() != ast
        or _file(source["ast"], reader).content != ast
        or any(original_parser[key] != parsed[key] for key in ("executable", "executable_sha256"))
        or source["contract"] != semantic_content_contract_from_ast("manuscript:pdf", inputs.sources, ast).to_dict()
    ):
        raise ValueError("whole PDF actual original parser differs from independently nominated current Source parse")
    return ast


def _predicates(
    root: Path,
    scope: str,
    inputs: PDFSourceInputs,
    ast: bytes,
    snapshot: ArtifactSnapshot,
    pixels: tuple[bytes, ...],
    reference: dict[str, Any],
    reader: SnapshotReader,
    *,
    deadline: float,
) -> dict[str, Any]:
    native = reference["references"]["uninstrumented"]
    return observe_whole_pdf_source_predicates(
        root,
        scope,
        "manuscript:pdf",
        inputs,
        ast,
        snapshot.content,
        pixels,
        reader,
        reference_pdf=_file(native["pdf"], reader).content,
        reference_rasters=tuple(_file(row, reader).content for row in native["rasters"]),
        whole_reference=reference,
        deadline=deadline,
    )


def _native_raster(
    raster: dict[str, Any],
    snapshot: ArtifactSnapshot,
    directory: Path,
    reference: dict[str, Any],
    reader: SnapshotReader,
    authority: dict[str, Any],
    *,
    run_id: str,
) -> tuple[bytes, ...]:
    versions = {
        name: _file(binding, reader).json_object()
        for name, binding in zip(("pdftoppm", "pdffonts"), reference["raster"]["tool_artifacts"], strict=True)
    }
    _raster(
        {"raster": raster},
        snapshot,
        0,
        directory,
        reader,
        run_id,
        versions,
        authority["source"]["current_mirror"],
    )
    return raster_bytes(raster, reader)


@dataclass(frozen=True)
class _Baseline:
    binding: dict[str, str]
    inputs: PDFSourceInputs
    ast: bytes
    original_pdf: ArtifactSnapshot
    pixels: tuple[bytes, ...]
    original_reference: dict[str, Any]
    current_reference: dict[str, Any]
    predicates: dict[str, Any]


def _baseline(
    root: Path,
    scope: str,
    formats: tuple[str, ...],
    artifact: NativeArtifact,
    binding: dict[str, str],
    original_directory: Path,
    reader: SnapshotReader,
    authority: dict[str, Any],
    current_directory: Path,
    contract: list[dict[str, str]],
    hydration: dict[str, Any],
    pdf_body: bytes,
    *,
    cohort: WholePDFReference,
    run_id: str,
    env: dict[str, str],
    deadline: float,
) -> _Baseline:
    frozen = _file(binding, reader)
    baseline = frozen.json_object()
    if (
        frozen.path != original_directory / "baseline.json"
        or set(baseline) != _BASELINE_FIELDS
        or baseline["scope"] != scope
        or baseline["run_id"] != run_id
        or baseline["artifact"] != {"id": artifact.id, "format": artifact.format, "path": artifact.path}
        or baseline["declared_formats"] != list(formats)
        or baseline["ordered_pdf_contract"] != contract
        or baseline["hydration_reconstruction"] != hydration
    ):
        raise ValueError("whole PDF original child baseline changed complete Source/artifact/hydration selection")
    original_pdf = reader.read(artifact.path)
    if baseline["pdf"] != {"path": original_pdf.relative, "sha256": original_pdf.sha256}:
        raise ValueError("whole PDF original child baseline consumed another pipeline PDF")
    if (
        _file(baseline["source"]["markdown"], reader).path != original_directory / "baseline/source/source-only.md"
        or _file(baseline["source"]["ast"], reader).path != original_directory / "baseline/source/source-only.ast.json"
    ):
        raise ValueError("whole PDF original child baseline grafted another child's Source/reference graph")
    inputs = pdf_source_inputs(root, current_directory / "source", scope, artifact, reader, deadline=deadline)
    if inputs.content != pdf_body:
        raise ValueError("whole PDF controls lack independent complete current PDF recomposition")
    ast = _replay_source(
        root, scope, baseline["source"], inputs, reader, authority, run_id=run_id, env=env, deadline=deadline
    )
    expected_reference, original_reference, current_reference = cohort.consume(
        original_directory / "baseline",
        scope,
        formats,
        artifact,
        inputs,
        ast,
        hydration,
        reader,
        run_id=run_id,
        env=env,
        deadline=deadline,
    )
    if baseline["reference"] != expected_reference or current_reference is None:
        raise ValueError("whole PDF controls require the exact independently reproduced cohort reference")
    old = original_reference["references"]["uninstrumented"]
    pixels = _native_raster(
        baseline["native_raster"],
        original_pdf,
        original_directory / "baseline/native",
        old,
        reader,
        authority,
        run_id=run_id,
    )
    predicates = _predicates(
        root, scope, inputs, ast, original_pdf, pixels, original_reference, reader, deadline=deadline
    )
    current_predicates = _predicates(
        root, scope, inputs, ast, original_pdf, pixels, current_reference, reader, deadline=deadline
    )
    parity = predicates["witness"]["whole_page_parity"]
    if (
        baseline["every_page_parity"] != parity
        or canonical_digest(baseline["source_predicates"]) != canonical_digest(predicates)
        or projection_digest(predicates, original_reference) != projection_digest(current_predicates, current_reference)
        or parity["status"] != "pass"
        or parity["findings"]
        or predicates["findings"]
    ):
        raise ValueError("whole PDF actual positive baseline lacks exact independent full Source/page reproduction")
    return _Baseline(binding, inputs, ast, original_pdf, pixels, original_reference, current_reference, predicates)


def _child(
    root: Path,
    scope: str,
    formats: tuple[str, ...],
    artifact: NativeArtifact,
    item: dict[str, Any],
    reader: SnapshotReader,
    context: WholePDFControlReaderOperation,
    baseline: _Baseline,
    batch: dict[str, Any],
    suite: dict[str, Any],
    suite_authority: dict[str, Any],
    *,
    deadline: float,
) -> dict[str, Any]:
    authority = context.child(item, reader)
    spec = authority["specification"]
    raw = authority["event"].json_object()
    run_id = context.run_id
    name = item["name"]
    expected_exit = 0 if name == "baseline" else 1
    expected_platform = suite_authority["process"]["host_before"]["system"]
    if (
        set(raw) != _OBSERVATION_FIELDS
        or raw["schema_version"] != OBSERVATION_SCHEMA
        or raw["scope"] != scope
        or raw["run_id"] != run_id
        or raw["name"] != name
        or type(raw["oracle_exit_code"]) is not int
        or raw["oracle_exit_code"] != expected_exit
        or type(raw["worker_pid"]) is not int
        or raw["worker_pid"] != authority["process"]["pid"]
        or raw["worker_platform"] != expected_platform
        or spec["parent_platform"] != expected_platform
        or authority["source"] != suite_authority["source"]
        or spec["artifact_id"] != artifact.id
        or spec["declared_formats"] != list(formats)
        or spec["pipeline_run_id"] != suite["pipeline_run_id"]
        or spec["plan_digest"] != suite["plan_digest"]
        or spec["expected_exit"] != expected_exit
        or spec["baseline_artifact"] != baseline.binding
        or raw["baseline_artifact"] != baseline.binding
    ):
        raise ValueError("whole PDF original child changed its exact Source/role/OS outcome")
    requirements = baseline.predicates["control_requirements"]
    members = batch_members(requirements, batch)
    if (
        batch["identity"] != name
        or raw["selected_control"] != batch
        or spec["requirements_digest"] != requirements["content_digest"]
    ):
        raise ValueError("whole PDF original child is not the complete Source-selected batch")
    original_pdf = baseline.original_pdf
    old_reference = baseline.original_reference["references"]["uninstrumented"]
    changed = mutate_whole_pdf_native(original_pdf.content, requirements, name, deadline=deadline)
    mutant = raw["mutant"]
    if set(mutant) != {"pdf", "native_raster"}:
        raise ValueError("whole PDF original native mutant omitted complete input/raster custody")
    snapshot = _file(mutant["pdf"], reader)
    original_directory = reader.root / spec["directory"]
    if snapshot.path != original_directory / "mutant/control.pdf" or snapshot.content != changed:
        raise ValueError("whole PDF original bytes differ from independent current Source-defined mutation")
    pixels = _native_raster(
        mutant["native_raster"],
        snapshot,
        original_directory / "mutant/native",
        old_reference,
        reader,
        authority,
        run_id=run_id,
    )
    effect = inspect_whole_pdf_native_effect(
        original_pdf.content, snapshot.content, baseline.pixels, pixels, batch, members=members, deadline=deadline
    )
    predicates = _predicates(
        root,
        scope,
        baseline.inputs,
        baseline.ast,
        snapshot,
        pixels,
        baseline.original_reference,
        reader,
        deadline=deadline,
    )
    current_predicates = _predicates(
        root,
        scope,
        baseline.inputs,
        baseline.ast,
        snapshot,
        pixels,
        baseline.current_reference,
        reader,
        deadline=deadline,
    )
    parity = predicates["witness"]["whole_page_parity"]
    current_parity = current_predicates["witness"]["whole_page_parity"]
    intended = batch["intended_diagnostic"]
    outcomes = batch_outcomes(members, effect, parity)
    codes = {row["code"] for row in [*parity["findings"], *predicates["findings"]]}
    expected_remaining = [*baseline.predicates["blockers"], *predicates["blockers"]]
    if (
        raw["native_effect"] != effect
        or raw["every_page_parity"] != parity
        or raw["outcomes"] != outcomes
        or canonical_digest(raw["source_predicates"]) != canonical_digest(predicates)
        or projection_digest(predicates, baseline.original_reference)
        != projection_digest(current_predicates, baseline.current_reference)
        or raw["intended_diagnostic"] != intended
        or raw["remaining"] != expected_remaining
        or (intended is None and (codes or expected_exit != 0))
        or (intended is not None and (intended not in codes or expected_exit != 1))
    ):
        raise ValueError(
            "whole PDF original control did not reach its independently current intended native diagnostic"
        )
    context.verify(reader)
    return {
        "name": name,
        "original_exit_code": expected_exit,
        "selected_control": batch,
        "outcomes": outcomes,
        "native_effect": effect,
        "every_page_parity": parity,
        "current_every_page_parity": current_parity,
        "source_predicates": predicates,
        "current_source_predicates": current_predicates,
        "remaining": expected_remaining,
    }


def replay_whole_pdf_source_controls(
    root: Path,
    scope: str,
    formats: tuple[str, ...],
    binding: dict[str, str],
    reader: SnapshotReader,
    *,
    cohort: WholePDFReference,
    env: dict[str, str],
    deadline: float,
) -> dict[str, Any]:
    """Reproduce every actual supported original child; preserve all unresolved rows."""
    if type(cohort) is not WholePDFReference:
        raise ValueError("whole PDF control replay requires a live cohort")
    operation = require_native_operation(reader)
    original = operation.originals.get(scope)
    owner = current_native_producer_operation()
    if (
        original is None
        or owner is None
        or reader.native_control_operation is not None
        or reader.native_producer_operation is not None
        or owner.source is not operation.source
        or owner.run_id != operation.source.bindings.run_id
        or owner.run_id == original.run_id
        or owner.deadline != deadline
        or operation.deadline != deadline
        or reader.root != root.resolve()
    ):
        raise ValueError(
            "whole PDF control replay needs actual external original and distinct fresh current Source owner"
        )
    owner.verify(reader, run_id=owner.run_id, deadline=deadline)
    authority = authenticate_original_native_artifact(
        binding,
        reader,
        run_id=original.run_id,
        required_sdk_modules=("reporting/native_pdf_whole_control_supervisor.py",),
    )
    raw = authority["event"].json_object()
    artifacts = tuple(row for row in native_artifact_contract(root, scope, formats, reader) if row.format == "pdf")
    if not artifacts:
        raise ValueError("whole PDF control replay requires the complete nonempty Source PDF contract")
    contract = [{"id": row.id, "format": row.format, "path": row.path} for row in artifacts]
    native_execution = reader.read(original.native_execution_relative)
    if (
        native_execution.sha256 != original.native_execution_sha256
        or native_execution.json_object()["whole_pdf_source_controls"] != binding
        or authority["event"].path != native_execution.path.parent / "whole-pdf-source-controls/control-suite.json"
    ):
        raise ValueError("whole PDF control suite enclosing execution changed from externally held original")
    hydration, pdf_body = replay_native_pdf_recomposition(scope, native_execution, reader)
    if (
        set(raw)
        != {
            "schema_version",
            "scope",
            "run_id",
            "declared_formats",
            "pipeline_run_id",
            "plan_digest",
            "ordered_pdf_contract",
            "artifacts",
            "remaining",
            "status",
        }
        or raw["schema_version"] != SUITE_SCHEMA
        or raw["scope"] != scope
        or raw["run_id"] != original.run_id
        or raw["declared_formats"] != list(formats)
        or raw["pipeline_run_id"] != hydration["pipeline_run_id"]
        or raw["plan_digest"] != hydration["plan_digest"]
        or raw["ordered_pdf_contract"] != contract
        or raw["remaining"] != []
        or not isinstance(raw["artifacts"], list)
        or len(raw["artifacts"]) != len(artifacts)
        or raw["status"] != pdf_status(raw["artifacts"], [])
    ):
        raise ValueError("whole PDF control suite omitted or reordered complete Source/artifact/hydration obligations")
    current_directory = (
        root / "output/readiness/current-native-readers" / owner.run_id / ("whole-pdf-controls-" + uuid4().hex)
    )
    create_private_native_directory(root, current_directory)
    results = []
    seen_children: set[str] = set()
    for ordinal, (artifact, row) in enumerate(zip(artifacts, raw["artifacts"], strict=True)):
        remaining(deadline)
        if (
            not isinstance(row, dict)
            or set(row)
            != {"id", "format", "path", "role", "requirements", "children", "unsupported", "baseline_artifact"}
            or {key: row[key] for key in ("id", "format", "path")} != contract[ordinal]
        ):
            raise ValueError("whole PDF control artifact differs from complete current Source contract")
        if artifact.id != "manuscript:pdf":
            expected_row = writer_controls(scope, contract[ordinal])
            if row != expected_row:
                raise ValueError("whole PDF suite changed a Source writer obligation")
            results.append(expected_row)
            continue
        if (
            row["role"] != "whole-manuscript-source-controls"
            or pdf_body is None
            or not isinstance(row["children"], list)
            or not 1 <= len(row["children"]) <= 100_501
        ):
            raise ValueError("whole PDF supported Source writer lacks complete genuine original controls")
        context = WholePDFControlReaderOperation(
            operation.source,
            reader,
            row["children"],
            scope=scope,
            run_id=original.run_id,
            deadline=deadline,
        )
        control_reader = SnapshotReader(
            root, hosted_origin=reader.hosted_origin, native_operation=operation, native_control_operation=context
        )
        leaf = current_directory / f"artifact-{ordinal:04d}"
        create_private_native_directory(root, leaf)
        baseline = _baseline(
            root,
            scope,
            formats,
            artifact,
            row["baseline_artifact"],
            authority["event"].path.parent / leaf.name,
            reader,
            authority,
            leaf,
            contract,
            hydration,
            pdf_body,
            cohort=cohort,
            run_id=original.run_id,
            env=env,
            deadline=deadline,
        )
        requirements = baseline.predicates["control_requirements"]
        unsupported = [control for control in requirements["controls"] if control["unsupported"] is not None]
        if (
            row["requirements"] != requirements
            or row["unsupported"] != unsupported
            or len(row["children"]) != len(requirements["batches"])
        ):
            raise ValueError("whole PDF suite omitted, added, reordered or changed Source/page controls")
        reproduced = []
        for batch, item in zip(requirements["batches"], row["children"], strict=True):
            child_path = _file(item["specification_artifact"], control_reader).relative
            if child_path in seen_children:
                raise ValueError("whole PDF control child was duplicated")
            seen_children.add(child_path)
            reproduced.append(
                _child(
                    root,
                    scope,
                    formats,
                    artifact,
                    item,
                    control_reader,
                    context,
                    baseline,
                    batch,
                    raw,
                    authority,
                    deadline=deadline,
                )
            )
        if not control_reader.unchanged():
            raise ValueError("whole PDF original control changed during current replay")
        context.verify(control_reader)
        results.append({**row, "children": reproduced})
    owner.verify(reader, run_id=owner.run_id, deadline=deadline)
    operation.verify(reader)
    cohort.close(reader, deadline=deadline)
    remaining(deadline)
    return {
        "schema_version": "template-source-owned-whole-pdf-control-suite-current-v2",
        "scope": scope,
        "original_run_id": original.run_id,
        "current_run_id": owner.run_id,
        "ordered_pdf_contract": contract,
        "artifacts": results,
        "remaining": [],
        "status": pdf_status(results, []),
    }
