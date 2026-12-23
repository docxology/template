"""Sharded, parallel publication-output gate over per-project audits.

The audit itself is per project (`publication-audit --project`); this module turns
that into the shape a release needs: choose a roster or shard, run each project in
its own process, classify findings by severity, and emit one receipt per project.
It never re-implements the audit checks — it only schedules them and aggregates
their original JSON.

Severity policy:

* ``blocking`` — an ``error`` finding fails the gate; ``review_required`` findings
  are reported and do not fail. This is the fast lane.
* ``strict`` — ``review_required`` findings fail too. This is the release lane.

Selection policy
----------------
``--changed`` narrows the audited roster, so narrowing is only admitted for
evidence that cannot reach another project's publication output:

* An exact public-exemplar path (``projects/templates/<name>/...``) selects that
  exemplar. A manuscript edit is an exemplar source edit, so project ownership
  is resolved before any documentation exemption.
* A documentation guide outside the exemplar trees (``docs/**`` guides
  excluding ``docs/manuscript`` and ``docs/prompts``, root guides, shared
  project-tree guides, and per-package ``AGENTS.md``/``README.md``/``DESIGN.md``)
  cannot change rendered bytes; it selects nothing and says so. Control and
  data inputs such as ``.github/pip-audit-ignore.txt`` or test fixtures are not
  documentation and widen the selection.
* Every other path — shared implementation, toolchain, control file, unknown
  top-level path, unknown or non-template project tree — widens the selection to
  the whole baseline roster. A rendered-provenance receipt binds every tracked
  implementation file under ``infrastructure/`` and ``scripts/``, so one stage
  edit invalidates every exemplar's receipt.

An observed empty change set selects nothing. Observation failure raises: the
gate never guesses a clean change set. The peer policy for functional test
selection is :func:`infrastructure.core.testing.ci_selection.affected_projects`;
it additionally expands transitive reverse dependencies, which publication
outputs do not have, and it applies its documentation exemption before project
ownership.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

from infrastructure.core.testing.ci_change_scope import documentation_only
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

GateMode = Literal["blocking", "strict"]
AUDIT_MODULE = "infrastructure.validation.cli"
_SHARD = re.compile(r"^(?P<index>\d+)/(?P<count>[1-9]\d*)$")


@dataclass(frozen=True)
class ProjectGateResult:
    """One project's original audit outcome."""

    project: str
    status: str
    blocking: tuple[str, ...]
    review_required: tuple[str, ...]
    diagnostic: str = ""
    original_exit: int | None = None

    @property
    def failed(self) -> bool:
        """Return whether this project fails under any policy."""
        return bool(self.blocking) or self.status not in {"pass", "review"} or self.original_exit not in (None, 0)


@dataclass(frozen=True)
class ProjectSelection:
    """Resolved audited roster plus the reason that roster was narrowed."""

    projects: tuple[str, ...]
    reason: str
    widened: bool = False


@dataclass(frozen=True)
class PublicationGateReport:
    """Aggregate outcome for the selected roster."""

    mode: GateMode
    results: tuple[ProjectGateResult, ...]
    selection: ProjectSelection = field(default_factory=lambda: ProjectSelection((), "unspecified selection"))

    @property
    def failed(self) -> bool:
        """Return whether the gate fails under its declared severity policy."""
        if self.mode == "strict":
            return any(result.failed or result.review_required for result in self.results)
        return any(result.failed for result in self.results)

    @property
    def blocking_count(self) -> int:
        """Total error-severity findings across the roster."""
        return sum(len(result.blocking) for result in self.results)

    @property
    def review_required_count(self) -> int:
        """Total review-required findings across the roster."""
        return sum(len(result.review_required) for result in self.results)


def _exemplar_scope(path: str, roster: frozenset[str]) -> str | None:
    """Return the exemplar that owns *path*, or ``None`` for any other path."""
    parts = PurePosixPath(path).parts
    if len(parts) < 3 or parts[0] != "projects" or parts[1] != "templates":
        return None
    scope = "/".join(parts[1:3])
    return scope if scope in roster else None


def _documentation_only(path: str) -> bool:
    """Return whether a non-exemplar path is a guide that cannot change output bytes."""
    parts = PurePosixPath(path).parts
    if not parts:
        return False
    if parts[0] == "projects":
        # Shared project-tree guides are documentation; any path inside an
        # unknown or non-template project tree still widens the selection.
        return len(parts) <= 3 and parts[-1] in {"AGENTS.md", "README.md", "DESIGN.md"}
    return documentation_only((path,))


def publication_affected_projects(
    changed: tuple[str, ...] | None, *, base: tuple[str, ...] | None = None
) -> ProjectSelection:
    """Resolve the audited roster for an observed change set.

    ``None`` means no changed-path filter was requested. An empty tuple is an
    observed clean change set, which selects nothing. Any path that is not an
    exact public-exemplar path widens the selection to ``base`` because shared
    implementation, toolchain and control changes invalidate every exemplar's
    rendered-provenance receipt.
    """
    roster = frozenset(PUBLIC_PROJECT_NAMES)
    baseline = tuple(sorted(base)) if base is not None else tuple(sorted(roster))
    if changed is None:
        return ProjectSelection(baseline, "no changed-path filter requested")
    paths = tuple(sorted({str(path).replace("\\", "/") for path in changed if str(path).strip()}))
    if not paths:
        return ProjectSelection((), "no observed working-tree changes")
    affected: set[str] = set()
    documentation = 0
    for path in paths:
        scope = _exemplar_scope(path, roster)
        if scope is not None:
            affected.add(scope)
            continue
        if _documentation_only(path):
            documentation += 1
            continue
        return ProjectSelection(
            baseline,
            f"widened to the full roster: shared or unknown change {path} can affect every exemplar",
            widened=True,
        )
    narrowed = tuple(sorted(affected & set(baseline)))
    if not narrowed:
        return ProjectSelection(
            (),
            f"documentation-only change ({documentation} path(s)) cannot change rendered output",
        )
    return ProjectSelection(narrowed, "exact public-exemplar changes only")


def resolve_selection(
    *,
    projects: tuple[str, ...] = (),
    all_public: bool = False,
    changed: tuple[str, ...] | None = None,
) -> ProjectSelection:
    """Resolve an explicit, whole-roster, or changed-path selection with its reason."""
    roster = tuple(sorted(PUBLIC_PROJECT_NAMES))
    if projects:
        unknown = sorted(set(projects) - set(roster))
        if unknown:
            raise ValueError(f"unknown public project(s): {', '.join(unknown)}")
        baseline, reason = tuple(sorted(projects)), "explicit public project selection"
    elif all_public:
        baseline, reason = roster, "whole canonical public roster"
    elif changed is None:
        raise ValueError("select projects explicitly, with --all-public, or with --changed")
    else:
        baseline, reason = roster, "canonical public roster"
    if changed is None:
        return ProjectSelection(baseline, reason)
    if not projects and not all_public and not changed:
        return ProjectSelection((), "no observed working-tree changes")
    return publication_affected_projects(changed, base=baseline)


def select_projects(
    *, projects: tuple[str, ...] = (), all_public: bool, changed: tuple[str, ...] | None = None
) -> tuple[str, ...]:
    """Resolve the audited roster: explicit projects, changed-only, or the whole roster.

    ``changed=None`` applies no filter; ``changed=()`` is an observed clean change
    set and selects nothing.
    """
    return resolve_selection(projects=projects, all_public=all_public, changed=changed).projects


def shard_projects(projects: tuple[str, ...], shard: str) -> tuple[str, ...]:
    """Return one disjoint, complete slice of the roster for a CI matrix cell."""
    match = _SHARD.fullmatch(shard.strip())
    if match is None:
        raise ValueError("--shard must look like INDEX/COUNT, e.g. 0/4")
    index, count = int(match.group("index")), int(match.group("count"))
    if not 0 <= index < count:
        raise ValueError(f"--shard index must be between 0 and {count - 1}")
    return tuple(name for position, name in enumerate(sorted(projects)) if position % count == index)


def changed_project_paths(repo_root: Path) -> tuple[str, ...]:
    """Return working-tree changed paths (staged, unstaged and untracked)."""
    root = Path(repo_root)
    commands = (
        ["git", "diff", "--name-only", "HEAD"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    )
    paths: list[str] = []
    for command in commands:
        result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
        if result.returncode:
            raise ValueError(f"git refused {command[1]}; refusing to guess changed projects")
        paths.extend(line for line in result.stdout.splitlines() if line)
    return tuple(sorted(set(paths)))


def _audit_project(repo_root: Path, project: str) -> ProjectGateResult:
    """Run one project's rendered audit and classify its retained JSON.

    Severity policy is applied by the report, never by the audit call: the same
    audit JSON serves both the blocking and the strict lane, so no mode is
    threaded here.
    """
    command = [
        sys.executable,
        "-m",
        AUDIT_MODULE,
        "publication-audit",
        "--repo-root",
        str(repo_root),
        "--project",
        project,
        "--rendered",
        "--format",
        "json",
    ]
    result = subprocess.run(command, cwd=repo_root, capture_output=True, text=True, check=False)
    return _audit_result(project, result)


def _audit_result(project: str, result: subprocess.CompletedProcess[str]) -> ProjectGateResult:
    """Admit current audit JSON without allowing it to erase its original exit."""
    blocking = {"PUBLICATION.AUDIT_SUBPROCESS_FAILED"} if result.returncode else set()
    diagnostic = f"audit subprocess exited with status {result.returncode}" if result.returncode else ""

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("audit JSON repeats a field")
            value[key] = item
        return value

    try:
        payload = json.loads(result.stdout, object_pairs_hook=unique_object)
        if (
            not isinstance(payload, dict)
            or set(payload) != {"schema_version", "status", "projects", "summary", "findings"}
            or payload["schema_version"] != "template-publication-audit-v1"
            or payload["projects"] != [project]
            or payload["status"] not in {"pass", "review", "fail"}
            or not isinstance(payload["findings"], list)
        ):
            raise ValueError("audit report schema, project or status is invalid")
        findings = payload["findings"]
        fields = {
            "project",
            "path",
            "diagnostic_code",
            "severity",
            "status",
            "message",
            "evidence",
            "remediation",
            "line",
        }
        for finding in findings:
            if (
                not isinstance(finding, dict)
                or set(finding) != fields
                or any(not isinstance(finding[key], str) for key in fields - {"line"})
                or finding["project"] != project
                or not finding["diagnostic_code"]
                or (finding["severity"], finding["status"]) not in {("error", "fail"), ("warning", "review_required")}
                or type(finding["line"]) is not int
                or finding["line"] < 0
            ):
                raise ValueError("audit finding is malformed or belongs to another project")
        errors = [finding for finding in findings if finding["status"] == "fail"]
        reviews = [finding for finding in findings if finding["status"] == "review_required"]
        expected_summary = {
            "finding_count": len(findings),
            "blocking_count": len(errors),
            "review_required_count": len(reviews),
        }
        summary = payload["summary"]
        if (
            not isinstance(summary, dict)
            or summary != expected_summary
            or any(type(value) is not int for value in summary.values())
            or payload["status"] != ("fail" if errors else "review" if reviews else "pass")
        ):
            raise ValueError("audit summary or status disagrees with its findings")
    except (ValueError, TypeError) as error:
        blocking.add("PUBLICATION.AUDIT_INVALID_REPORT")
        return ProjectGateResult(
            project=project,
            status="unknown",
            blocking=tuple(sorted(blocking)),
            review_required=(),
            diagnostic="; ".join(part for part in (diagnostic, str(error)) if part),
            original_exit=result.returncode,
        )
    blocking.update(finding["diagnostic_code"] for finding in errors)
    return ProjectGateResult(
        project=project,
        status=payload["status"],
        blocking=tuple(sorted(blocking)),
        review_required=tuple(sorted({finding["diagnostic_code"] for finding in reviews})),
        diagnostic=diagnostic,
        original_exit=result.returncode,
    )


def run_publication_gate(
    repo_root: Path,
    projects: tuple[str, ...],
    *,
    mode: GateMode = "blocking",
    jobs: int = 1,
    selection: ProjectSelection | None = None,
) -> PublicationGateReport:
    """Audit every selected project, at most ``jobs`` at a time."""
    root = Path(repo_root).resolve()
    workers = max(1, min(jobs, len(projects) or 1))
    if workers == 1:
        results = tuple(_audit_project(root, project) for project in projects)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = tuple(pool.map(lambda name: _audit_project(root, name), projects))
    resolved = selection or ProjectSelection(tuple(projects), "unspecified selection")
    return PublicationGateReport(mode=mode, results=results, selection=resolved)


def write_receipts(report: PublicationGateReport, directory: Path) -> tuple[Path, ...]:
    """Write one JSON receipt per project and return the paths written.

    Each receipt records the selection that produced it, so a narrowed
    ``--changed`` run cannot be presented later as a whole-roster pass.
    """
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for result in report.results:
        path = directory / f"{Path(result.project).name}.json"
        payload = {
            "schema_version": "template-publication-gate/v2",
            "project": result.project,
            "mode": report.mode,
            "status": "fail" if (result.failed or (report.mode == "strict" and result.review_required)) else "pass",
            "audit_status": result.status,
            "original_exit": result.original_exit,
            "blocking_codes": list(result.blocking),
            "review_required_codes": list(result.review_required),
            "selection": {
                "reason": report.selection.reason,
                "widened": report.selection.widened,
                "roster_size": len(report.selection.projects),
            },
            "diagnostic": result.diagnostic,
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return tuple(written)


def format_gate_report(report: PublicationGateReport) -> str:
    """Render a compact, actionable summary grouped by diagnostic code."""
    if not report.results:
        return (
            f"publication outputs: skipped — nothing audited ({report.selection.reason}); "
            "this is not a passing audit of the roster"
        )
    failed = [
        result for result in report.results if result.failed or (report.mode == "strict" and result.review_required)
    ]
    lines = [
        f"publication outputs: {len(report.results)} project(s), mode={report.mode}, "
        f"blocking={report.blocking_count}, review_required={report.review_required_count} "
        f"[{report.selection.reason}]"
    ]
    if not failed:
        lines.append("status: pass")
        return "\n".join(lines)
    lines.append(f"status: fail ({len(failed)} project(s))")
    by_code: dict[str, list[str]] = {}
    for result in failed:
        for code in (*result.blocking, *(result.review_required if report.mode == "strict" else ())):
            by_code.setdefault(code, []).append(Path(result.project).name)
    for code in sorted(by_code):
        names = sorted(by_code[code])
        shown = ", ".join(names[:6]) + (f" (+{len(names) - 6} more)" if len(names) > 6 else "")
        lines.append(f"  {code}: {len(names)} project(s) — {shown}")
    lines.append(
        "remediation: scripts/pipeline/stage_04_validate.py --project <name>, then stage the evidence it writes"
    )
    return "\n".join(lines)


__all__ = [
    "GateMode",
    "ProjectGateResult",
    "ProjectSelection",
    "PublicationGateReport",
    "changed_project_paths",
    "format_gate_report",
    "publication_affected_projects",
    "resolve_selection",
    "run_publication_gate",
    "select_projects",
    "shard_projects",
    "write_receipts",
]
