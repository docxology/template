"""Read the SDK's original package, runtime and export evidence on its exact Linux source.

The caller authenticates the successful hosted job and archive before restoring
output/readiness. This scoped reader cannot issue platform or scientific acceptance.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from infrastructure.core.testing.pytest_profiles import TEST_RUNNER_BASE_DEPS
from infrastructure.project.public_acceptance_evidence import RUNTIME_PROBE_SCRIPT
from infrastructure.project.public_capabilities import CANONICAL_CI_PYTHON_VERSIONS as MINORS
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES as PROJECTS
from infrastructure.reporting.readiness_receipts import source_fingerprint
from infrastructure.reporting.release_readiness_profile import _gate, required_profile
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

_BASE = "output/readiness"
_TRANSFER = "root:sandbox:transfer"
_SCOPES = ("root", *PROJECTS)


def _binding(item: ArtifactSnapshot) -> dict[str, str]:
    return {"path": item.relative, "sha256": item.sha256}


def _matrix(
    reader: SnapshotReader, source: ArtifactSnapshot, report: dict[str, Any], *, installed: bool
) -> dict[tuple[str, str], dict[str, Any]]:
    """Require the complete product and the exact successful original CLI report."""
    name, key, scopes = ("installed", "scope", _SCOPES) if installed else ("runtime", "project", PROJECTS)
    matrix = report["installed_matrix" if installed else "matrix"]
    expected = {(scope, minor) for scope in scopes for minor in MINORS}
    size = len(expected)
    counts = {"pass": size, "fail": 0, "blocked": 0}
    if not installed:
        counts["unknown"] = 0
    if (
        matrix["source_current"] is not True
        or matrix["matrix_complete"] is not True
        or not re.fullmatch("[0-9a-f]{32}", matrix["run_id"])
        or matrix["counts"] != counts
        or any(type(value) is not int for value in matrix["counts"].values())
        or any(type(matrix[k]) is not int or matrix[k] != size for k in ("expected_cells", "observed_cells"))
        or not installed
        and (type(matrix["selected_cells"]) is not int or matrix["selected_cells"] != size)
        or not isinstance(matrix["results"], list)
        or len(matrix["results"]) != size
        or any(row["status"] != "pass" for row in matrix["results"])
    ):
        raise ValueError(f"incomplete or failed SDK {name} matrix")
    cells = {(row[key], row["python_version"]): row for row in matrix["results"]}
    if set(cells) != expected:
        raise ValueError(f"missing, duplicate or foreign SDK {name} cell")
    prefix = f"{_BASE}/common-cli-originals/{name}"
    original = report if installed else {"matrix": matrix, "exit_code": 0}
    printed = json.dumps({**original, "receipt": _binding(source)}, indent=2, sort_keys=True, allow_nan=False)
    reader.read(prefix + ".stderr")
    if (
        reader.read(prefix + ".exit-code").content != b"0\n"
        or reader.read(prefix + ".stdout").content != (printed + "\n").encode()
    ):
        raise ValueError(f"SDK {name} original exit or CLI report differs from its receipt")
    return cells


def _check_cells(
    reader: SnapshotReader, reports: dict[str, Any], details: dict[str, Any], *, workspace: Path
) -> tuple[int, int, str]:
    """Join the two originals through their interpreter, installed wheels and actual test observations."""
    installed, runtime = reports["installed"], reports["projects"]
    cells = _matrix(reader, reader.read(f"{_BASE}/installed/receipt.json"), installed, installed=True)
    rows = _matrix(reader, reader.read(f"{_BASE}/projects/receipt.json"), runtime, installed=False)
    packages = [*TEST_RUNNER_BASE_DEPS, "coverage"]
    for minor in MINORS:
        executable = str(workspace / "output/runtime-envs" / minor / "bin/python")
        probe = reader.read(f"{_BASE}/projects/runtime-{minor}.json")
        identity = probe.json_object()
        if (
            identity["command"] != [executable, "-I", "-B", "-c", RUNTIME_PROBE_SCRIPT, json.dumps(packages)]
            or identity["executable"] != executable
            or set(identity["packages"]) != set(packages)
            or not all(isinstance(value, str) and value for value in identity["packages"].values())
        ):
            raise ValueError(f"SDK interpreter probe differs from the selected {minor} environment")
        for scope in _SCOPES:
            cell = cells[scope, minor]
            original = reader.read(f"{_BASE}/installed/{scope}/{minor}/installed-cell.json").json_object()
            observed = details[f"{scope}:installed"]["runtime_observations"]
            if (
                cell != original
                or cell != observed[MINORS.index(minor)]
                or cell["details"]["selected_interpreter"] != executable
                or cell["details"]["selected_interpreter_sha256"] != identity["interpreter_sha256"]
                or cell["details"]["python_full_version"] != identity["python_full_version"]
                or observed[-1]["export"] != details[f"{scope}:export"]
            ):
                raise ValueError(f"SDK installed observations disagree for {scope} {minor}")
            if scope == "root":
                continue
            tested, covered = details[f"{scope}:runtime:{minor}"], details[f"{scope}:coverage:{minor}"]
            common = tested.keys() & covered.keys()
            raw = reader.read(tested["cell_artifact"]["path"]).json_object()
            row = rows[scope, minor]
            if (
                any(tested[key] != covered[key] for key in common)
                or tested["run_id"] != runtime["matrix"]["run_id"]
                or tested["runtime_artifact"] != _binding(probe)
                or any(
                    provider["wheel_artifact"] != details[f"{owner}:installed"]["wheel_artifact"]
                    for owner, provider in tested["dependency_providers"].items()
                )
                or any(
                    row[key] != tested[key] or type(row[key]) is not int
                    for key in ("execution_exit_code", "collected", "passed", "skipped")
                )
                or row["diagnostic"] != ""
                or row["coverage_percent"] != covered["percent"]
                or covered["coverage_artifact"] != {key: raw["coverage"][key] for key in ("path", "sha256")}
            ):
                raise ValueError(f"SDK runtime/coverage observations disagree for {scope} {minor}")
    wheel = cells["root", "3.14"]["details"]["wheel_artifact"]
    return len(cells), len(rows), wheel["sha256"]


def validate_sdk_evidence(root: Path, *, revision: str, repository: str, run_id: int) -> dict[str, Any]:
    """Admit only the complete source-owned SDK scope, refusing any failed original."""
    from infrastructure.reporting.required_acceptance_aggregate import _exact_source, merge_receipts

    root = root.resolve(strict=True)
    if type(run_id) is not int or run_id <= 0 or not _exact_source(root, revision):
        raise ValueError("SDK evidence needs a positive hosted run ID and clean exact source revision")
    reader = SnapshotReader(root)
    fingerprint = source_fingerprint(root)
    profile, faults = required_profile(root, reader, fingerprint)
    owners = {
        "installed": {f"{scope}:{kind}" for scope in _SCOPES for kind in ("installed", "export")},
        "projects": {
            f"{scope}:{kind}:{minor}" for scope in PROJECTS for minor in MINORS for kind in ("runtime", "coverage")
        },
        "sandbox-transfer": {_TRANSFER},
    }
    required = set().union(*owners.values())
    selected = [item for item in profile if item.id in required]
    if faults or len(selected) != len(required) or {item.id for item in selected} != required:
        raise ValueError("invalid or incomplete SDK declarations")
    version = selected[0].platform_version
    receipts = {name: reader.read(f"{_BASE}/{name}/receipt.json") for name in owners}
    reports = {name: receipt.json_object() for name, receipt in receipts.items()}
    for name, report in reports.items():
        if set(report["gates"]) != owners[name] or (
            (name != "projects" or "exit_code" in report)
            and (type(report.get("exit_code")) is not int or report["exit_code"] != 0)
        ):
            raise ValueError(f"failed or incomplete SDK original: {name}")
    entries = merge_receipts(
        list(reports.values()), revision=revision, fingerprint=fingerprint, version=version, required=required
    )["gates"]
    details = {}
    for item in selected:  # Source order validates the root export before the transfer.
        evidence = _gate(item, entries, reader, fingerprint)
        if evidence.state != "pass" or not evidence.artifact:
            raise ValueError(f"SDK gate {item.id} is {evidence.state}: {evidence.diagnostic}")
        payload = reader.read(evidence.artifact).json_object()
        if payload.get("source_fingerprint") != fingerprint:
            raise ValueError(f"SDK gate {item.id} has stale source")
        details[item.id] = payload["details"]
    installed, runtime, wheel = _check_cells(reader, reports, details, workspace=reader.root)
    transfer = reader.read(details[_TRANSFER]["transfer_artifact"]["path"]).json_object()
    if (
        transfer["repository"] != repository
        or transfer["source_commit"] != revision
        or transfer["run_id"] != str(run_id)
        or transfer["export_artifact"] != details["root:export"]["bundle_artifact"]
        or reader.validated_export_commits != dict.fromkeys(PROJECTS, revision)
    ):
        raise ValueError("SDK export or transfer differs from the selected repository, source or run")
    if source_fingerprint(root) != fingerprint or not reader.unchanged() or not _exact_source(root, revision):
        raise ValueError("SDK source or original evidence changed during verification")
    return {
        "source_commit": revision,
        "source_fingerprint": fingerprint,
        "platform_version": version,
        "repository": repository,
        "run_id": run_id,
        "installed_cells": installed,
        "runtime_cells": runtime,
        "gate_count": len(selected),
        "gate_counts": dict(Counter(item.kind for item in selected)),
        "receipt_sha256": {name: receipt.sha256 for name, receipt in receipts.items()},
        "wheel_sha256": wheel,
        "source_zip_sha256": reader.validated_exports["root"],
        "transfer_artifact_id": int(transfer["upload_outputs"]["artifact-id"]),
    }
