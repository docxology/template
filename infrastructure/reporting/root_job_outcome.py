"""Check one hosted Root command after preserving its original audit and process record."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import read_bytes_confined
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes


def validate_root_closure(receipt: dict[str, Any]) -> None:
    """Require a current, complete live observation even when some cells failed."""
    matrix, gates = receipt.get("root_matrix"), receipt.get("gates")
    if (
        not isinstance(matrix, dict)
        or matrix.get("source_current") is not True
        or matrix.get("mode") != "live"
        or matrix.get("selection") != "source-declared-root-v2-case-units"
        or not isinstance(gates, dict)
        or not gates
    ):
        raise ValueError("Root original lacks a current live matrix")
    rows = matrix.get("results")
    counts = dict.fromkeys(("pass", "fail", "blocked", "unknown"), 0)
    if not isinstance(rows, list) or len(rows) != len(gates):
        raise ValueError("Root original matrix inventory is incomplete")
    unobserved = set(gates)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Root original matrix row is invalid")
        name, state = row.get("gate"), row.get("status")
        if (
            not isinstance(name, str)
            or name not in unobserved
            or not isinstance(state, str)
            or state not in counts
            or not isinstance(gates[name], dict)
            or gates[name].get("status") != state
        ):
            raise ValueError("Root original matrix disagrees with its gate records")
        unobserved.remove(name)
        counts[state] += 1
    if (
        any(type(matrix.get(k)) is not int or matrix[k] != len(gates) for k in ("expected_cells", "observed_cells"))
        or matrix.get("counts") != counts
        or any(type(n) is not int for n in matrix["counts"].values())
    ):
        raise ValueError("Root original matrix counts disagree with its observations")


def _inventory(root: Path, host: str, minor: str) -> tuple[set[str], set[str]]:
    """Derive the entire matrix and this job's obligations from the reviewed policy."""
    from infrastructure.project.public_root_case_admission import load_policy
    from infrastructure.project.public_root_case_units import ROOT_SHARED_GATES, ROOT_SHARED_OWNER, required_cells

    reader = SnapshotReader(root)
    policy, _, _, prerequisites = load_policy(reader)
    cells = required_cells(policy, prerequisites)
    owned = {cell.id for cell in cells if (cell.platform, cell.runtime) == (host, minor)}
    if not owned or not reader.unchanged():
        raise ValueError("Root job has no current case inventory")
    if (host, minor) == ROOT_SHARED_OWNER:
        owned.update(ROOT_SHARED_GATES)
    return {cell.id for cell in cells} | ROOT_SHARED_GATES, owned


def require_foreign_blocked(gates: dict[str, Any], owned: set[str]) -> None:
    """Hosted receipts must explicitly block every gate assigned to a different runner."""
    if any(gates[key]["status"] != "blocked" for key in gates.keys() - owned):
        raise ValueError("Root original reported a result for a gate assigned to another runner")


def _require_original(
    receipt: dict[str, Any], process: dict[str, Any], expected: set[str], owned: set[str], command_exit: str
) -> None:
    """Each job runs one host/minor. Foreign targets force CLI exit 75 even on success."""
    validate_root_closure(receipt)
    counts = receipt["root_matrix"]["counts"]
    gates = receipt["gates"]
    if set(gates) != expected:
        raise ValueError("Root original differs from its complete declared inventory")
    if (
        command_exit != "75"
        or counts["fail"]
        or counts["unknown"]
        or not counts["blocked"]
        or any(gates[key]["status"] != "pass" for key in owned)
    ):
        raise ValueError("Root command failed or did not complete its required cells")
    require_foreign_blocked(gates, owned)
    if (
        process.get("schema_version") != "template-root-runtime-native-v3"
        or any(type(process.get(k)) is not int or process[k] != 0 for k in ("returncode", "original_returncode"))
        or process.get("timed_out") is not False
        or process.get("custody_refused") is not False
        or process.get("command_error") != ""
    ):
        raise ValueError("Root cohort did not exit cleanly")


def _record(root: Path, path: Path) -> dict[str, Any]:
    try:
        return json_object_from_bytes(read_bytes_confined(root, path, max_bytes=64 * 1024 * 1024))
    except (OSError, ValueError, RecursionError):
        # Still report the other outcome when an original failed before writing this file.
        return {}


def main() -> None:
    """Summarize before enforcing the command, worker, receipt and upload separately."""
    host, minor = os.environ["HOST"], os.environ["MINOR"]
    root = Path(os.environ.get("TEMPLATE_CI_ARTIFACT_DIRECTORY") or "output/readiness").absolute()
    directory = root / f"root-{host}-{minor}"
    process = _record(root, directory / minor / "cohort/runtime-process.json")
    receipt = _record(root, directory / "receipt.json")
    raw_exit = os.environ.get("ORIGINAL_EXIT", "")
    upload = os.environ.get("ARTIFACT_OUTCOME")
    rows = [
        ("Observation step outcome", os.environ.get("ORIGINAL_OUTCOME") or "unavailable"),
        ("Root command exit", raw_exit if raw_exit.isascii() and raw_exit.isdecimal() else "unavailable"),
    ]
    for label, field, value_type in (
        ("Root subprocess normalized exit", "returncode", int),
        ("Root subprocess original exit", "original_returncode", int),
        ("Supervisor timed out", "timed_out", bool),
    ):
        value = process.get(field)
        rows.append((label, str(value).lower() if type(value) is value_type else "unavailable"))
    rows.append(("Evidence upload outcome", upload or "unavailable"))
    for label, value in rows:
        print(f"{label} = {value}")
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as summary:
        print(f"### Original Root observation ({host}, Python {minor})\n", file=summary)
        print("| Observation | Recorded value |\n| --- | --- |", file=summary)
        for label, value in rows:
            print(f"| {label} | {value} |", file=summary)
    expected, owned = _inventory(Path.cwd(), host, minor)
    _require_original(receipt, process, expected, owned, raw_exit)
    if upload != "success":
        raise ValueError("Original Root archive was not retained")


if __name__ == "__main__":
    main()
