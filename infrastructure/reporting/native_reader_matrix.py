"""Bind one freshly checked, installed reader to the Original the aggregate collected.

Only live same-attempt collection authenticates these observations. A local JSON
document is never an admission capability. Hash only portable facts across hosts.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_reference_git import remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES, public_cell_scope
from infrastructure.reporting.native_cell_selection import validate_native_transport_receipt
from infrastructure.reporting.native_format_acceptance_contracts import (
    contract_digest,
    create_private_native_directory,
    native_artifact_contract,
)
from infrastructure.reporting.native_oracle_phase_residuals import PHASE_RESIDUAL_SCHEMA
from infrastructure.reporting.readiness_receipts import SCHEMA_VERSION
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation
    from infrastructure.reporting.release_readiness_profile import Requirement


_SCHEMA = "template-installed-native-reader-cell-v1"
_RESULT = "output/readiness/reader-cell-result.json"
_CLOSURE = "output/readiness/native-preparation/reader-code/receipt.json"
_ROLES = (
    "current_analysis",
    "current_renderer",
    "current_tex_sections",
    "current_native_artifacts",
    "current_pitch_controls",
    "current_loader_persistent_rx_control",
    "closing_custody",
    "selected_lineage",
)
_SUCCESS = {"accepted": True, "original_exit_code": 0, "timed_out": False}


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def _hash(value: object) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _sdk_files(raw: bytes) -> str:
    files = json_object_from_bytes(raw)["files"]
    if not isinstance(files, dict) or not any(k.startswith("infrastructure/") and k.endswith(".py") for k in files):
        raise ValueError("reader lacks the installed SDK file census")
    return _digest(
        {name: value for name, value in files.items() if name.startswith("infrastructure/") and name.endswith(".py")}
    )


def _original(
    operation: NativeReaderOperation,
    requirement: Requirement,
    reader: SnapshotReader,
    *,
    submitted: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive the same projection from each host's independent Original collection."""
    from infrastructure.reporting.native_hosted_original_custody import NativeHostedCellUnion

    scope = requirement.scope
    public = operation.publication
    if (
        public is None
        or reader.native_operation is not operation
        or requirement.kind != "formats"
        or requirement.id != scope + ":formats"
        or scope not in operation.originals
    ):
        raise ValueError("reader proof requires its own authenticated format gate")
    source = operation.source
    original = operation.originals[scope]
    custodian = public.custodian
    with custodian._scope_data(source, scope) as data:
        cell = custodian._cells[scope] if type(custodian) is NativeHostedCellUnion else custodian
        receipt = json_object_from_bytes(data.read(data.receipt))
        validate_native_transport_receipt((scope,), receipt)
        gate = receipt["gates"][requirement.id]
        binding = {"path": gate["artifact"], "sha256": gate["artifact_sha256"]}
        held = reader.read(binding["path"])
        if (
            cell._index["scopes"] != [scope]
            or original.scope != scope
            or original.run_id != data.launch["run_id"]
            or original.source_binding != data.source_binding()
            or receipt.get("schema_version") != SCHEMA_VERSION
            or receipt.get("platform_version") != requirement.platform_version
            or receipt.get("source_fingerprint") != source.reference.source_identity
            or held.content != data.read(binding)
            or submitted is not None
            and _digest(held.json_object()["details"]) != _digest(submitted)
        ):
            raise ValueError("reader proof differs from authenticated original gate, Source or submission")
        portable = {
            "receipt": data.receipt,
            "gate": binding,
            "index_sha256": _digest(cell._index),
            "launch_sha256": _digest(data.launch),
            "members_sha256": _digest(sorted((key, row["sha256"], row["bytes"]) for key, row in data.members.items())),
        }
    attempt = reader.read(original.native_execution_relative)
    raw = attempt.json_object()
    artifacts = native_artifact_contract(reader.root, scope, requirement.formats, reader)
    contract = contract_digest(artifacts)
    if (
        attempt.sha256 != original.native_execution_sha256
        or raw.get("run_id") != original.run_id
        or raw.get("scope") != scope
        or raw.get("status") != "pass"
        or raw.get("blockers") != []
        or type(raw.get("execution_exit_code")) is not int
        or raw["execution_exit_code"] != 0
        or not artifacts
        or raw.get("contract_digest") != contract
        or not isinstance(raw.get("artifacts"), list)
    ):
        raise ValueError("reader requires the exact successful Original and complete native contract")
    rows = []
    for item, actual in zip(artifacts, raw["artifacts"], strict=True):
        expected = {**asdict(item), "sha256": reader.read(item.path).sha256}
        if not isinstance(actual, dict) or any(actual.get(key) != value for key, value in expected.items()):
            raise ValueError("reader artifact lost its Source identity, bytes or position")
        rows.append(expected)
    return {
        "scope": scope,
        "repository": custodian.repository,
        "run_id": custodian.run_id,
        "run_attempt": custodian.run_attempt,
        "revision": source.reference.commit,
        "source_identity": source.reference.source_identity,
        "original_run_id": original.run_id,
        "sdk_files_sha256": _sdk_files(source.bindings.expected_implementation_bytes),
        "requirement_sha256": _digest(asdict(requirement)),
        "original": portable,
        "execution_sha256": attempt.sha256,
        "contract_digest": contract,
        "artifacts": rows,
    }


def _checked_replay(record: dict[str, Any], expected: dict[str, Any]) -> None:
    from infrastructure.reporting.native_format_pdf_source_decode_bounds import (
        MAX_SOURCE_DECODED_PIXELS,
        MAX_SOURCE_IMAGE_OCCURRENCES,
        MAX_SOURCE_IMAGE_PIXELS,
    )

    graphs = {
        "schema_version": PHASE_RESIDUAL_SCHEMA,
        "scope": record["scope"],
        "source_binding": [record["revision"], record["source_identity"]],
        "original_run_id": record["original_run_id"],
        "artifact_contract_digest": record["contract_digest"],
        "original": [],
        "reader": [],
    }
    observations = record["observations"]
    runs = [record[key] for key in ("original_run_id", "reader_run_id", "current_run_id")]
    count, pixels = record["admitted_occurrences"], record["decoded_pixels"]
    if (
        not all(type(key) is str and re.fullmatch("[0-9a-f]{32}", key) for key in runs)
        or len(set(runs)) != 3
        or type(count) is not int
        or type(pixels) is not int
        or not 0 <= count <= MAX_SOURCE_IMAGE_OCCURRENCES
        or not count <= pixels <= min(MAX_SOURCE_DECODED_PIXELS, count * MAX_SOURCE_IMAGE_PIXELS)
        or not isinstance(observations, dict)
        or set(observations) != {*_ROLES, "office_diagram_cohorts"}
        or not all(_hash(value) for value in observations.values())
        or not _hash(record["implementation_sha256"])
    ):
        raise ValueError("native replay lacks independent run identities, observations or a bounded decoder")
    if _digest(record) != _digest(
        {
            **expected,
            "reader_run_id": runs[1],
            "current_run_id": runs[2],
            "phases": graphs,
            "observations": observations,
            "admitted_occurrences": count,
            "decoded_pixels": pixels,
            "implementation_sha256": record["implementation_sha256"],
        }
    ):
        raise ValueError("native replay has stale bindings, residuals or a different artifact roster")


class ReaderCellCapture:
    """Record one successful in-process scientific validation before child exit."""

    def __init__(self, scope: str):
        if scope not in PUBLIC_PROJECT_NAMES:
            raise ValueError("native reader scope must belong to the public roster")
        self.scope = scope
        self.result: dict[str, Any] | None = None

    def record(
        self,
        operation: NativeReaderOperation,
        requirement: Requirement,
        details: dict[str, Any],
        reader: SnapshotReader,
    ) -> None:
        operation.verify_reader_role()
        current = operation.current_analysis
        budget = operation.office_decoded_pixel_budget
        if (
            self.result is not None
            or operation.reader_capture is not self
            or requirement.scope != self.scope
            or current is None
            or current.terminal_failure_exit() is not None
            or budget is None
            or details.get("native_oracle_residuals") != []
        ):
            raise ValueError("reader proof requires one completed fresh replay with no scientific findings")
        replay = details["current_scope_replay"]
        closing = replay["closing_custody"]
        reference = operation.source.reference
        if (
            set(replay) != set(_ROLES)
            or closing["scope"] != self.scope
            or closing["current_run_id"] != current.source.bindings.run_id
            or closing["source_commit"] != reference.commit
            or closing["source_identity"] != reference.source_identity
            or closing["deadline_monotonic"] != operation.deadline
        ):
            raise ValueError("native reader lost its fresh Current replay or original clock")
        expected = _original(operation, requirement, reader)
        observations = {**replay, "office_diagram_cohorts": details["office_diagram_cohorts"]}
        record = {
            **expected,
            "reader_run_id": operation.source.bindings.run_id,
            "current_run_id": closing["current_run_id"],
            "phases": details["native_oracle_phase_residuals"],
            "observations": {key: _digest(value) for key, value in observations.items()},
            "admitted_occurrences": budget.admitted_occurrences,
            "decoded_pixels": budget.decoded_pixels,
            "implementation_sha256": hashlib.sha256(
                operation.source.bindings.expected_implementation_bytes
            ).hexdigest(),
        }
        _checked_replay(record, expected)
        self.result = record


def read_native_reader_cell(operation: NativeReaderOperation, cell: str) -> None:
    """Run the real gate on its regenerated mirror under the immutable publication."""
    from infrastructure.reporting.evidence_class import stage_digest
    from infrastructure.reporting.native_hosted_publication import publication_root
    from infrastructure.reporting.readiness_receipts import source_fingerprint
    from infrastructure.reporting.release_readiness_profile import _gate, required_profile

    scope = public_cell_scope(cell)
    capture = operation.reader_capture
    publication = operation.publication
    if publication is None or capture is None or capture.scope != scope or capture.result is not None:
        raise ValueError("native reader requires one fresh project capture")
    root = operation.source.bindings.current_root
    reader = SnapshotReader(root, native_operation=operation, operation_deadline=operation.deadline)
    operation.verify(reader)
    fingerprint = source_fingerprint(publication_root(reader))
    profile, faults = required_profile(root, reader, fingerprint)
    if faults or fingerprint != operation.source.reference.source_identity:
        raise ValueError("native reader needs all published Source requirements")
    (requirement,) = [row for row in profile if row.scope == scope and row.kind == "formats"]
    binding = publication.custodian.native_receipt_binding()
    held = reader.read(binding["path"])
    if held.sha256 != binding["sha256"]:
        raise ValueError("native reader lost its authenticated original receipt")
    receipt = held.json_object()
    validate_native_transport_receipt((scope,), receipt)
    gate = _gate(requirement, receipt["gates"], reader, fingerprint, stage=stage_digest(root))
    if gate.state != "pass" or gate.id != requirement.id or gate.artifact is None or capture.result is None:
        raise ValueError(f"native reader failed {requirement.id} ({gate.state}) {gate.diagnostic}")
    operation.verify(reader)
    publication.verify(root, operation, operation.source.reference.commit)
    if not reader.unchanged():
        raise ValueError("native reader evidence changed during replay")
    remaining(operation.deadline)
    binding = write_json(root, root / _RESULT, capture.result, compact=True)
    remaining(operation.deadline)
    sys.stdout.write(f"installed_reader_sha256={binding['sha256']}\n")


def seal_reader_cell(
    mirror: Path,
    *,
    cell: str,
    repository: str,
    run_id: int,
    revision: str,
    source_identity: str,
    implementation: bytes,
    result: dict[str, Any],
    deadline: float,
) -> None:
    """Publish only after the installed launcher verified its actual OS result and Code closure."""
    from infrastructure.reporting.native_source_provider_bootstrap import CLOSURE_SCHEMA

    remaining(deadline)
    reader = SnapshotReader(mirror, operation_deadline=deadline)
    held = reader.read(_RESULT)
    stdout = result.get("stdout")
    marker = "installed_reader_sha256="
    if (
        not isinstance(stdout, str)
        or stdout.count(marker) != 1
        or not stdout.splitlines()
        or stdout.splitlines()[-1] != marker + held.sha256
    ):
        raise ValueError("installed reader did not attest these exact pending bytes")
    replay = held.json_object()
    closure = reader.read(_CLOSURE)
    code = closure.json_object()
    implementation_digest = hashlib.sha256(implementation).hexdigest()
    if (
        _digest({key: result.get(key) for key in _SUCCESS}) != _digest(_SUCCESS)
        or code.get("schema_version") != CLOSURE_SCHEMA
        or code.get("status") != "pass"
        or code.get("errors") != []
        or code.get("original_operation_deadline") != deadline
        or code["implementation_bytes"]["sha256"] != implementation_digest
        or replay.get("scope") != public_cell_scope(cell)
        or replay.get("repository") != repository
        or replay.get("revision") != revision
        or replay.get("source_identity") != source_identity
        or type(replay.get("run_id")) is not int
        or replay["run_id"] != run_id
        or replay.get("implementation_sha256") != implementation_digest
        or replay.get("sdk_files_sha256") != _sdk_files(implementation)
        or not reader.unchanged()
    ):
        raise ValueError("reader transport needs its own successful installed process, runtime and Source")
    packet = {
        "schema_version": _SCHEMA,
        "replay": replay,
        "launch": {
            **_SUCCESS,
            "closure_sha256": closure.sha256,
            "implementation_sha256": implementation_digest,
            "replay_sha256": _digest(replay),
        },
    }
    directory = mirror / "output/readiness/reader-cell-transport"
    create_private_native_directory(mirror, directory)
    binding = write_json(mirror, directory / "reader.json", packet, compact=True)
    written = reader.read(binding["path"])
    if (
        written.sha256 != binding["sha256"]
        or len(written.content) > 8 * 1024**2
        or _digest(written.json_object()) != _digest(packet)
        or not reader.unchanged()
    ):
        raise ValueError("reader transport exceeded its bound or changed during readback")
    remaining(deadline)


def validate_reader_packet(
    packet: dict[str, Any],
    operation: NativeReaderOperation,
    requirement: Requirement,
    details: dict[str, Any],
    reader: SnapshotReader,
) -> None:
    """Reconstruct the exact input and output obligations inside the live matrix's bracket."""
    operation.verify_reader_role()
    if operation.reader_matrix is None:
        raise ValueError("only the live matrix may consume reader observations")
    expected = _original(operation, requirement, reader, submitted=details)
    replay, launch = packet["replay"], packet["launch"]
    if not isinstance(replay, dict) or not isinstance(launch, dict) or not _hash(launch.get("closure_sha256")):
        raise ValueError("native reader packet lacks its installed process observations")
    _checked_replay(replay, expected)
    if _digest(packet) != _digest(
        {
            "schema_version": _SCHEMA,
            "replay": replay,
            "launch": {
                **_SUCCESS,
                "closure_sha256": launch["closure_sha256"],
                "implementation_sha256": replay["implementation_sha256"],
                "replay_sha256": _digest(replay),
            },
        }
    ):
        raise ValueError("native reader transport has altered runtime, OS result or replay")
