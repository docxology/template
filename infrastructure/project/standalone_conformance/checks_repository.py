"""Repository metadata, lockfile, rendering, and shipped-path checks."""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.metadata import load_metadata_yaml, profile_markdown_files, read_text
from infrastructure.project.standalone_conformance.models import (
    RECOMMENDED,
    REQUIRED,
    Check,
    make_check,
    skipped,
)
from infrastructure.project.standalone_conformance.remote import RepositoryIdentity, parse_github_slug

_HTTP_URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_CLAIM_RE = re.compile(
    r"\b(?:ship(?:s|ped)?|commit(?:s|ted)|bundle(?:s|d)?|distribut(?:e|es|ed))\b",
    re.IGNORECASE,
)
_CLAIM_WINDOW_WORDS = 6
_NEGATION_RE = re.compile(
    r"\b(?:not|never|no|cannot|without|avoid|avoids|exclude|excludes|excluded|omit|omits|omitted|excluding|except)\b"
    r"|\b(?:isn|aren|wasn|weren|don|doesn|didn|won|wouldn|shouldn|mustn|couldn|can|haven|hasn|hadn)['’]t\b",
    re.IGNORECASE,
)
_PROGRESS_PREFIXES = (
    "Using ",
    "Resolved ",
    "Prepared ",
    "Installed ",
    "Building ",
    "Downloaded ",
    "Audited ",
    "Checked ",
)
_TOKEN_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_TOKEN_PLACEHOLDER_RE = re.compile(
    r"\{\{|<<|<[A-Za-z0-9_. -]+>|filename\.(?:png|jpe?g|svg|pdf)|\.\.\.|\b(?:TODO|TBD)\b"
)
_MARKER_RE = re.compile(r"\x01(\d+)\x01")
_CLAUSE_SPLIT_RE = re.compile(r"[,.;!?]")


def _project_context(root: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Return the ``[project]`` table and a skip reason when unavailable."""
    path = Path(root) / "pyproject.toml"
    if not path.is_file():
        return None, "pyproject.toml not present"
    text = read_text(path)
    if text is None:
        return None, "pyproject.toml is unreadable"
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return None, f"pyproject.toml is not valid TOML: {exc}"
    project = data.get("project") if isinstance(data, dict) else None
    if not isinstance(project, dict):
        return None, "pyproject.toml has no [project] table"
    return project, None


def _license_issue(root: Path, value: object) -> str | None:
    if value is None:
        return "license missing"
    if isinstance(value, str):
        return None if value.strip() else "license is empty"
    if isinstance(value, dict):
        text_value = value.get("text")
        if isinstance(text_value, str) and text_value.strip():
            return None
        file_value = value.get("file")
        if isinstance(file_value, str) and file_value.strip():
            file_rel = file_value.strip()
            if (Path(root) / file_rel).is_file():
                return None
            return f"license file {file_rel} not found"
        return "license must declare non-empty text or an existing file"
    return "license must be a string or a mapping with text or file"


def _urls_issue(urls: object) -> str | None:
    if urls is None:
        return "project.urls missing"
    if not isinstance(urls, dict):
        return "project.urls must be a mapping"
    has_http = any(isinstance(value, str) and bool(_HTTP_URL_RE.match(value.strip())) for value in urls.values())
    if not has_http:
        return "project.urls has no non-empty http(s) URL"
    return None


def _pyproject_metadata_check(
    root: Path,
    project: dict[str, Any] | None,
    skip_reason: str | None,
) -> Check:
    check_id = "versioning.pyproject-metadata"
    if project is None:
        return skipped(
            check_id,
            "versioning",
            RECOMMENDED,
            skip_reason or "pyproject.toml has no [project] table",
        )
    issues = [
        issue
        for issue in (
            _license_issue(root, project.get("license")),
            _urls_issue(project.get("urls")),
        )
        if issue
    ]
    if issues:
        return make_check(
            check_id,
            "versioning",
            RECOMMENDED,
            False,
            "; ".join(issues),
            "Declare a non-empty [project].license and at least one http(s) URL under [project.urls].",
        )
    return make_check(
        check_id,
        "versioning",
        RECOMMENDED,
        True,
        "pyproject.toml [project] license and urls metadata present",
        "",
    )


def _github_slug(value: str) -> str | None:
    return parse_github_slug(value.strip().rstrip("/"))


def _repository_url_check(
    identity: RepositoryIdentity,
    profile: dict[str, Any],
    project: dict[str, Any] | None,
) -> Check:
    check_id = "versioning.repository-url"
    configured = profile.get("repository_url") or profile.get("repository")
    root = identity.root
    expected = identity.expected(configured)
    if expected is None:
        return skipped(
            check_id,
            "versioning",
            REQUIRED,
            "cannot determine GitHub owner/repo from profile repository_url or origin remote",
        )
    expected_key = expected.lower()
    mismatches: list[str] = []
    compared = 0
    citation_path = Path(root) / "CITATION.cff"
    if citation_path.is_file():
        citation_text = read_text(citation_path)
        if citation_text is not None:
            try:
                citation_data = load_metadata_yaml(citation_text)
            except ValueError:
                citation_data = None
            if isinstance(citation_data, dict):
                repository_code = citation_data.get("repository-code")
                if isinstance(repository_code, str):
                    slug = _github_slug(repository_code)
                    if slug is not None:
                        compared += 1
                        if slug.lower() != expected_key:
                            mismatches.append(
                                f"CITATION.cff repository-code={repository_code.strip()} "
                                f"resolves to {slug} (expected {expected})"
                            )
    urls = project.get("urls") if isinstance(project, dict) else None
    if isinstance(urls, dict):
        for key in sorted(urls, key=str):
            if not isinstance(key, str) or key.lower() not in {"repository", "source"}:
                continue
            value = urls[key]
            if not isinstance(value, str) or not value.strip():
                continue
            slug = _github_slug(value)
            if slug is None:
                continue
            compared += 1
            if slug.lower() != expected_key:
                mismatches.append(f"pyproject.toml {key}={value.strip()} resolves to {slug} (expected {expected})")
    if mismatches:
        return make_check(
            check_id,
            "versioning",
            REQUIRED,
            False,
            "repository URL mismatch: " + "; ".join(mismatches),
            f"Align CITATION.cff repository-code and pyproject.toml Repository/Source URLs with "
            f"https://github.com/{expected}.",
        )
    detail = (
        f"all {compared} comparable GitHub repository URL(s) match {expected}"
        if compared
        else f"no comparable GitHub repository URLs to check (expected {expected})"
    )
    return make_check(check_id, "versioning", REQUIRED, True, detail, "")


def _first_output_line(proc: subprocess.CompletedProcess[str]) -> str:
    fallback = ""
    for stream in (proc.stderr, proc.stdout):
        for line in (stream or "").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if not fallback:
                fallback = stripped
            if stripped.startswith(_PROGRESS_PREFIXES):
                continue
            return stripped
    return fallback


def _uv_lock_check(
    root: Path,
    project: dict[str, Any] | None,
    skip_reason: str | None,
) -> Check:
    check_id = "versioning.uv-lock"
    if project is None:
        return skipped(
            check_id,
            "versioning",
            RECOMMENDED,
            skip_reason or "pyproject.toml has no [project] table",
        )
    if not (Path(root) / "uv.lock").is_file():
        return make_check(
            check_id,
            "versioning",
            RECOMMENDED,
            False,
            "uv.lock missing for pyproject.toml",
            "Run `uv lock` and commit uv.lock so installs are reproducible.",
        )
    if shutil.which("uv") is None:
        return skipped(check_id, "versioning", RECOMMENDED, "uv binary unavailable; cannot verify uv.lock")
    env = os.environ.copy()
    env["UV_NO_PROGRESS"] = "1"
    try:
        proc = subprocess.run(
            ["uv", "lock", "--check", "--offline"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return make_check(
            check_id,
            "versioning",
            RECOMMENDED,
            False,
            "uv lock --check --offline timed out after 30s",
            "Run `uv lock` and commit uv.lock.",
        )
    except OSError as exc:
        return make_check(
            check_id,
            "versioning",
            RECOMMENDED,
            False,
            f"uv invocation failed: {exc}",
            "Run `uv lock` and commit uv.lock.",
        )
    if proc.returncode == 0:
        return make_check(
            check_id,
            "versioning",
            RECOMMENDED,
            True,
            "uv.lock is up to date (uv lock --check --offline)",
            "",
        )
    first_line = _first_output_line(proc)
    if first_line:
        detail = f"uv.lock check failed (uv lock --check --offline): {first_line}"
    else:
        detail = f"uv.lock check failed (uv lock --check --offline, exit code {proc.returncode})"
    return make_check(
        check_id,
        "versioning",
        RECOMMENDED,
        False,
        detail,
        "Run `uv lock` to refresh uv.lock and commit the result.",
    )


def _render_formats_check(config_info: dict[str, Any]) -> Check:
    check_id = "manuscript.render-formats"
    data = config_info.get("data")
    ok = True
    detail = "manuscript render formats enabled or not configured"
    if isinstance(data, dict):
        render = data.get("render")
        if isinstance(render, dict):
            formats = render.get("formats")
            if isinstance(formats, dict) and formats and all(not value for value in formats.values()):
                ok = False
                entries = ", ".join(f"{key}={formats[key]!r}" for key in sorted(formats, key=str))
                detail = f"all manuscript render formats are disabled: {entries}"
    return make_check(
        check_id,
        "manuscript",
        REQUIRED,
        ok,
        detail,
        "Enable at least one manuscript render format (for example pdf: true) or remove render.formats.",
    )


def _line_claimed_paths(line: str) -> list[str]:
    """Return normalized inline-code paths directly claimed by a nearby shipping verb."""
    if not _INLINE_CODE_RE.search(line):
        return []
    tokens: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        tokens.append(match.group(1))
        return f"\x01{len(tokens) - 1}\x01"

    marked = _INLINE_CODE_RE.sub(_replace, line)
    claimed_paths: list[str] = []
    seen: set[str] = set()
    for segment in _CLAUSE_SPLIT_RE.split(marked):
        markers = [(match.start(), match.end(), int(match.group(1))) for match in _MARKER_RE.finditer(segment)]
        if not markers:
            continue
        masked = _MARKER_RE.sub(lambda match: " " * len(match.group(0)), segment)
        attributed: set[int] = set()
        for claim in _CLAIM_RE.finditer(masked):
            if _NEGATION_RE.search(masked[: claim.start()]):
                continue
            for start, _end, index in markers:
                if start <= claim.end():
                    continue
                if len(masked[claim.end() : start].split()) <= _CLAIM_WINDOW_WORDS:
                    attributed.add(index)
        for _start, _end, index in markers:
            if index not in attributed:
                continue
            claimed = _normalize_claim_path(tokens[index])
            if claimed is None or claimed in seen:
                continue
            seen.add(claimed)
            claimed_paths.append(claimed)
    return claimed_paths


def _normalize_claim_path(raw: str) -> str | None:
    token = raw.strip()
    if not token or any(char.isspace() for char in token):
        return None
    if "/" not in token:
        return None
    if token.startswith(("/", "~")) or _TOKEN_SCHEME_RE.match(token):
        return None
    if _TOKEN_PLACEHOLDER_RE.search(token):
        return None
    while token.startswith("./"):
        token = token[2:]
    token = token.rstrip("/")
    if not token:
        return None
    segments = token.split("/")
    if any(segment in {"", ".", ".."} for segment in segments):
        return None
    if segments[0] in {"refs", ".git"}:
        return None
    return token


def _parse_gitignore(root: Path) -> list[tuple[str, bool, bool]]:
    path = Path(root) / ".gitignore"
    if not path.is_file():
        return []
    text = read_text(path)
    if text is None:
        return []
    rules: list[tuple[str, bool, bool]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        negated = line.startswith("!")
        if negated:
            line = line[1:]
        if line.startswith(("\\#", "\\!")):
            line = line[1:]
        if line.endswith("/"):
            line = line.rstrip("/")
        anchored = line.startswith("/")
        if anchored:
            line = line.lstrip("/")
        if not line:
            continue
        rules.append((line, negated, anchored))
    return rules


def _pattern_segments_match(pattern_parts: list[str], candidate_parts: list[str]) -> bool:
    if not pattern_parts:
        return not candidate_parts
    head = pattern_parts[0]
    if head == "**":
        if _pattern_segments_match(pattern_parts[1:], candidate_parts):
            return True
        return bool(candidate_parts) and _pattern_segments_match(pattern_parts, candidate_parts[1:])
    if not candidate_parts or not fnmatch.fnmatchcase(candidate_parts[0], head):
        return False
    return _pattern_segments_match(pattern_parts[1:], candidate_parts[1:])


def _ignore_rule_matches(pattern: str, anchored: bool, candidate: str) -> bool:
    parts = candidate.split("/")
    if not anchored and "/" not in pattern:
        return any(fnmatch.fnmatchcase(part, pattern) for part in parts)
    prefixes = ["/".join(parts[:index]) for index in range(1, len(parts) + 1)]
    if "/" in pattern:
        pattern_parts = pattern.split("/")
        return any(_pattern_segments_match(pattern_parts, prefix.split("/")) for prefix in prefixes)
    return any(fnmatch.fnmatchcase(prefix, pattern) for prefix in prefixes)


def _is_gitignored_from_rules(rules: list[tuple[str, bool, bool]], candidate: str) -> bool:
    ignored = False
    for pattern, negated, anchored in rules:
        if _ignore_rule_matches(pattern, anchored, candidate):
            ignored = not negated
    return ignored


def _run_git(root: Path, args: list[str]) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _is_false_shipped_claim(
    root: Path,
    path: str,
    has_git: bool,
    rules: list[tuple[str, bool, bool]],
) -> bool:
    if has_git:
        ignore_proc = _run_git(root, ["check-ignore", "-q", "--no-index", "--", path])
        if ignore_proc is None or ignore_proc.returncode != 0:
            return False
        tracked_proc = _run_git(root, ["ls-files", "--error-unmatch", "--", path])
        return tracked_proc is not None and tracked_proc.returncode != 0
    if not _is_gitignored_from_rules(rules, path):
        return False
    return True


def _ignored_shipped_paths_check(
    root: Path, profile: dict[str, Any], *, markdown: tuple[Path, ...] | None = None
) -> Check:
    check_id = "docs.ignored-shipped-paths"
    resolved = Path(root).resolve()
    if markdown is None:
        markdown = profile_markdown_files(resolved, profile)
    has_git = (resolved / ".git").exists()
    rules = [] if has_git else _parse_gitignore(resolved)
    cache: dict[str, bool] = {}
    hits: list[str] = []
    for path in markdown:
        text = read_text(path)
        if text is None:
            continue
        try:
            rel = path.relative_to(resolved).as_posix()
        except ValueError:
            rel = path.name
        for line_no, line in enumerate(text.splitlines(), start=1):
            if "`" not in line:
                continue
            for claimed in _line_claimed_paths(line):
                flagged = cache.get(claimed)
                if flagged is None:
                    flagged = _is_false_shipped_claim(resolved, claimed, has_git, rules)
                    cache[claimed] = flagged
                if flagged:
                    hits.append(f"{rel}:{line_no} claims ignored path {claimed}")
    if hits:
        detail = "; ".join(hits[:8])
        if len(hits) > 8:
            detail += f"; +{len(hits) - 8} more"
        return make_check(
            check_id,
            "docs",
            REQUIRED,
            False,
            detail,
            "Commit the referenced artifact or stop claiming gitignored paths are shipped in tracked Markdown.",
        )
    return make_check(
        check_id,
        "docs",
        REQUIRED,
        True,
        "no tracked Markdown claims gitignored untracked paths are shipped",
        "",
    )


def repository_checks(
    root: Path,
    profile: dict[str, Any],
    config_info: dict[str, Any],
    checks: list[Check],
    *,
    markdown: tuple[Path, ...] | None = None,
    identity: RepositoryIdentity | None = None,
) -> None:
    """Append repository metadata, lockfile, rendering, and shipped-path checks."""
    root_path = Path(root)
    project, skip_reason = _project_context(root_path)
    checks.append(_pyproject_metadata_check(root_path, project, skip_reason))
    if identity is not None and identity.root != root_path:
        raise ValueError("Repository identity belongs to a different checkout")
    checks.append(_repository_url_check(identity or RepositoryIdentity(root_path), profile, project))
    checks.append(_uv_lock_check(root_path, project, skip_reason))
    checks.append(_render_formats_check(config_info))
    checks.append(_ignored_shipped_paths_check(root_path, profile, markdown=markdown))


__all__ = ["repository_checks"]
