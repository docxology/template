"""Complete native PDF cohort observation and genuine current reproduction.

The cohort preserves every compiled artifact, delegated role and unsupported
scientific occurrence. It does not grant publication or resolve control gaps.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_contracts import (
    NativeArtifact,
    create_private_native_directory,
    native_artifact_contract,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_pdf_candidate_raster import candidate_pdf_raster
from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
from infrastructure.reporting.native_format_joint_source import require_native_operation
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs, observe_pdf_source, pdf_source_inputs
from infrastructure.reporting.native_format_pdf_whole_reference import observe_pdf_whole_reference
from infrastructure.reporting.native_hydration_reconstruction import (
    observe_native_pdf_recomposition,
    replay_native_pdf_recomposition,
)
from infrastructure.reporting.native_pdf_whole_diagnostics import (
    hydration_residuals,
    pdf_status,
    pdf_writer_suite,
    projection_digest,
)
from infrastructure.reporting.native_pdf_whole_reference_replay import replay_whole_pdf_reference
from infrastructure.reporting.native_pdf_whole_source_witness import observe_whole_pdf_source_predicates
from infrastructure.reporting.native_tool_producer import NativeProducerOperation, current_native_producer_operation
from infrastructure.reporting.native_tool_replay import authenticate_original_native_artifact
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

SCHEMA = "template-native-whole-pdf-cohort-v3"
_ISSUER = object()


@dataclass(frozen=True, slots=True)
class _Manuscript:
    ordinal: int
    inputs: PDFSourceInputs
    ast: bytes
    reference: ArtifactSnapshot
    current_reader: SnapshotReader | None = None
    current_directory: Path | None = None
    current_body: bytes | None = None


def _control_reference(
    directory: Path,
    ordinal: int,
    cohort: ArtifactSnapshot,
    reference: ArtifactSnapshot,
    reader: SnapshotReader,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Check the exact sibling paths and bytes before reading any baseline DATA."""
    attempt = cohort.path.parent.parent
    leaf = f"artifact-{ordinal:04d}"
    if (
        cohort.path != attempt / "whole-pdf-cohort/cohort.json"
        or directory != attempt / "whole-pdf-source-controls" / leaf / "baseline"
        or reference.path != cohort.path.parent / leaf / "whole-reference/reference.json"
        or reader.read(cohort.relative) != cohort
        or reader.read(reference.relative) != reference
    ):
        raise ValueError("whole PDF control reference belongs to another attempt or artifact")
    body = cohort.json_object()
    row = body["artifacts"][ordinal]
    if (
        row["id"] != "manuscript:pdf"
        or row["role"] != "complete-manuscript-source-reference"
        or _file(row["whole_reference"], reader) != reference
        or not reader.unchanged()
    ):
        raise ValueError("whole PDF control reference differs from the held cohort")
    return body, row


def _check_reference_inputs(
    reference: dict[str, Any],
    directory: Path,
    reader: SnapshotReader,
    manuscript: _Manuscript,
    *,
    scope: str,
    run_id: str,
) -> None:
    ast = _file(reference["source_ast"], reader)
    markdown = _file(reference["projection"]["markdown"], reader)
    if (
        reference["schema_version"] != "template-native-whole-source-pdf-reference-v3"
        or reference["run_id"] != run_id
        or reference["source_scope"] != scope
        or reference["projection"]["source_scope"] != scope
        or reference["sdk_context"]["scope"] != scope
        or reference["sdk_context"]["run_id"] != run_id
        or reference.get("component_status") != "pass"
        or ast.path != directory / "admitted-original.ast.json"
        or ast.content != manuscript.ast
        or markdown.path != directory / "projection/source/source-only.md"
        or markdown.content != manuscript.inputs.content
        or set(reference["references"]) != {"uninstrumented", "instrumented"}
    ):
        raise ValueError("whole PDF control baseline lost its exact complete Source reference")
    for label, record in reference["references"].items():
        if _file(record["pdf"], reader).path != directory / label / "oracle.pdf":
            raise ValueError("whole PDF control baseline substituted a compiled reference")


class WholePDFReference:
    """One live handoff from a completed cohort to its own control suite.

    The producer and independent replay own different instances. Only replay
    carries a second reference, frozen from that reader's fresh execution.
    """

    def __init__(
        self,
        issuer: object,
        owner: NativeProducerOperation,
        reader: SnapshotReader,
        cohort: ArtifactSnapshot,
        manuscript: _Manuscript | None,
        env: dict[str, str],
    ) -> None:
        if issuer is not _ISSUER:
            raise ValueError("whole PDF controls require the live cohort")
        self._owner = owner
        self._source = owner.source
        self._reader = reader
        self._operation = reader.native_operation
        self._clock = owner.deadline
        self._run_id = owner.run_id
        self._environment = canonical_digest(env)
        self._cohort = cohort
        self._manuscript = manuscript
        self._next: str | None = "consume" if manuscript is not None else "close"

    def _check(self, step: str, reader: SnapshotReader, deadline: float) -> None:
        if self._next != step:
            raise ValueError("whole PDF control handoff was repeated or incomplete")
        self._next = None
        remaining(deadline)
        owner = self._owner
        current = self._manuscript.current_reader if self._manuscript is not None else None
        if (
            reader is not self._reader
            or reader.native_operation is not self._operation
            or reader.native_control_operation is not None
            or reader.native_producer_operation is not (owner if self._operation is None else None)
            or current_native_producer_operation() is not owner
            or owner.owner_pid != os.getpid()
            or owner.source is not self._source
            or reader.root != self._source.bindings.current_root
            or owner.run_id != self._run_id
            or owner.deadline != self._clock
            or deadline != self._clock
            or (
                self._operation is not None
                and (self._operation.deadline != deadline or self._operation.source is not self._source)
            )
            or (self._manuscript is not None and (current is None) != (self._operation is None))
            or (
                current is not None
                and (
                    current.native_producer_operation is not owner
                    or current.native_operation is not self._operation
                    or current.root != reader.root
                    or not current.unchanged()
                )
            )
            or (step == "close" and not reader.unchanged())
        ):
            raise ValueError("whole PDF control reference lost its live reader, Source owner, inputs or clock")

    def consume(
        self,
        directory: Path,
        scope: str,
        formats: tuple[str, ...],
        artifact: NativeArtifact,
        inputs: PDFSourceInputs,
        ast: bytes,
        hydration: dict[str, Any],
        reader: SnapshotReader,
        *,
        run_id: str,
        env: dict[str, str],
        deadline: float,
    ) -> tuple[dict[str, str], dict[str, Any], dict[str, Any] | None]:
        self._check("consume", reader, deadline)
        manuscript = self._manuscript
        if manuscript is None:
            raise ValueError("whole PDF controls require a supported manuscript")
        cohort, row = _control_reference(directory, manuscript.ordinal, self._cohort, manuscript.reference, reader)
        if (
            cohort["scope"] != scope
            or cohort["run_id"] != run_id
            or cohort["declared_formats"] != list(formats)
            or cohort["source_binding"] != [self._source.reference.commit, self._source.reference.source_identity]
            or canonical_digest(cohort["hydration_reconstruction"]) != canonical_digest(hydration)
            or self._environment != canonical_digest(env)
            or manuscript.inputs != inputs
            or manuscript.ast != ast
        ):
            raise ValueError("whole PDF controls changed complete cohort inputs, hydration or parser output")
        if (
            (row["id"], row["format"], row["path"]) != (artifact.id, artifact.format, artifact.path)
            or _file(row["input"], reader) != reader.read(artifact.path)
            or _file(row["source"]["ast"], reader).content != ast
            or _file(row["source"]["markdown"], reader).content != inputs.content
        ):
            raise ValueError("whole PDF control baseline changed cohort manuscript or Source")
        original = manuscript.reference.json_object()
        _check_reference_inputs(
            original, manuscript.reference.path.parent, reader, manuscript, scope=scope, run_id=run_id
        )
        current = None
        if manuscript.current_reader is not None:
            if manuscript.current_directory is None or manuscript.current_body is None:
                raise ValueError("whole PDF control replay lost its independently compiled reference")
            current = json.loads(manuscript.current_body)
            _check_reference_inputs(
                current,
                manuscript.current_directory,
                manuscript.current_reader,
                manuscript,
                scope=scope,
                run_id=self._run_id,
            )
        remaining(deadline)
        self._next = "close"
        return row["whole_reference"], original, current

    def close(self, reader: SnapshotReader, *, deadline: float) -> None:
        """Require exactly one consumption for the manuscript and stable evidence through all controls."""
        self._check("close", reader, deadline)
        remaining(deadline)


def _role(scope: str, artifact_id: str) -> str:
    dedicated = pdf_writer_suite(scope, artifact_id)
    if dedicated is not None:
        return dedicated
    if artifact_id == "manuscript:pdf":
        return "complete-manuscript-source-reference"
    if artifact_id.startswith("section:") and artifact_id.endswith(":pdf"):
        return "required-independent-TeX-section-reference"
    return "required-independent-source-writer-reference"


def observe_whole_pdf_cohort(
    root: Path,
    directory: Path,
    scope: str,
    formats: tuple[str, ...],
    reader: SnapshotReader,
    *,
    pipeline_run_id: str,
    plan_digest: str,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    candidate_rows: list[dict[str, Any]],
    candidate_tools: list[dict[str, str]],
    candidate_directory: Path,
) -> tuple[dict[str, str], WholePDFReference]:
    """Execute actual whole-reference pieces under the genuine original owner.

    TeX sections and other writers remain explicit records. Delegation records
    do not prove those roles; the whole native gate still replays their existing
    complete adapters and Source-owned original controls separately.
    """
    owner = current_native_producer_operation()
    if owner is None or owner.run_id != run_id or owner.deadline != deadline or reader.root != root.resolve():
        raise ValueError("whole PDF cohort requires its actual current Source producer/run/original clock")
    owner.verify(reader, run_id=run_id, deadline=deadline)
    if (
        candidate_directory != owner.stage_scope_directory(scope)
        or directory != candidate_directory / "whole-pdf-cohort"
    ):
        raise ValueError("whole PDF candidate rasters differ from the enclosing actual Source attempt")
    create_private_native_directory(root, directory)
    artifacts = tuple(row for row in native_artifact_contract(root, scope, formats, reader) if row.format == "pdf")
    if not artifacts:
        raise ValueError("whole PDF cohort requires the complete nonempty current declared PDF contract")
    hydration, combined = observe_native_pdf_recomposition(
        owner.source, scope, pipeline_run_id, plan_digest, reader, deadline=deadline
    )
    manuscript = None
    rows = []
    for ordinal, artifact in enumerate(artifacts):
        remaining(deadline)
        snapshot = reader.read(artifact.path)
        role = _role(scope, artifact.id)
        row: dict[str, Any] = {
            "id": artifact.id,
            "format": artifact.format,
            "path": artifact.path,
            "role": role,
            "input": {"path": snapshot.relative, "sha256": snapshot.sha256},
            "source": None,
            "whole_reference": None,
            "native_raster": None,
            "every_page_parity": None,
            "source_predicates": None,
            "blockers": [],
            "findings": [],
        }
        if role == "complete-manuscript-source-reference":
            leaf = directory / f"artifact-{ordinal:04d}"
            create_private_native_directory(root, leaf)
            _, source = observe_pdf_source(
                root, leaf / "source", scope, artifact, reader, env=env, deadline=deadline, run_id=run_id
            )
            inputs = pdf_source_inputs(root, leaf / "whole-source", scope, artifact, reader, deadline=deadline)
            row["source"] = source
            if combined is None:
                row["blockers"].append("complete Source PDF hydration/composition body remains unresolved")
            elif inputs.content != combined:
                row["blockers"].append(
                    "whole PDF writer reconstruction differs from the independent PDF composition algorithm"
                )
            else:
                ast = _file(source["ast"], reader).content
                reference_directory = leaf / "whole-reference"
                reference = observe_pdf_whole_reference(
                    root,
                    reference_directory,
                    inputs,
                    ast,
                    env=env,
                    deadline=deadline,
                    run_id=run_id,
                    sdk_context=json.loads(owner.source.descriptor(scope, deadline=deadline)),
                    source_scope=scope,
                )
                row["whole_reference"] = write_json(root, reference_directory / "reference.json", reference)
                manuscript = _Manuscript(ordinal, inputs, ast, _file(row["whole_reference"], reader))
                row["blockers"].extend(reference["blockers"])
                if (
                    "uninstrumented" in reference.get("references", {})
                    and "rasters" in reference["references"]["uninstrumented"]
                ):
                    raster = candidate_pdf_raster(
                        scope,
                        formats,
                        artifact,
                        candidate_rows,
                        candidate_tools,
                        reader,
                        directory=candidate_directory,
                        run_id=run_id,
                        custody=json.loads(owner.source.descriptor(scope, deadline=deadline))["current_mirror"],
                    )
                    uninstrumented = reference["references"]["uninstrumented"]
                    predicates = observe_whole_pdf_source_predicates(
                        root,
                        scope,
                        artifact.id,
                        inputs,
                        ast,
                        snapshot.content,
                        tuple(
                            _file({"path": item["path"], "sha256": item["sha256"]}, reader).content
                            for item in raster["rasters"]
                        ),
                        reader,
                        reference_pdf=_file(uninstrumented["pdf"], reader).content,
                        reference_rasters=tuple(
                            _file(binding, reader).content for binding in uninstrumented["rasters"]
                        ),
                        whole_reference=reference,
                        deadline=deadline,
                    )
                    parity = predicates["witness"]["whole_page_parity"]
                    row["native_raster"], row["every_page_parity"] = raster, parity
                    row["findings"].extend(reference.get("instrumentation_noninterference", {}).get("findings", []))
                    row["source_predicates"] = predicates
                    row["blockers"].extend(predicates["blockers"])
                    row["findings"].extend(predicates["findings"])
                else:
                    row["blockers"].append("complete Source reference/native every-page comparison remains unavailable")
        elif role.startswith("required-independent"):
            row["blockers"].append(artifact.id + ": complete original/current Source-writer reference is unimplemented")
        rows.append(row)
    body = {
        "schema_version": SCHEMA,
        "scope": scope,
        "run_id": run_id,
        "declared_formats": list(formats),
        "source_binding": [owner.source.reference.commit, owner.source.reference.source_identity],
        "hydration_reconstruction": hydration,
        "artifacts": rows,
        "remaining": hydration_residuals(hydration),
        "status": pdf_status(rows, hydration_residuals(hydration)),
    }
    binding = write_json(root, directory / "cohort.json", body)
    owner.verify(reader, run_id=run_id, deadline=deadline)
    remaining(deadline)
    return binding, WholePDFReference(_ISSUER, owner, reader, _file(binding, reader), manuscript, env)


def replay_whole_pdf_cohort(
    root: Path,
    scope: str,
    formats: tuple[str, ...],
    binding: dict[str, str],
    reader: SnapshotReader,
    *,
    env: dict[str, str],
    deadline: float,
) -> tuple[dict[str, Any], WholePDFReference]:
    """Authenticate the original and recompile each supported full reference.

    The external original operation and separately held current Source owner
    must exist before this call. The retained cohort cannot create either one.
    """
    operation = require_native_operation(reader)
    original = operation.originals.get(scope)
    owner = current_native_producer_operation()
    if (
        original is None
        or deadline != operation.deadline
        or owner is None
        or owner.source is not operation.source
        or owner.run_id != operation.source.bindings.run_id
        or owner.deadline != deadline
        or reader.native_producer_operation is not None
    ):
        raise ValueError("whole PDF current cohort needs actual externally held original and independent Source owner")
    authority = authenticate_original_native_artifact(
        binding, reader, run_id=original.run_id, required_sdk_modules=("reporting/native_pdf_whole_cohort.py",)
    )
    raw = authority["event"].json_object()
    artifacts = tuple(row for row in native_artifact_contract(root, scope, formats, reader) if row.format == "pdf")
    if (
        set(raw)
        != {
            "schema_version",
            "scope",
            "run_id",
            "declared_formats",
            "source_binding",
            "hydration_reconstruction",
            "artifacts",
            "remaining",
            "status",
        }
        or raw["schema_version"] != SCHEMA
        or raw["scope"] != scope
        or raw["run_id"] != original.run_id
        or raw["declared_formats"] != list(formats)
        or raw["status"] != pdf_status(raw["artifacts"], raw["remaining"])
        or raw["source_binding"] != [operation.source.reference.commit, operation.source.reference.source_identity]
        or [row["id"] for row in raw["artifacts"]] != [row.id for row in artifacts]
    ):
        raise ValueError("whole PDF cohort omits/reorders Source artifacts or changes its genuine run/source")
    native = reader.read(original.native_execution_relative)
    if (
        native.sha256 != original.native_execution_sha256
        or native.json_object()["whole_pdf_cohort"] != binding
        or authority["event"].path != native.path.parent / "whole-pdf-cohort/cohort.json"
    ):
        raise ValueError("whole PDF hydration differs from its externally held original execution")
    hydration, combined = replay_native_pdf_recomposition(scope, native, reader)
    if raw["hydration_reconstruction"] != hydration or raw["remaining"] != hydration_residuals(hydration):
        raise ValueError("whole PDF cohort changes the exact independently reconstructed Source/data gaps")
    current_directory = root / "output/readiness/current-native-readers" / owner.run_id / ("whole-pdf-" + uuid4().hex)
    create_private_native_directory(root, current_directory)
    manuscript = None
    results = []
    for ordinal, (artifact, row) in enumerate(zip(artifacts, raw["artifacts"], strict=True)):
        remaining(deadline)
        snapshot = _file(row["input"], reader)
        role = _role(scope, artifact.id)
        if set(row) != {
            "id",
            "format",
            "path",
            "role",
            "input",
            "source",
            "whole_reference",
            "native_raster",
            "every_page_parity",
            "source_predicates",
            "blockers",
            "findings",
        } or (
            row["format"] != artifact.format
            or row["path"] != artifact.path
            or row["role"] != role
            or snapshot.relative != artifact.path
        ):
            raise ValueError("whole PDF current artifact/role/input selection differs")
        reproduced = None
        expected_blockers = []
        findings = []
        if role == "complete-manuscript-source-reference":
            leaf = current_directory / f"artifact-{ordinal:04d}"
            inputs = pdf_source_inputs(root, leaf / "source", scope, artifact, reader, deadline=deadline)
            if combined is None:
                expected_blockers.append("complete Source PDF hydration/composition body remains unresolved")
            elif inputs.content != combined:
                expected_blockers.append(
                    "whole PDF writer reconstruction differs from the independent PDF composition algorithm"
                )
            else:
                if row["whole_reference"] is None:
                    raise ValueError("whole PDF supported Source manuscript omitted its actual original reference")
                with current_pandoc_reader(
                    root, reader, env=env, deadline=deadline, purpose="whole-pdf-ast"
                ) as current:
                    source = current.runtime.freeze("source.md", inputs.content)
                    parsed = current.tool(
                        "pandoc",
                        [str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
                        "whole-current-source-ast",
                    )
                    ast = parsed["stdout"].encode()
                if hashlib.sha256(ast).hexdigest() != row["source"]["ast"]["sha256"]:
                    raise ValueError("whole PDF fresh current Source parse differs from original source")
                reproduced, current_reader = replay_whole_pdf_reference(
                    root,
                    leaf / "reference",
                    scope,
                    row["whole_reference"],
                    inputs,
                    ast,
                    reader,
                    run_id=original.run_id,
                    env=env,
                    deadline=deadline,
                )
                expected_blockers.extend(reproduced["original_blockers"])
                frozen = _file(row["whole_reference"], reader)
                manuscript = _Manuscript(
                    ordinal,
                    inputs,
                    ast,
                    frozen,
                    current_reader,
                    leaf / "reference",
                    json.dumps(reproduced["current_reference"], allow_nan=False).encode(),
                )
                original_reference = frozen.json_object()
                if (
                    "uninstrumented" in original_reference.get("references", {})
                    and "rasters" in original_reference["references"]["uninstrumented"]
                ):
                    reference = original_reference["references"]["uninstrumented"]
                    enclosing = native.json_object()
                    raster = candidate_pdf_raster(
                        scope,
                        formats,
                        artifact,
                        enclosing["artifacts"],
                        enclosing["tool_artifacts"],
                        reader,
                        directory=reader.root / Path(original.native_execution_relative).parent,
                        run_id=original.run_id,
                        custody=authority["source"]["current_mirror"],
                    )
                    if row["native_raster"] != raster:
                        raise ValueError("whole PDF candidate raster differs from the complete admitted enclosing run")
                    fresh = reproduced["current_reference"]["references"]["uninstrumented"]
                    findings.extend(original_reference.get("instrumentation_noninterference", {}).get("findings", []))
                    native_pixels = tuple(
                        _file({"path": item["path"], "sha256": item["sha256"]}, reader).content
                        for item in row["native_raster"]["rasters"]
                    )
                    predicates = observe_whole_pdf_source_predicates(
                        root,
                        scope,
                        artifact.id,
                        inputs,
                        ast,
                        snapshot.content,
                        native_pixels,
                        reader,
                        reference_pdf=_file(reference["pdf"], reader).content,
                        reference_rasters=tuple(_file(item, reader).content for item in reference["rasters"]),
                        whole_reference=original_reference,
                        deadline=deadline,
                    )
                    if canonical_digest(row["source_predicates"]) != canonical_digest(predicates):
                        raise ValueError("whole PDF original complete Source/page/control selection differs")
                    current_predicates = observe_whole_pdf_source_predicates(
                        root,
                        scope,
                        artifact.id,
                        inputs,
                        ast,
                        snapshot.content,
                        native_pixels,
                        reader,
                        reference_pdf=_file(fresh["pdf"], reader).content,
                        reference_rasters=tuple(_file(item, reader).content for item in fresh["rasters"]),
                        whole_reference=reproduced["current_reference"],
                        deadline=deadline,
                    )
                    parity = predicates["witness"]["whole_page_parity"]
                    current_parity = current_predicates["witness"]["whole_page_parity"]
                    if row["every_page_parity"] != parity:
                        raise ValueError("whole PDF original candidate/reference every-page predicate differs")
                    if current_parity["findings"] != parity["findings"]:
                        raise ValueError("whole PDF fresh current Source reference changes candidate native findings")
                    reproduced["candidate_current_every_page_parity"] = current_parity
                    if projection_digest(predicates, original_reference) != projection_digest(
                        current_predicates, reproduced["current_reference"]
                    ):
                        raise ValueError("whole PDF fresh current Source semantic/control predicates differ")
                    expected_blockers.extend(predicates["blockers"])
                    findings.extend(predicates["findings"])
                    reproduced["candidate_current_source_predicates"] = current_predicates
                else:
                    expected_blockers.append(
                        "complete Source reference/native every-page comparison remains unavailable"
                    )
                    if (
                        row["native_raster"] is not None
                        or row["every_page_parity"] is not None
                        or row["source_predicates"] is not None
                    ):
                        raise ValueError("whole PDF unsupported reference cannot claim a native whole comparison")
        elif role.startswith("required-independent"):
            expected_blockers.append(
                artifact.id + ": complete original/current Source-writer reference is unimplemented"
            )
        if (
            row["blockers"] != expected_blockers
            or row["findings"] != findings
            or (
                role != "complete-manuscript-source-reference"
                and (
                    row["source"] is not None
                    or row["whole_reference"] is not None
                    or row["native_raster"] is not None
                    or row["every_page_parity"] is not None
                    or row["source_predicates"] is not None
                )
            )
        ):
            raise ValueError("whole PDF cohort conceals an unsupported original source/reference role")
        results.append(
            {
                "id": artifact.id,
                "role": role,
                "current_reproduction": reproduced,
                "source_predicates": row["source_predicates"],
                "every_page_parity": row["every_page_parity"],
                "whole_reference": row["whole_reference"],
                "blockers": expected_blockers,
                "findings": findings,
            }
        )
    owner.verify(reader, run_id=owner.run_id, deadline=deadline)
    operation.verify(reader)
    remaining(deadline)
    result = {
        "schema_version": "template-native-whole-pdf-cohort-current-v3",
        "scope": scope,
        "original_run_id": original.run_id,
        "current_run_id": owner.run_id,
        "artifacts": results,
        "remaining": raw["remaining"],
        "status": pdf_status(results, raw["remaining"]),
    }
    return result, WholePDFReference(_ISSUER, owner, reader, authority["event"], manuscript, env)
