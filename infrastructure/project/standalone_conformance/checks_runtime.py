"""Tests, CI, links, and hygiene checks for standalone conformance."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.links import find_link_issues
from infrastructure.project.standalone_conformance.metadata import read_text, tracked_markdown_files
from infrastructure.project.standalone_conformance.models import (
    RECOMMENDED,
    REQUIRED,
    Check,
    make_check,
    skipped,
)
from infrastructure.project.standalone_conformance.remote import (
    fetch_workflow_states,
    repository_slug,
    workflow_file_texts,
    workflow_files,
)

_TEST_CMD_RE = re.compile(
    r"\bpytest\b|python3?\s+-m\s+pytest|npm\s+(?:run\s+)?test|pnpm\s+test|bun\s+test|"
    r"yarn\s+test|make\s+test|\bunittest\b|cargo\s+test|go\s+test|\btest_[A-Za-z0-9_]+\.py\b"
)

_CI_CHECKS_RE = re.compile(
    r"render_manuscript|check_manuscript|manuscript|check_compliance|standalone_conformance|"
    r"check_versioning|build_api_docs"
)

_ACTION_USE_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)")

_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")

_UV_SYNC_RE = re.compile(r"\buv\s+sync\b")

_UVX_RE = re.compile(r"\buvx\s+[A-Za-z0-9_.-]+(?:\s|$)")

_LOCAL_PATH_RE = re.compile(r"(?<![\w.])/(?:Users|home)/[A-Za-z0-9._-]+/")

_TEST_SUFFIXES: tuple[str, ...] = (".test.js", ".test.ts", ".test.tsx", ".spec.js", ".spec.ts", ".spec.tsx")


def _test_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    found: list[Path] = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        name = path.name
        is_python_test = name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))
        is_web_test = any(name.endswith(suffix) for suffix in _TEST_SUFFIXES)
        if not (is_python_test or is_web_test):
            continue
        text = read_text(path)
        if text is not None and text.strip():
            found.append(path)
    return found


def _test_suite(root: Path, profile: dict[str, Any]) -> tuple[list[Path], str | None, int]:
    minimum = int((profile.get("tests") or {}).get("minimum_test_files", 1))
    for dirname in ("tests", "test"):
        directory = root / dirname
        files = _test_files(directory)
        if files:
            return files, dirname, minimum
    return [], None, minimum


def _stray_test_files(root: Path) -> list[str]:
    stray: list[str] = []
    for pattern in ("test_*.py", "*_test.py"):
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                stray.append(path.relative_to(root).as_posix())
    for dirname in ("scripts", "src"):
        directory = root / dirname
        if not directory.is_dir():
            continue
        for pattern in ("test_*.py", "*_test.py"):
            for path in sorted(directory.rglob(pattern)):
                if path.is_file():
                    stray.append(path.relative_to(root).as_posix())
    return sorted(set(stray))


def _tests_checks(
    root: Path,
    profile: dict[str, Any],
    checks: list[Check],
    test_suite: tuple[list[Path], str | None, int],
) -> None:
    files, location, minimum = test_suite
    ok = len(files) >= minimum
    if ok:
        detail = f"{len(files)} non-empty test file(s) under {location}/"
    elif location is None:
        stray = _stray_test_files(root)
        detail = "no tests under tests/ or test/" + (f"; found stray tests: {', '.join(stray[:5])}" if stray else "")
    else:
        detail = f"{len(files)} test file(s) under {location}/; need at least {minimum}"
    checks.append(
        make_check(
            "tests.suite",
            "tests",
            REQUIRED,
            ok,
            detail,
            "Add at least one real test file under tests/ (or an equivalent documented suite).",
        )
    )
    stray = _stray_test_files(root)
    checks.append(
        make_check(
            "tests.location",
            "tests",
            RECOMMENDED,
            not stray,
            "no test files outside tests/" if not stray else f"tests outside tests/: {', '.join(stray[:6])}",
            "Move test files under tests/ so discovery is uniform.",
        )
    )


def _pinned_action_issues(workflows: list[tuple[str, str]]) -> list[str]:
    issues: list[str] = []
    for rel, text in workflows:
        for line_no, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            match = _ACTION_USE_RE.match(line)
            if not match:
                continue
            spec = match.group(1).strip().strip("\"'")
            if spec.startswith("./") or spec.startswith("docker://"):
                continue
            if "@" not in spec:
                issues.append(f"{rel}:{line_no} unpinned action {spec}")
                continue
            ref = spec.rsplit("@", 1)[1]
            if not _SHA_RE.match(ref):
                issues.append(f"{rel}:{line_no} mutable action ref {spec}")
    return issues


def _locked_uv_issues(workflows: list[tuple[str, str]]) -> list[str]:
    issues: list[str] = []
    for rel, text in workflows:
        for line_no, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if _UV_SYNC_RE.search(stripped) and "--locked" not in stripped and "--frozen" not in stripped:
                issues.append(f"{rel}:{line_no} uv sync without --locked/--frozen")
            if _UVX_RE.search(stripped) and "@" not in stripped:
                issues.append(f"{rel}:{line_no} uvx tool invocation without a pinned @version")
    return issues


def _ci_checks(
    root: Path,
    profile: dict[str, Any],
    checks: list[Check],
    *,
    check_gh: bool,
) -> None:
    ci = profile.get("ci", {}) if isinstance(profile.get("ci"), dict) else {}
    local_only = bool(ci.get("local_only", False))
    local_reason = str(ci.get("local_only_reason", "")).strip()
    if local_only:
        checks.append(
            make_check(
                "ci.local-only",
                "ci",
                REQUIRED,
                bool(local_reason),
                f"CI local-only policy: {local_reason}"
                if local_reason
                else "ci.local_only is true but ci.local_only_reason is empty",
                "Add a non-empty ci.local_only_reason explaining the local-only CI policy.",
            )
        )
        if local_reason:
            for check_id, level in (
                ("ci.workflows", REQUIRED),
                ("ci.runs-tests", REQUIRED),
                ("ci.checks-manuscript", RECOMMENDED),
                ("ci.pinned-actions", RECOMMENDED),
                ("ci.locked-uv", RECOMMENDED),
                ("ci.workflow-enabled", REQUIRED),
            ):
                checks.append(skipped(check_id, "ci", level, f"CI local-only: {local_reason}"))
            return

    workflows = workflow_file_texts(root)
    names = [path.name for path in workflow_files(root)]
    checks.append(
        make_check(
            "ci.workflows",
            "ci",
            REQUIRED,
            bool(workflows),
            f"{len(workflows)} workflow file(s): {', '.join(names)}"
            if workflows
            else "no .github/workflows/*.y{a}ml files",
            "Add .github/workflows/ci.yml (or declare ci.local_only with a reason).",
        )
    )
    combined = "\n".join(text for _, text in workflows)
    runs_tests = bool(_TEST_CMD_RE.search(combined))
    checks.append(
        make_check(
            "ci.runs-tests",
            "ci",
            REQUIRED,
            runs_tests,
            "workflow invokes the test suite" if runs_tests else "no workflow invokes a test command",
            "Add a push/pull_request workflow step that runs the test suite (not only Dependabot or tag releases).",
        )
    )
    checks_artifacts = bool(_CI_CHECKS_RE.search(combined))
    checks.append(
        make_check(
            "ci.checks-manuscript",
            "ci",
            RECOMMENDED,
            checks_artifacts,
            "workflow validates manuscript/version/API/compliance artifacts"
            if checks_artifacts
            else "no workflow checks manuscript, version, API docs, or compliance",
            "Add checks for version consistency, API docs, manuscript validation, and the conformance audit.",
        )
    )
    pinned = _pinned_action_issues(workflows)
    pinned_level = REQUIRED if bool(ci.get("require_pinned_actions", False)) else RECOMMENDED
    checks.append(
        make_check(
            "ci.pinned-actions",
            "ci",
            pinned_level,
            not pinned,
            f"{len(pinned)} action reference(s) need SHA pins: {'; '.join(pinned[:6])}"
            if pinned
            else "all GitHub Actions references are SHA-pinned or local",
            "Pin every third-party action to a full commit SHA (actions/foo@<40-hex-sha>).",
        )
    )
    uv_issues = _locked_uv_issues(workflows)
    checks.append(
        make_check(
            "ci.locked-uv",
            "ci",
            RECOMMENDED,
            not uv_issues,
            "; ".join(uv_issues[:6]) if uv_issues else "uv sync uses --locked/--frozen and uvx is version-pinned",
            "Use uv sync --locked and pin uvx tool versions (@x.y.z).",
        )
    )
    if not check_gh:
        checks.append(
            skipped(
                "ci.workflow-enabled",
                "ci",
                REQUIRED,
                "offline audit; pass --check-gh to query GitHub Actions workflow state",
            )
        )
        return
    slug = repository_slug(root, str(profile.get("repository_url") or profile.get("repository") or ""))
    if slug is None:
        checks.append(
            make_check(
                "ci.workflow-enabled",
                "ci",
                REQUIRED,
                False,
                "cannot determine GitHub owner/repo from origin remote or profile repository_url",
                "Set repository_url in compliance_profile.yaml or add a GitHub origin remote.",
            )
        )
        return
    states, error = fetch_workflow_states(slug)
    if states is None:
        checks.append(
            make_check(
                "ci.workflow-enabled",
                "ci",
                REQUIRED,
                False,
                error or "gh workflow state query failed",
                "Authenticate gh CLI and retry with --check-gh, or omit --check-gh for an offline audit.",
            )
        )
        return
    disabled: list[str] = []
    unknown: list[str] = []
    for path in workflow_files(root):
        rel = f".github/workflows/{path.name}"
        record = states.get(rel)
        if record is None:
            unknown.append(rel)
        elif record.get("state") != "active":
            disabled.append(f"{rel} ({record.get('state')})")
    ok = not disabled and not unknown
    detail = "all workflows active"
    if disabled or unknown:
        parts = []
        if disabled:
            parts.append(f"disabled: {', '.join(disabled)}")
        if unknown:
            parts.append(f"not reported by GitHub: {', '.join(unknown)}")
        detail = "; ".join(parts)
    checks.append(
        make_check(
            "ci.workflow-enabled",
            "ci",
            REQUIRED,
            ok,
            detail,
            "Re-enable disabled GitHub Actions workflows (gh workflow enable <name>).",
        )
    )


def _links_checks(root: Path, profile: dict[str, Any], checks: list[Check]) -> None:
    links_cfg = profile.get("links", {}) if isinstance(profile.get("links"), dict) else {}
    exclude = tuple(str(item) for item in links_cfg.get("exclude", []) or [])
    generated = tuple(str(item) for item in links_cfg.get("generated_prefixes", []) or [])
    issues = find_link_issues(root, exclude_prefixes=exclude, generated_prefixes=generated)
    hard = [issue for issue in issues if issue.kind != "generated"]
    generated_only = [issue for issue in issues if issue.kind == "generated"]
    hard_detail = (
        "all tracked relative links resolve"
        if not hard
        else f"{len(hard)} broken link(s): " + "; ".join(f"{i.path}:{i.line} -> {i.detail}" for i in hard[:8])
    )
    checks.append(
        make_check(
            "links.relative",
            "links",
            REQUIRED,
            not hard,
            hard_detail,
            "Fix broken, escaping, root-relative, or placeholder relative links in tracked Markdown.",
        )
    )
    checks.append(
        make_check(
            "links.generated",
            "links",
            RECOMMENDED,
            not generated_only,
            f"{len(generated_only)} generated-only target(s) absent in clean checkout"
            if generated_only
            else "no generated-only link targets missing",
            "Document figure-generation order or commit the referenced generated target registry.",
        )
    )


def _hygiene_checks(root: Path, profile: dict[str, Any], checks: list[Check]) -> None:
    links_cfg = profile.get("links", {}) if isinstance(profile.get("links"), dict) else {}
    exclude = tuple(str(item) for item in links_cfg.get("exclude", []) or [])
    hits: list[str] = []
    for path in tracked_markdown_files(root, exclude):
        text = read_text(path) or ""
        rel = path.relative_to(root).as_posix()
        for line_no, line in enumerate(text.splitlines(), start=1):
            match = _LOCAL_PATH_RE.search(line)
            if match:
                hits.append(f"{rel}:{line_no}")
                if len(hits) >= 8:
                    break
        if len(hits) >= 8:
            break
    checks.append(
        make_check(
            "hygiene.local-paths",
            "hygiene",
            RECOMMENDED,
            not hits,
            "no machine-local absolute paths in tracked Markdown"
            if not hits
            else f"machine-local paths in: {', '.join(hits)}",
            "Replace machine-local absolute paths (/Users/<name>/, /home/<name>/) with relative or portable paths.",
        )
    )


__all__ = [
    "_ci_checks",
    "_hygiene_checks",
    "_links_checks",
    "_test_suite",
    "_tests_checks",
]
