"""Closed Stage 04 failure DATA for the actual installed native child."""

from __future__ import annotations

import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_text_confined, read_bytes_confined
from infrastructure.project.public_acceptance_evidence import evidence_directory


_REPORT = Path("output/reports/validation_report.json")
_MAX_REPORT_BYTES = 512 * 1024
_CHECKS = frozenset(
    {
        "Artifact manifest",
        "Claim verification",
        "Enabled render outputs",
        "Evidence registry",
        "Figure registry",
        "Markdown validation",
        "Output structure",
        "PDF validation",
        "Project design overlays",
        "Prose quality",
        "Render configuration",
        "Rendered provenance inputs",
        "Transmission bookends",
    }
)
# Only Source-authored codes from validation.rendered_snapshot are exportable.
_CODES = frozenset(
    {
        "ARTIFACT_MANIFEST_EMPTY",
        "ARTIFACT_MANIFEST_INCOMPLETE",
        "ARTIFACT_MANIFEST_INVALID",
        "ARTIFACT_MANIFEST_MISSING",
        "COMPOSITION_DRIFT",
        "COMPOSITION_INVALID",
        "COMPOSITION_MISSING",
        "EVIDENCE_PATH_ESCAPE",
        "GENERATED_MANUSCRIPT_INVALID",
        "MANUSCRIPT_SOURCE_MISSING",
        "OUTPUT_TREE_INVALID",
        "PROJECT_CONFIG_MISSING",
        "PROJECT_LINK_INVALID",
        "PROJECT_REPOSITORY_INVALID",
        "PROJECT_REPOSITORY_MISSING",
        "PROJECT_SOURCE_MISSING",
        "SOURCE_SYMLINK_CYCLE",
        "SOURCE_SYMLINK_ESCAPE",
        "SOURCE_SYMLINK_INVALID",
        "SOURCE_UNREADABLE",
        "STAGE_SOURCE_MISSING",
        "UNCONSUMED_MANUSCRIPT",
        "UNDECLARED_RENDERED_MANUSCRIPT",
        "VALIDATION_INPUTS_DRIFT",
        "VALIDATION_INPUTS_INVALID",
        "VALIDATION_INPUTS_MISSING",
        "VALIDATION_NOT_GREEN",
        "VALIDATION_REPORT_INCONSISTENT",
        "VALIDATION_REPORT_INVALID",
        "VALIDATION_REPORT_MISSING",
    }
)
_PHASES = frozenset({"checks", "rendered-provenance", "project-moved", "io-error", "invalid-project-or-output"})


def _report_identity(path: Path) -> tuple[int, ...] | None:
    for parent in (path.parent.parent, path.parent):
        try:
            if not stat.S_ISDIR(parent.lstat().st_mode):
                raise ValueError("validation report ancestor is not a real directory")
        except FileNotFoundError:
            return None
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
        raise ValueError("validation report is not a single-link regular file of the native owner")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("validation report has duplicate fields")
    return result


def _safe_code(value: object) -> str | None:
    return value if isinstance(value, str) and value in _CODES else None


def _report_projection(body: bytes) -> dict[str, object]:
    raw = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(raw, dict):
        raise ValueError("invalid validation report")
    checks, figure_issues, summary = (raw.get(key) for key in ("checks", "figure_issues", "summary"))
    if (
        not isinstance(checks, dict)
        or not checks
        or not checks.keys() <= _CHECKS
        or any(type(value) is not bool for value in checks.values())
        or not isinstance(figure_issues, list)
        or any(not isinstance(issue, str) for issue in figure_issues)
        or not isinstance(summary, dict)
    ):
        raise ValueError("invalid validation report checks")
    failed = sum(value is False for value in checks.values())
    facts = {
        "total_checks": len(checks),
        "passed": len(checks) - failed,
        "failed": failed,
        "figure_issues_count": len(figure_issues),
        "all_passed": failed == 0 and not figure_issues,
    }
    if any(type(summary.get(key)) is not type(value) or summary[key] != value for key, value in facts.items()):
        raise ValueError("inconsistent validation report summary")
    result: dict[str, object] = {"status": "observed", "checks": checks, "summary": facts}
    statistics = raw.get("output_statistics")
    issue = statistics.get("rendered_provenance_issue") if isinstance(statistics, dict) else None
    if checks.get("Rendered provenance inputs") is False and isinstance(issue, dict):
        code = _safe_code(issue.get("code"))
        if code is not None:
            result["rendered_input_code"] = code
    return result


@dataclass(frozen=True)
class NativeValidationFailure:
    """Observe only the exact runtime report of a selected native attempt."""

    root: Path
    project: Path
    scope: str
    directory: Path
    root_identity: tuple[int, int]
    project_identity: tuple[int, int]
    before: tuple[int, ...] | None
    baseline_refused: bool

    def report(self) -> dict[str, object]:
        """Reject a stale, unowned, unstable or out-of-budget report."""
        target = self.project / _REPORT
        if self.baseline_refused:
            return {"status": "baseline-refused"}
        try:
            identity = _report_identity(target)
            if identity is None:
                return {"status": "missing"}
            if identity == self.before:
                return {"status": "unchanged"}
            body = read_bytes_confined(
                self.project,
                target,
                max_bytes=_MAX_REPORT_BYTES,
                expected_root_identity=self.project_identity,
            )
            if _report_identity(target) != identity:
                return {"status": "refused"}
            return _report_projection(body)
        except (OSError, ValueError, RecursionError):
            return {"status": "refused"}

    def record(self, phase: str, *, code: object = None) -> None:
        """Retain optional DATA while preserving the original Stage 04 exit."""
        from infrastructure.reporting.native_stage_child_scope import current_native_stage_directory

        try:
            if (
                phase not in _PHASES
                or current_native_stage_directory(require_validate=True, expected_scope=self.scope) != self.directory
            ):
                return
            value = {
                "schema_version": "template-native-validation-failure-v1",
                "scope": self.scope,
                "stage_key": "validate",
                "script_exit_intent": 1,
                "phase": phase,
                "rendered_provenance_code": _safe_code(code) if phase == "rendered-provenance" else None,
                "report": self.report(),
            }
            directory = evidence_directory(self.root, self.directory)
            atomic_write_text_confined(
                self.root,
                directory / "validation-failure.json",
                json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n",
                expected_root_identity=self.root_identity,
                mode=0o600,
            )
        except (OSError, ValueError, RuntimeError):
            pass  # Diagnostic custody cannot replace the Source's failure.


def prepare_native_validation_failure(root: Path, project: Path, scope: str) -> NativeValidationFailure | None:
    """Use the existing verified child attempt directory, never a nominated path."""
    native_scope = sys.modules.get("infrastructure.reporting.native_stage_child_scope")
    if native_scope is None:
        return None
    try:
        directory = native_scope.current_native_stage_directory(require_validate=True, expected_scope=scope)
        if directory is None or project != root / "projects" / scope:
            return None
        root_stat, project_stat = root.lstat(), project.lstat()
        if project.resolve(strict=True) != project or not stat.S_ISDIR(project_stat.st_mode):
            return None
    except (OSError, ValueError, RuntimeError):
        return None
    try:
        before = _report_identity(project / _REPORT)
        refused = False
    except (OSError, ValueError):
        before, refused = None, True
    return NativeValidationFailure(
        root,
        project,
        scope,
        directory,
        (root_stat.st_dev, root_stat.st_ino),
        (project_stat.st_dev, project_stat.st_ino),
        before,
        refused,
    )
