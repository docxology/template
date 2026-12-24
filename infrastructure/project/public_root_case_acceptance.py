"""All required Root v2 case cells, original prepared-runtime execution and truthful gates."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, Mapping

from infrastructure.project.public_acceptance import _entry as _unbound_entry, _probe_runtime
from infrastructure.project.public_acceptance_evidence import evidence_directory, write_json
from infrastructure.project.public_acceptance_scope import RuntimeScope
from infrastructure.project.public_capabilities import CANONICAL_CI_PYTHON_VERSIONS
from infrastructure.project.public_root_case_admission import load_policy
from infrastructure.project.public_root_case_contract import ROOT_MAX_BUDGET_SECONDS, _artifact, _root_identity
from infrastructure.project.public_root_case_units import ROOT_SHARED_OWNER, declared_units, optional_external_records
from infrastructure.project.public_root_runtime_producer import produce_runtime_cohort, read_selected_runtime
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.readiness_receipts import SCHEMA_VERSION
from infrastructure.reporting.release_readiness_profile import Requirement, required_profile
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.reporting.release_readiness_root_cases import _check_root_case_data
from infrastructure.reporting.release_readiness_validators import _checked_gate_details


def _details(
    probe: dict[str, Any],
    bundle_artifact: dict[str, str],
    observed: dict[str, Any],
    policy_sha256: str,
    *,
    portable_artifact: dict[str, str],
) -> dict[str, Any]:
    runtime = observed["runtime"]
    return {
        "execution_exit_code": 0,
        "python_version": runtime["python_version"],
        "python_full_version": runtime["python_full_version"],
        "implementation": runtime["implementation"],
        "interpreter": runtime["executable"],
        "runtime_artifact": probe["binding"],
        "root_case_bundle_artifact": bundle_artifact,
        "portable_root_artifact": portable_artifact,
        "case_policy_sha256": policy_sha256,
        "policy_artifact_sha256": observed["policy_artifact"]["sha256"],
    }


def _entry(
    root: Path,
    directory: Path,
    requirement: Requirement,
    fingerprint: str,
    status: str,
    command: list[str],
    details: dict[str, Any],
    blockers: list[dict[str, str]] | None = None,
    *,
    identity: tuple[int, int],
) -> dict[str, Any]:
    """An admitted run cannot write evidence into a replacement physical Root."""
    try:
        return _unbound_entry(
            root,
            directory,
            requirement,
            fingerprint,
            status,
            command,
            details,
            blockers,
            expected_root_identity=identity,
        )
    except (OSError, ValueError) as error:
        raise RuntimeError("original Root evidence write refused after run admission") from error


_READBACK_ERRORS = (KeyboardInterrupt, OSError, ValueError, TypeError, KeyError, RuntimeError)


def _verification_code(error: BaseException) -> int:
    return 130 if isinstance(error, KeyboardInterrupt) else 124 if isinstance(error, TimeoutError) else 1


def _failure(details: dict[str, Any], code: int) -> dict[str, Any]:
    diagnostic = {
        130: "original Root case readback interrupted",
        124: "original Root case readback deadline exhausted",
        1: "original Root case or coverage readback refused",
    }[code]
    return {**details, "execution_exit_code": code, "diagnostic": diagnostic}


def _observation_digest(actual: dict[str, Any]) -> bytes:
    """Bind all returned DATA, including the selected child's physical file observations."""
    if re.fullmatch(r"[0-9a-f]{64}", actual["selected_snapshot_sha256"]) is None:
        raise ValueError("Root selected reader did not bind its physical evidence")
    return hashlib.sha256(json.dumps(actual, sort_keys=True, allow_nan=False).encode()).digest()


class _SelectedOriginal:
    """One producer-local interval, opened and closed by independent selected interpreters."""

    def __init__(
        self,
        reader: SnapshotReader,
        binding: dict[str, str],
        probe: dict[str, Any],
        *,
        portable_artifact: dict[str, str],
    ) -> None:
        self.binding = dict(binding)
        # The selected interpreter reads the bundle, not these separately
        # produced files. Hold both across the two independent child reads.
        self._probe = _artifact(reader, probe["binding"])
        self._portable = _artifact(reader, portable_artifact)
        if self._portable.path != _artifact(reader, self.binding).path.with_name("portable-observation.json"):
            raise ValueError("Root portable observation is outside its selected cohort")
        self.actual = read_selected_runtime(reader, self.binding)
        self._digest = _observation_digest(self.actual)
        self.passing: dict[str, dict[str, Any]] = {}

    def close(self, root: Path, gates: dict[str, Any]) -> None:
        # Pin each written gate across the final child. The child independently
        # reopens the entire cohort, including files never read by this parent.
        closing = SnapshotReader(root)
        for key, details in self.passing.items():
            gate = gates[key]
            payload = _artifact(closing, {"path": gate["artifact"], "sha256": gate["artifact_sha256"]}).json_object()
            if payload["gate"] != key or payload["status"] != "pass" or payload["details"] != details:
                raise ValueError("Root projected gate changed before original readback")
            if _artifact(closing, details["runtime_artifact"]) != self._probe:
                raise ValueError("Root selected runtime probe changed across its gate writes")
            if _artifact(closing, details["portable_root_artifact"]) != self._portable:
                raise ValueError("Root portable observation changed across its gate writes")
        fresh = read_selected_runtime(closing, self.binding)
        if self._digest != _observation_digest(fresh) or self._digest != _observation_digest(self.actual):
            raise ValueError("Root original evidence changed across its gate writes")


def _verified_gate(
    root: Path,
    directory: Path,
    requirement: Requirement,
    fingerprint: str,
    command: list[str],
    details: dict[str, Any],
    identity: tuple[int, int],
    original: _SelectedOriginal,
) -> tuple[dict[str, Any], int]:
    from infrastructure.project.public_acceptance_evidence import gate_payload

    try:
        reader = SnapshotReader(root)
        payload = gate_payload(requirement, fingerprint, "pass", details)
        checked = _checked_gate_details(requirement, payload, reader)
        if checked.get("root_case_bundle_artifact") != original.binding:
            raise ValueError("Root gate does not belong to the selected original")
        _check_root_case_data(requirement, checked, reader, original.actual)
        if not reader.unchanged():
            raise ValueError("Root acceptance consumed source changed")
    except _READBACK_ERRORS as error:
        code = _verification_code(error)
        entry = _entry(
            root, directory, requirement, fingerprint, "fail", command, _failure(details, code), identity=identity
        )
        return entry, code
    entry = _entry(root, directory, requirement, fingerprint, "pass", command, details, identity=identity)
    original.passing[requirement.id] = details
    return entry, 0


def _close_originals(
    root: Path,
    originals: dict[str, _SelectedOriginal],
    gates: dict[str, Any],
    lookup: dict[str, Requirement],
    fingerprint: str,
    identity: tuple[int, int],
    child_codes: list[int],
) -> bool:
    """No provisional passing gate may survive a refused or interrupted close."""
    complete = True
    for original in originals.values():
        code = 130 if 130 in child_codes else 124 if 124 in child_codes else 0
        if not code:
            try:
                original.close(root, gates)
            except _READBACK_ERRORS as error:
                code = _verification_code(error)
        if code:
            complete = False
            child_codes.append(code)
            for key, details in original.passing.items():
                gate = gates[key]
                gates[key] = _entry(
                    root,
                    (root / gate["artifact"]).parent,
                    lookup[key],
                    fingerprint,
                    "fail",
                    gate["command"],
                    _failure(details, code),
                    identity=identity,
                )
    return complete


def _owns_shared_gates(
    root: Path, directory: Path, interpreters: Mapping[str, Path], mode: str, *, hosted: bool
) -> bool:
    """Only the explicit hosted invocation can assign shared checks to another job."""
    if hosted is False:
        return True
    host, minor = sys.platform, f"{sys.version_info.major}.{sys.version_info.minor}"
    if (
        hosted is not True
        or mode != "live"
        or host not in {"linux", "darwin"}
        or set(interpreters) != {minor}
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_JOB") != "root-original"
        or (os.environ.get("HOST"), os.environ.get("MINOR")) != (host, minor)
        or directory != root / "output/readiness" / f"root-{host}-{minor}"
    ):
        raise ValueError("Hosted Root requires its single original live matrix job and matching host and interpreter")
    return (host, minor) == ROOT_SHARED_OWNER


def run_root_case_acceptance(
    root: Path,
    interpreters: Mapping[str, Path],
    *,
    evidence_dir: Path | None = None,
    mode: str = "core",
    hosted: bool = False,
    timeout_seconds: int = 7200,
    test_timeout_seconds: int = 120,
) -> dict[str, Any]:
    """Execute prepared interpreters serially; all other required cells remain explicit.

    Source-owned current policy classification is mandatory. Publication, paid operations and
    runtime acquisition are unavailable here. An enclosing program supervises
    synchronous API admission/readback if it requires a hard overall deadline.
    """
    if mode not in {"core", "live"} or set(interpreters) - set(CANONICAL_CI_PYTHON_VERSIONS):
        raise ValueError("Root v2 requires explicit core/live mode and only supported prepared interpreters")
    if any(
        type(value) is not int or not 1 <= value <= ROOT_MAX_BUDGET_SECONDS
        for value in (timeout_seconds, test_timeout_seconds)
    ):
        raise ValueError("Root runtime/case deadlines must be finite positive integers")
    if timeout_seconds <= 660:
        raise ValueError("Root runtime whole budget must exceed its canonical 660-second collection allowance")
    resolved = RuntimeScope(root, "root")
    root = resolved.root
    admitted_root = _root_identity(root)
    identity = (admitted_root[0], admitted_root[1])
    run_id = uuid.uuid4().hex
    directory = evidence_directory(root, evidence_dir or root / "output/readiness" / f"root-v2-{run_id}", fresh=True)
    shared = _owns_shared_gates(root, directory, interpreters, mode, hosted=hosted)
    reader = SnapshotReader(root)
    policy, _, _, prerequisites = load_policy(reader)
    units = declared_units(policy, prerequisites)
    resolved.require_case_units(reader)
    fingerprint = resolved.source_identity()
    requirements, faults = required_profile(root, reader, fingerprint)
    if faults:
        raise ValueError("Root v2 required source/profile declarations are invalid or unavailable")
    lookup = {item.id: item for item in requirements}
    cells = [item for item in requirements if item.kind == "root-case"]
    policy_requirement, coverage_requirement = lookup["root:case-policy"], lookup["root:coverage"]
    gates: dict[str, Any] = {}
    originals: dict[str, _SelectedOriginal] = {}
    child_codes: list[int] = []
    policy_proof: tuple[dict[str, Any], list[str]] | None = None
    coverage_proof: tuple[dict[str, Any], list[str]] | None = None
    for minor in CANONICAL_CI_PYTHON_VERSIONS:
        cell_directory = directory / minor
        try:
            probe = _probe_runtime(
                root, cell_directory, minor, interpreters.get(minor), expected_root_identity=identity
            )
        except (OSError, ValueError, TypeError) as error:
            raise RuntimeError("original Root runtime probe refused after run admission") from error
        if type(probe.get("execution_exit_code")) is int:
            child_codes.append(probe["execution_exit_code"])
        status, original_code = probe["status"], probe.get("execution_exit_code", 75)
        command = probe["command"]
        observation = None
        bundle_artifact = None
        if status == "pass":
            try:
                if _root_identity(root) != admitted_root:
                    raise RuntimeError("original Root changed before runtime cohort launch")
                produced = produce_runtime_cohort(
                    root,
                    cell_directory / "cohort",
                    interpreter=probe["interpreter"],
                    runtime_probe=probe["runtime"],
                    mode=mode,
                    timeout_seconds=timeout_seconds,
                    test_timeout_seconds=test_timeout_seconds,
                )
                bundle_artifact = produced["bundle_artifact"]
                original_code = produced["bundle"]["exit_code"]
                child_codes.append(original_code)
                native = reader.read(produced["bundle"]["process_artifact"]["path"]).json_object()
                command = native["command"]
                status = "pass" if original_code == 0 else "blocked" if original_code == 75 else "fail"
                if status == "pass":
                    originals[minor] = _SelectedOriginal(
                        reader, bundle_artifact, probe, portable_artifact=produced["portable_artifact"]
                    )
                    observation = originals[minor].actual
            except _READBACK_ERRORS as error:
                status, original_code = "fail", _verification_code(error)
                child_codes.append(original_code)
        # Every original still measures and independently reconstructs coverage.
        # Only the designated hosted job projects the shared threshold and policy.
        if shared and observation is not None and bundle_artifact is not None:
            details = _details(
                probe, bundle_artifact, observation, policy.sha256, portable_artifact=produced["portable_artifact"]
            )
            policy_proof = policy_proof or (details, command)
            if minor == coverage_requirement.python_version:
                coverage_proof = (
                    {
                        **details,
                        "coverage_artifact": observation["coverage_artifact"],
                        "branch_coverage": True,
                        "percent": observation["coverage"]["totals"]["percent_covered"],
                    },
                    command,
                )
        for index, requirement in enumerate(item for item in cells if item.python_version == minor):
            unit = next(unit for unit in units if unit.id == requirement.case_unit)
            reason = (
                "required applicable target platform unavailable"
                if requirement.case_platform != sys.platform
                else "explicit live mode required"
                if mode == "core" and unit.lane not in {"core", "offline-benchmark"}
                else ""
            )
            gate_directory = cell_directory / f"gate-{index:03d}"
            if reason or status == "blocked":
                why = reason or "selected interpreter or required execution prerequisite unavailable"
                gates[requirement.id] = _entry(
                    root,
                    gate_directory,
                    requirement,
                    fingerprint,
                    "blocked",
                    command,
                    {"python_version": minor, "diagnostic": why},
                    [{"tool": requirement.case_unit, "reason": why}],
                    identity=identity,
                )
            elif status != "pass" or observation is None or bundle_artifact is None:
                gates[requirement.id] = _entry(
                    root,
                    gate_directory,
                    requirement,
                    fingerprint,
                    "fail",
                    command,
                    {
                        "python_version": minor,
                        "execution_exit_code": original_code,
                        "diagnostic": "original prepared-runtime cohort or independent reader failed",
                        **({"runtime_artifact": probe["binding"]} if probe.get("binding") else {}),
                        **({"timed_out": probe["timed_out"]} if "timed_out" in probe else {}),
                    },
                    identity=identity,
                )
            else:
                details = {
                    **_details(
                        probe,
                        bundle_artifact,
                        observation,
                        policy.sha256,
                        portable_artifact=produced["portable_artifact"],
                    ),
                    "collected": len(requirement.case_nodes),
                    "passed": len(requirement.case_nodes),
                    "failed": 0,
                    "errors": 0,
                    "skipped": 0,
                    "deselected": 0,
                    "test_files": list(requirement.test_files),
                }
                gates[requirement.id], verification_code = _verified_gate(
                    root, gate_directory, requirement, fingerprint, command, details, identity, originals[minor]
                )
                child_codes.append(verification_code)
                if verification_code in {124, 130}:
                    original_code = verification_code if original_code != 130 else 130
                    status = "fail"
        if original_code in {124, 130}:
            break
    # A stopped runtime never erases remaining supported targets or opt-in obligations.
    for requirement in cells:
        if requirement.id not in gates:
            gates[requirement.id] = _entry(
                root,
                directory / "unobserved" / str(len(gates)),
                requirement,
                fingerprint,
                "blocked",
                ["unobserved-required-root-runtime"],
                {"diagnostic": "Root runtime stopped before required cell"},
                [{"tool": requirement.id, "reason": "required cell remains unobserved"}],
                identity=identity,
            )
    for requirement, proof in ((policy_requirement, policy_proof), (coverage_requirement, coverage_proof)):
        if proof is None or any(code in {124, 130} for code in child_codes):
            reason = (
                "no successful original required Root cohort"
                if shared
                else f"shared Root gate assigned to {ROOT_SHARED_OWNER[0]} Python {ROOT_SHARED_OWNER[1]}"
            )
            gates[requirement.id] = _entry(
                root,
                directory / requirement.kind,
                requirement,
                fingerprint,
                "blocked",
                ["unavailable-complete-root-cohort" if shared else "assigned-to-other-root-job"],
                {},
                [{"tool": requirement.id, "reason": reason}],
                identity=identity,
            )
        else:
            details, command = proof
            gates[requirement.id], verification_code = _verified_gate(
                root,
                directory / requirement.kind,
                requirement,
                fingerprint,
                command,
                details,
                identity,
                originals[details["python_version"]],
            )
            child_codes.append(verification_code)
    closed = _close_originals(root, originals, gates, lookup, fingerprint, identity, child_codes)
    current = (
        reader.unchanged()
        and resolved.source_identity() == fingerprint
        and _root_identity(root) == admitted_root
        and closed
    )
    summaries = [{"gate": key, "status": gate["status"]} for key, gate in gates.items()]
    counts = {
        state: sum(item["status"] == state for item in summaries) for state in ("pass", "fail", "blocked", "unknown")
    }
    matrix = {
        "run_id": run_id,
        "selection": "source-declared-root-v2-case-units",
        "mode": mode,
        "expected_cells": len(cells) + 2,
        "observed_cells": len(summaries),
        "source_current": current,
        "counts": counts,
        "results": summaries,
        "optional_external": optional_external_records(policy),
    }
    try:
        receipt = write_json(
            root,
            directory / "receipt.json",
            {
                "schema_version": SCHEMA_VERSION,
                "platform_version": requirements[0].platform_version,
                "source_fingerprint": fingerprint,
                "roster": list(PUBLIC_PROJECT_NAMES),
                "gates": gates,
                "root_matrix": matrix,
            },
            expected_root_identity=identity,
        )
    except (OSError, ValueError) as error:
        raise RuntimeError("original Root final receipt write refused after run admission") from error
    code = (
        130
        if 130 in child_codes
        else 124
        if 124 in child_codes
        else 1
        if not current or counts["fail"]
        else 75
        if counts["blocked"] or counts["unknown"]
        else 0
    )
    return {"receipt": receipt, "root_matrix": matrix, "exit_code": code}
