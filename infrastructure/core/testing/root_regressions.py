"""Isolated reproductions of the four incomplete Root modules from run 91."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from defusedxml import ElementTree

from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy
from infrastructure.project.public_root_lane_contract import arguments

MODULES = (
    "documentation/test_counts_coverage_support.py",
    "publishing/test_standalone_export.py",
    "publishing/test_standalone_mirror.py",
    "project/test_scientific_reference_replay.py",
)


def passed_cases(report: Path) -> tuple[tuple[str, str], ...]:
    """Record the actual selected tests. Refuse skips, duplicates and empty reports."""
    cases: set[tuple[str, str]] = set()
    for node in ElementTree.parse(report).iter("testcase"):
        identity = node.attrib["classname"], node.attrib["name"]
        if identity in cases or any(node.find(tag) is not None for tag in ("error", "skipped", "failure")):
            raise ValueError(f"Incomplete or duplicate regression case {identity}")
        cases.add(identity)
    if not cases:
        raise ValueError("Root regression report has no tests")
    return tuple(sorted(cases))


def main() -> int:
    """Repeat every module in fresh pytest processes and preserve each original exit."""
    root = Path.cwd()
    destination = root / "output/readiness/root-regressions"
    destination.mkdir(parents=True, exist_ok=False)
    policy = SubprocessPolicy("root-regressions", "infrastructure/core/testing/root_regressions.py", 600)
    failed = False
    for module in MODULES:
        expected = None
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
                "elapsed_seconds": time.monotonic() - started,
                "original_exit": result.original_returncode,
                "exit": result.returncode,
                "timed_out": result.timed_out,
                "error": result.command_error,
                "custody_refused": result.custody_refused,
            }
            try:
                cases = passed_cases(xml)
                if attempt == 1:
                    expected = cases
                elif expected is not None and cases != expected:
                    raise ValueError("The repeated selection differs from the first run")
                row["count"] = len(cases)
                if attempt == 2:
                    row["selection_compared"] = expected is not None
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
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
