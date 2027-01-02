"""Tests, CI, links, and hygiene checks for standalone conformance."""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from infrastructure.project.standalone_conformance.links import link_issues_for_files
from infrastructure.project.standalone_conformance.metadata import profile_markdown_files, read_text
from infrastructure.project.standalone_conformance.models import (
    RECOMMENDED,
    REQUIRED,
    Check,
    make_check,
    skipped,
)
from infrastructure.project.standalone_conformance.remote import (
    fetch_actions_permissions,
    fetch_workflow_states,
    repository_slug,
    workflow_file_texts,
    workflow_files,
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

_ISSUES_UPDATE_RE = re.compile(r"\b(?:github\.rest\.)?issues\.update\b")

_CLOSED_STATE_RE = re.compile(r"\bstate\b\s*[:=]\s*['\"]?closed\b", re.IGNORECASE)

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


def _workflow_triggers_opened_issues(workflow: dict[Any, Any]) -> bool:
    on_value = workflow.get("on", workflow.get(True))
    if not isinstance(on_value, dict):
        return False
    issues = on_value.get("issues")
    if not isinstance(issues, dict):
        return False
    types = issues.get("types")
    if isinstance(types, str):
        return types.strip().lower() == "opened"
    if isinstance(types, list):
        return any(str(item).strip().lower() == "opened" for item in types)
    return False


def _permissions_allow_issues_write(permissions: Any) -> bool:
    if isinstance(permissions, str):
        return permissions.strip().lower() == "write-all"
    if isinstance(permissions, dict):
        return str(permissions.get("issues", "")).strip().lower() == "write"
    return False


def _workflow_grants_issues_write(workflow: dict[Any, Any]) -> bool:
    top = workflow.get("permissions")
    jobs = workflow.get("jobs")
    if isinstance(jobs, dict) and jobs:
        for job in jobs.values():
            if not isinstance(job, dict):
                continue
            if _permissions_allow_issues_write(job.get("permissions", top)):
                return True
        return False
    return _permissions_allow_issues_write(top)


def _workflow_closes_opened_issues(text: str) -> bool:
    try:
        workflow: Any = yaml.safe_load(text)
    except yaml.YAMLError:
        return False
    if not isinstance(workflow, dict):
        return False
    if not _workflow_triggers_opened_issues(workflow):
        return False
    if not _workflow_grants_issues_write(workflow):
        return False
    active_text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return bool(_ISSUES_UPDATE_RE.search(active_text) and _CLOSED_STATE_RE.search(active_text))


def _inherited_issue_closers(workflows: list[tuple[str, str]]) -> list[str]:
    return [rel for rel, text in workflows if _workflow_closes_opened_issues(text)]


def _inherited_workflows_check(workflows: list[tuple[str, str]]) -> Check:
    closers = _inherited_issue_closers(workflows)
    if closers:
        names = ", ".join(closers)
        return make_check(
            "ci.inherited-workflows",
            "ci",
            REQUIRED,
            False,
            f"inherited issue auto-closers in: {names}; remove upstream issue auto-closers after provenance review",
            f"Please remove upstream issue auto-closers after provenance review: {names}.",
        )
    return make_check(
        "ci.inherited-workflows",
        "ci",
        REQUIRED,
        True,
        "no workflow auto-closes newly opened issues",
        "",
    )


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
            checks.append(_inherited_workflows_check(workflow_file_texts(root)))
            for check_id, level in (
                ("ci.workflows", REQUIRED),
                ("ci.runs-tests", REQUIRED),
                ("ci.checks-manuscript", RECOMMENDED),
                ("ci.pinned-actions", RECOMMENDED),
                ("ci.locked-uv", RECOMMENDED),
                ("ci.actions-enabled", REQUIRED),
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
    runs_tests = any(workflow_runs_tests(text) for _, text in workflows)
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
    checks.append(_inherited_workflows_check(workflows))
    if not check_gh:
        checks.append(
            skipped(
                "ci.actions-enabled",
                "ci",
                REQUIRED,
                "offline audit; pass --check-gh to query GitHub repository Actions permissions",
            )
        )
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
        detail = "cannot determine GitHub owner/repo from origin remote or profile repository_url"
        remediation = "Set repository_url in compliance_profile.yaml or add a GitHub origin remote."
        checks.append(make_check("ci.actions-enabled", "ci", REQUIRED, False, detail, remediation))
        checks.append(make_check("ci.workflow-enabled", "ci", REQUIRED, False, detail, remediation))
        return
    permissions, permissions_error = fetch_actions_permissions(slug)
    states, states_error = fetch_workflow_states(slug)
    if permissions is None:
        checks.append(
            make_check(
                "ci.actions-enabled",
                "ci",
                REQUIRED,
                False,
                permissions_error or "gh repository Actions permissions query failed",
                "Authenticate gh CLI and retry with --check-gh, or omit --check-gh for an offline audit.",
            )
        )
    else:
        enabled = permissions.get("enabled") is True
        allowed_actions = permissions.get("allowed_actions", "")
        sha_pinning_required = permissions.get("sha_pinning_required") is True
        state_label = "enabled" if enabled else "disabled"
        detail = (
            f"repository Actions {state_label} "
            f"(allowed_actions={allowed_actions}, sha_pinning_required={str(sha_pinning_required).lower()})"
        )
        checks.append(
            make_check(
                "ci.actions-enabled",
                "ci",
                REQUIRED,
                enabled,
                detail,
                "Enable GitHub Actions for the repository and allow the required actions "
                "(gh api -X PUT repos/<owner>/<repo>/actions/permissions -f enabled=true).",
            )
        )
    if states is None:
        checks.append(
            make_check(
                "ci.workflow-enabled",
                "ci",
                REQUIRED,
                False,
                states_error or "gh workflow state query failed",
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


def _links_checks(
    root: Path, profile: dict[str, Any], checks: list[Check], *, markdown: tuple[Path, ...] | None = None
) -> None:
    if markdown is None:
        markdown = profile_markdown_files(root, profile)
    links_cfg = profile.get("links", {}) if isinstance(profile.get("links"), dict) else {}
    generated = tuple(str(item) for item in links_cfg.get("generated_prefixes", []) or [])
    issues = link_issues_for_files(root, markdown, generated)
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


def _hygiene_checks(
    root: Path, profile: dict[str, Any], checks: list[Check], *, markdown: tuple[Path, ...] | None = None
) -> None:
    if markdown is None:
        markdown = profile_markdown_files(root, profile)
    hits: list[str] = []
    for path in markdown:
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


# Identify operators *before* unquoting words. shlex alone makes a quoted
# '&&' argument indistinguishable from the operator between two commands.
_TOKEN = re.compile(
    r"""(?P<skip>[ \t\r]+|#[^\n]*)"""
    r"""|(?P<separator>\n|&&|\|\||[;&|])"""
    r"""|(?P<redirect><<<|<<-?|[<>]&?)"""
    r"""|(?P<word>(?:[^'"\\\s;&|<>]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")+)""",
    re.DOTALL,
)
_UV_FLAGS = {
    "--no-progress",
    "--no-sync",
    "--offline",
    "--locked",
    "--frozen",
    "--isolated",
    "--all-extras",
    "--no-project",
}
_UV_OPTIONS = {"--with", "--with-editable", "--with-requirements", "--group", "--extra", "--python", "--project"}


# Preserve only selectors with a known operand position. A matrix entry supplied
# to pytest itself can contain flags such as --collect-only.
_PYTHON_SELECTOR = re.compile(r"\$\{\{matrix\.py(?:thon(?:[-_]version)?)?\}\}")
_RUN_ID = re.compile(r"\$\{\{github\.run_(?:id|number|attempt)\}\}")
_JUNIT_OUTPUT = {"--junitxml", "--junit-xml"}
_PYTEST_INI_OVERRIDE = re.compile(r"--override-ini(?==|\Z)|-[qvsxl]*o")
_SHORT_HELP = {"pytest": re.compile(r"-[qvsxl]*[hV]"), "unittest": re.compile(r"-[vqfcb]*[hV]")}


def _expression_word(match: re.Match[str]) -> str:
    """Keep expressions opaque so their operators never split a shell command."""
    word = "${{" + match[0][3:-2].strip() + "}}"
    if _PYTHON_SELECTOR.fullmatch(word) or _RUN_ID.fullmatch(word):
        return word
    return "${{?}}"


def _commands(script: str) -> Iterator[list[str]]:
    """Yield simple shell commands without evaluating expressions or here-document data."""
    script = script.replace("\\\n", "") + "\n"
    script = re.sub(r"\$\{\{.*?\}\}", _expression_word, script, flags=re.DOTALL)
    position = 0
    argv: list[str] = []
    redirect = ""
    documents: list[tuple[str, bool]] = []
    while position < len(script):
        token = _TOKEN.match(script, position)
        if token is None:  # For example, an unterminated quoted word.
            return
        position = token.end()
        raw = token.group()
        if token.lastgroup == "skip":
            continue
        if token.lastgroup == "redirect":
            redirect = raw
        elif token.lastgroup == "word":
            word = shlex.split(raw)[0]
            if redirect in {"<<", "<<-"}:
                documents.append((word, redirect == "<<-"))
            elif not redirect:
                argv.append(word)
            redirect = ""
        else:
            if redirect:
                return
            if argv:
                if not any("${{?}}" in word for word in argv):
                    yield argv
                argv = []
            if raw == "\n":
                for delimiter, strip_tabs in documents:
                    while True:
                        end = script.find("\n", position)
                        if end < 0:
                            return
                        line = script[position:end]
                        position = end + 1
                        if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                            break
                documents.clear()


def _runs_suite(runner: str, args: list[str]) -> bool:
    """Exclude discovery and informational modes that exit without running tests."""
    if runner not in {"pytest", "unittest"}:
        return False
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--":
            break
        option = arg.partition("=")[0]
        if runner == "pytest" and option in _JUNIT_OUTPUT:
            width = _option_width(args, index)
            if not width:
                return False
            index += width
            continue
        if "$" in arg or "`" in arg:
            return False
        override = _PYTEST_INI_OVERRIDE.match(arg) if runner == "pytest" else None
        if override:
            # A quoted operand can span lines. Slice the entire remaining word.
            suffix = arg[override.end() :]
            if suffix:
                value = suffix.removeprefix("=")
            else:
                index += 1
                value = args[index] if index < len(args) else ""
                if value.startswith("-"):
                    return False
            key, separator, _ = value.partition("=")
            # Pytest injects an addopts override into its runner arguments.
            if not separator or not key.strip() or key.strip() == "addopts" or "$" in value or "`" in value:
                return False
            index += 1
            continue
        # -ch asks unittest for help but supplies a config path to pytest.
        if option in {"--help", "--version"} or _SHORT_HELP[runner].match(arg):
            return False
        if runner == "pytest" and option in {
            "--cache-show",
            "--co",
            "--collect-only",
            "--collectonly",
            "--fixtures",
            "--funcargs",
            "--fixtures-per-test",
            "--markers",
            "--setupplan",
            "--setuponly",
            "--setup-plan",
            "--setup-only",
        }:
            return False
        index += 1
    return True


def _option_width(args: list[str], index: int) -> int:
    """Count a valued option and its operand. Zero means missing or ambiguous."""
    option, joined, value = args[index].partition("=")
    if not joined:
        value = args[index + 1] if index + 1 < len(args) else ""
    if not value.strip() or value.startswith("-"):
        return 0
    if option in _JUNIT_OUTPUT:
        value = _RUN_ID.sub("0", value)
    if ("$" in value or "`" in value) and not (option == "--python" and _PYTHON_SELECTOR.fullmatch(value)):
        return 0
    return 1 if joined else 2


def _coverage_runs_suite(args: list[str]) -> bool:
    """Recognize coverage run -m without treating script arguments as programs."""
    if args[:1] != ["run"]:
        return False
    index = 1
    while index < len(args):
        option = args[index].partition("=")[0]
        if args[index] in {"-m", "--module"}:
            return index + 1 < len(args) and _runs_suite(args[index + 1], args[index + 2 :])
        if args[index] in {"-a", "--append", "--branch", "-p", "--parallel-mode"}:
            index += 1
        elif option in {"--source", "--include", "--omit", "--rcfile", "--data-file", "--context"}:
            width = _option_width(args, index)
            if not width:
                return False
            index += width
        else:
            return False
    return False


def _invokes_tests(argv: list[str]) -> bool:
    """Recognize runners in executable position and consume options with their values."""
    while argv and re.match(r"^[A-Za-z_]\w*=", argv[0]):
        argv = argv[1:]
    if argv[:2] == ["uv", "run"] or argv[:1] == ["uvx"]:
        argv = argv[2:] if argv[0] == "uv" else argv[1:]
        while argv and argv[0].startswith("-"):
            option, equals, _ = argv[0].partition("=")
            if option in _UV_OPTIONS:
                width = _option_width(argv, 0)
                if not width:
                    return False
                argv = argv[width:]
            elif option in _UV_FLAGS and not equals:
                argv = argv[1:]
            elif argv[0] == "--":
                argv = argv[1:]
                break
            else:
                return False
    elif argv[:2] in (["poetry", "run"], ["pipenv", "run"]):
        argv = argv[2:]
    if not argv or "$" in argv[0] or "`" in argv[0]:
        return False
    program = PurePosixPath(argv[0]).name
    args = argv[1:]
    if program == "coverage":
        return _coverage_runs_suite(args)
    if program in {"pytest", "unittest"}:
        return _runs_suite(program, args)
    if program in {"npm", "pnpm", "bun", "yarn"}:
        return args[:1] == ["test"] or args[:2] == ["run", "test"]
    if program in {"make", "cargo", "go"}:
        return args[:1] == ["test"]
    if re.fullmatch(r"python(?:3(?:\.\d+)?)?", program):
        while args and args[0].startswith("-"):
            if args[0] == "-m":
                if args[1:2] == ["coverage"]:
                    return _coverage_runs_suite(args[2:])
                return len(args) > 1 and _runs_suite(args[1], args[2:])
            if args[0] in {"-W", "-X"}:
                args = args[2:]
            elif re.fullmatch(r"-(?:[bBdEiIOPqRsSuvx]+|[WX].+)", args[0]):
                args = args[1:]
            else:
                return False
        if not args or "$" in args[0] or "`" in args[0]:
            return False
        program = PurePosixPath(args[0]).name
    return bool(re.fullmatch(r"test_[A-Za-z0-9_]+\.py", program))


def workflow_runs_tests(text: str) -> bool:
    """Look only at executable run steps, ignoring job names, comments and other metadata."""
    try:
        workflow = yaml.safe_load(text)
    except yaml.YAMLError:
        return False
    jobs = workflow.get("jobs") if isinstance(workflow, dict) else None
    if not isinstance(jobs, dict):
        return False
    for job in jobs.values():
        steps = job.get("steps") if isinstance(job, dict) else None
        if not isinstance(steps, list):
            continue
        for step in steps:
            run = step.get("run") if isinstance(step, dict) else None
            if isinstance(run, str) and any(_invokes_tests(argv) for argv in _commands(run)):
                return True
    return False
