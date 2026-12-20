"""Repeat the four interrupted Root modules from run 91 and the portable coverage replay."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from defusedxml import ElementTree

from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy
from infrastructure.project.public_acceptance_case_policy import RootCasePolicy
from infrastructure.project.public_root_case_admission import load_policy
from infrastructure.project.public_root_lane_contract import arguments
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

PORTABLE = "project/test_root_portable.py"
MODULES = (
    "documentation/test_counts_coverage_support.py",
    "publishing/test_standalone_export.py",
    "publishing/test_standalone_mirror.py",
    "project/test_scientific_reference_replay.py",
    PORTABLE,
)


def pytest_deselected(items: list[object]) -> None:
    """Opt-in child hook. Even deselection of a new, unreviewed case is evidence of filtering."""
    if items:
        import pytest

        raise pytest.UsageError("Root regression modules forbid deselection")


def expected_cases(policy: RootCasePolicy, module: str) -> frozenset[tuple[str, str]]:
    """Project the reviewed node IDs to pytest JUnit identities without splitting parameter text."""
    cases = set()
    for family in policy.families:
        path, *classes, function = family.id.split("::")
        if path != f"tests/infra_tests/{module}":
            continue
        classname = ".".join([path.removesuffix(".py").replace("/", "."), *classes])
        for member in family.members:
            suffix = "" if member.parameter_id is None else f"[{member.parameter_id}]"
            cases.add((classname, function + suffix))
    if not cases:
        raise ValueError(f"No reviewed Root cases for {module}")
    return frozenset(cases)


def passed_cases(report: Path, expected: frozenset[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """Require all and only the reviewed tests on each attempt, including the first."""
    cases: set[tuple[str, str]] = set()
    for node in ElementTree.parse(report).iter("testcase"):
        identity = node.attrib["classname"], node.attrib["name"]
        if identity in cases or any(node.find(tag) is not None for tag in ("error", "skipped", "failure")):
            raise ValueError(f"Incomplete or duplicate regression case {identity}")
        cases.add(identity)
    if not cases or cases != expected:
        raise ValueError(
            f"Root regression selection differs from policy: missing={sorted(expected - cases)}, "
            f"unexpected={sorted(cases - expected)}"
        )
    return tuple(sorted(cases))


def main() -> int:
    """Repeat every module in fresh pytest processes and preserve each original exit."""
    root = Path.cwd()
    destination = root / "output/readiness/root-regressions"
    destination.mkdir(parents=True, exist_ok=False)
    reader = SnapshotReader(root)
    reviewed, _, _, _ = load_policy(reader)
    failed = False
    for module in MODULES:
        # Portable replay has a 720 s nested producer and a 1200 s fixture deadline.
        policy = SubprocessPolicy(
            "root-regressions", "infrastructure/core/testing/root_regressions.py", 1260 if module == PORTABLE else 600
        )
        expected = expected_cases(reviewed, module)
        for attempt in (1, 2):
            prefix = destination / f"{Path(module).stem}-{attempt}"
            xml = prefix.with_suffix(".xml")
            # Use the same import, assertion and deadline settings as the full lane.
            # The generic pytest configuration has a shorter interactive timeout.
            selection = (f"tests/infra_tests/{module}",)
            started = time.monotonic()
            result = run_with_policy(
                (
                    sys.executable,
                    "-B",
                    "-m",
                    "pytest",
                    "-p",
                    "infrastructure.core.testing.root_regressions",
                    "--junitxml",
                    str(xml),
                    *arguments(root, destination, selection, 120),
                ),
                cwd=root,
                env=None,
                policy=policy,
            )
            prefix.with_suffix(".stdout").write_text(result.stdout, encoding="utf-8")
            prefix.with_suffix(".stderr").write_text(result.stderr, encoding="utf-8")
            row = {
                "module": module,
                "attempt": attempt,
                "policy_sha256": reviewed.sha256,
                "expected_count": len(expected),
                "elapsed_seconds": time.monotonic() - started,
                "original_exit": result.original_returncode,
                "exit": result.returncode,
                "timed_out": result.timed_out,
                "error": result.command_error,
                "custody_refused": result.custody_refused,
            }
            try:
                row["count"] = len(passed_cases(xml, expected))
                row["selection_compared"] = True
            except (KeyError, OSError, ValueError, ElementTree.ParseError) as exc:
                row["report_error"] = str(exc)
                failed = True
            if (
                result.returncode != 0
                or result.original_returncode != 0
                or (result.timed_out or result.command_error or result.custody_refused)
            ):
                failed = True
            summary = json.dumps(row, sort_keys=True)
            prefix.with_suffix(".json").write_text(summary + "\n", encoding="utf-8")
            print(summary, flush=True)
    if not reader.unchanged():
        raise ValueError("Root regression policy changed during execution")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
