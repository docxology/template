"""Standalone-repository conformance checks for docxology fleet repositories.

Adapted with attribution from ``docxology/template_docxology_public``
(``src/template_docxology_public/compliance.py`` and ``versioning.py``,
standard v0.1.0). This module keeps the checks stdlib-only so the audit can run
against any standalone checkout (public or private) offline.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

REPORT_SCHEMA = "template-repo-conformance-report/1"
VERSION_PATTERN = re.compile(r"^(?:\d{4}\.\d{1,2}\.\d{1,2}(?:\.\d+)?|\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
_PACKAGE_VERSION = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
_CITATION_VERSION = re.compile(r'^version:\s*["\']?([^"\'\s#]+)', re.MULTILINE)
_CHANGELOG_HEADING = re.compile(r"^##\s+\[?([^\]\s]+)\]?", re.MULTILINE)

_CI_TEST_HINT = re.compile(
    r"pytest|uv run|npm (?:run )?test|pnpm test|npm ci|node --test|make test|unittest|pnpm install", re.I
)
_TEST_FILE_NAMES = {".py", ".ts", ".tsx", ".js", ".mjs", ".rs"}
_SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", "dist", "build"}


def _nonempty(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _add(checks: list[dict[str, str]], check_id: str, level: str, ok: bool, detail: str, section: str) -> None:
    status = "pass" if ok else ("fail" if level == "required" else "warn")
    checks.append({"id": check_id, "section": section, "level": level, "status": status, "detail": detail})


def _manifest_version(root: Path) -> tuple[str | None, str | None]:
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        project = data.get("project")
        if isinstance(project, dict) and isinstance(project.get("version"), str):
            return "pyproject.toml", project["version"]
        return "pyproject.toml", None
    package = root / "package.json"
    if package.is_file():
        try:
            data = json.loads(package.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        version = data.get("version") if isinstance(data, dict) else None
        return "package.json", version if isinstance(version, str) else None
    return None, None


def _package_init_version(root: Path) -> tuple[str | None, str | None]:
    src = root / "src"
    if not src.is_dir():
        return None, None
    for candidate in sorted(p for p in src.iterdir() if p.is_dir()):
        init = candidate / "__init__.py"
        if init.is_file():
            match = _PACKAGE_VERSION.search(init.read_text(encoding="utf-8", errors="replace"))
            if match:
                return candidate.name, match.group(1)
    return None, None


def _citation_text(root: Path) -> str:
    path = root / "CITATION.cff"
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _changelog_versions(root: Path) -> list[str]:
    path = root / "CHANGELOG.md"
    if not path.is_file():
        return []
    versions = []
    for match in _CHANGELOG_HEADING.finditer(path.read_text(encoding="utf-8", errors="replace")):
        value = match.group(1).strip()
        if value.lower() != "unreleased":
            versions.append(value)
    return versions


def _workflow_text(root: Path) -> str:
    directory = root / ".github" / "workflows"
    if not directory.is_dir():
        return ""
    return "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(directory.iterdir())
        if path.suffix in {".yml", ".yaml"}
    )


def _find_test_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for directory in (root / "tests", root / "test", root / "src" / "tests", root / "client", root / "web-app"):
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            name = path.name
            if (
                path.is_file()
                and path.suffix in _TEST_FILE_NAMES
                and (name.startswith("test_") or name.endswith("_test.py") or ".test." in name or ".spec." in name)
            ):
                found.append(path)
    return sorted(set(found))


def _manuscript_sections(root: Path) -> list[str]:
    config = root / "docs" / "manuscript" / "config.yaml"
    if not config.is_file():
        return []
    text = config.read_text(encoding="utf-8", errors="replace")
    sections: list[str] = []
    in_files = False
    for line in text.splitlines():
        if re.match(r"^files:\s*$", line):
            in_files = True
            continue
        if in_files:
            match = re.match(r"^\s+-\s+([^\s#]+)", line)
            if match:
                sections.append(match.group(1).strip("\"'"))
            elif line.strip() and not line.startswith((" ", "\t", "#")):
                break
    return sections


def _check_manuscript(root: Path, checks: list[dict[str, str]], version: str | None) -> None:
    man = root / "docs" / "manuscript"
    if not man.is_dir():
        _add(checks, "manuscript.directory", "required", False, "docs/manuscript missing", "manuscript")
        if (root / "manuscript").is_dir():
            _add(
                checks,
                "manuscript.path",
                "required",
                False,
                "manuscript/ exists at repo root; move to docs/manuscript/",
                "manuscript",
            )
        return
    _add(checks, "manuscript.directory", "required", True, "docs/manuscript present", "manuscript")
    _add(
        checks, "manuscript.readme", "required", _nonempty(man / "README.md"), "docs/manuscript/README.md", "manuscript"
    )
    config = man / "config.yaml"
    _add(checks, "manuscript.config", "required", _nonempty(config), "docs/manuscript/config.yaml", "manuscript")
    text = config.read_text(encoding="utf-8", errors="replace") if config.is_file() else ""
    _add(
        checks,
        "manuscript.config.title",
        "required",
        bool(re.search(r"^\s+title:\s*\S", text, re.M)),
        "paper.title",
        "manuscript",
    )
    _add(
        checks,
        "manuscript.config.version",
        "required",
        bool(re.search(r"^\s+version:\s*\S", text, re.M)),
        "paper.version",
        "manuscript",
    )
    stamp = re.search(r"^\s+version:\s*[\"']?([^\"'\s#]+)", text, re.M)
    if stamp and version:
        _add(
            checks,
            "manuscript.version",
            "recommended",
            stamp.group(1) == version,
            f"paper.version {stamp.group(1)!r} vs manifest {version!r}",
            "manuscript",
        )
    _add(
        checks,
        "manuscript.config.authors",
        "required",
        bool(re.search(r"^authors:\s*$", text, re.M)),
        "authors block",
        "manuscript",
    )
    _add(
        checks,
        "manuscript.references",
        "required",
        _nonempty(man / "references.bib"),
        "docs/manuscript/references.bib",
        "manuscript",
    )
    sections = _manuscript_sections(root)
    if sections:
        missing = [name for name in sections if not _nonempty(man / name)]
        _add(
            checks,
            "manuscript.sections",
            "required",
            not missing,
            f"{len(sections)} declared section(s); missing={missing}",
            "manuscript",
        )
    else:
        md_sections = [p for p in sorted(man.glob("*.md")) if p.name not in {"README.md", "SYNTAX.md", "AGENTS.md"}]
        _add(
            checks,
            "manuscript.sections",
            "required",
            bool(md_sections),
            f"{len(md_sections)} section markdown file(s)",
            "manuscript",
        )
    _add(
        checks,
        "manuscript.agents",
        "recommended",
        _nonempty(man / "AGENTS.md"),
        "docs/manuscript/AGENTS.md",
        "manuscript",
    )


def check_repo_conformance(root: Path, visibility: str = "public") -> dict[str, Any]:
    """Audit *root* against the standalone docxology repository contract."""
    original = Path(root)
    display = original.name if original.name not in {"", ".", ".."} else original.resolve().name
    root = original.resolve()
    checks: list[dict[str, str]] = []

    license_present = _nonempty(root / "LICENSE") or _nonempty(root / "LICENSE.md")
    if visibility == "private":
        _add(
            checks,
            "files.license",
            "required",
            license_present or _nonempty(root / "NOTICE.md"),
            "LICENSE or NOTICE.md",
            "files",
        )
        _add(
            checks, "files.contributing", "recommended", _nonempty(root / "CONTRIBUTING.md"), "CONTRIBUTING.md", "files"
        )
    else:
        _add(checks, "files.license", "required", license_present, "LICENSE", "files")
        _add(checks, "files.contributing", "required", _nonempty(root / "CONTRIBUTING.md"), "CONTRIBUTING.md", "files")
    for rel, level in (
        ("README.md", "required"),
        ("CITATION.cff", "required"),
        ("CHANGELOG.md", "required"),
        ("AGENTS.md", "required"),
        ("docs/README.md", "required"),
        ("docs/api/README.md", "required"),
        ("docs/api/AGENTS.md", "recommended"),
        ("docs/AGENTS.md", "recommended"),
    ):
        _add(checks, f"files.{rel}", level, _nonempty(root / rel), rel, "files")

    manifest_name, version = _manifest_version(root)
    _add(
        checks,
        "versioning.manifest",
        "required",
        version is not None,
        f"manifest={manifest_name!r} version={version!r}",
        "versioning",
    )
    _add(
        checks,
        "versioning.format",
        "required",
        bool(version and VERSION_PATTERN.match(version)),
        f"version {version!r} is SemVer/CalVer",
        "versioning",
    )
    citation_text = _citation_text(root)
    citation_version = None
    match = _CITATION_VERSION.search(citation_text)
    if match:
        citation_version = match.group(1).strip().rstrip(",")
    for field in ("title", "authors", "license", "repository-code"):
        present = bool(re.search(rf"^{field}:\s*\S", citation_text, re.M)) or bool(
            re.search(rf'"{field}"\s*:', citation_text)
        )
        _add(checks, f"citation.{field}", "required", present, f"CITATION.cff {field}", "citation")
    _add(
        checks,
        "citation.version",
        "required",
        citation_version is not None and citation_version == version,
        f"CITATION.cff version={citation_version!r} vs manifest={version!r}",
        "citation",
    )
    _add(
        checks,
        "citation.date-released",
        "recommended",
        bool(re.search(r"^date-released:\s*\S", citation_text, re.M))
        or bool(re.search(r'"date-released"\s*:', citation_text)),
        "CITATION.cff date-released",
        "citation",
    )
    pkg_name, init_version = _package_init_version(root)
    if pkg_name is not None:
        _add(
            checks,
            "versioning.package",
            "required",
            init_version == version,
            f"{pkg_name}.__version__={init_version!r} vs manifest {version!r}",
            "versioning",
        )
    versions = _changelog_versions(root)
    _add(
        checks,
        "changelog.latest",
        "required",
        bool(versions) and versions[0] == version,
        f"newest CHANGELOG {versions[0] if versions else None!r} vs manifest {version!r}",
        "changelog",
    )
    changelog_text = (
        (root / "CHANGELOG.md").read_text(encoding="utf-8", errors="replace")
        if (root / "CHANGELOG.md").is_file()
        else ""
    )
    _add(
        checks,
        "changelog.unreleased",
        "recommended",
        "## [Unreleased]" in changelog_text or "## Unreleased" in changelog_text,
        "CHANGELOG Unreleased section",
        "changelog",
    )

    _check_manuscript(root, checks, version)

    tests = _find_test_files(root)
    _add(checks, "tests.suite", "required", bool(tests), f"{len(tests)} test file(s)", "tests")
    workflow = _workflow_text(root)
    _add(checks, "ci.workflow", "required", bool(workflow.strip()), ".github/workflows/*.yml", "ci")
    _add(
        checks,
        "ci.runs-tests",
        "required",
        bool(_CI_TEST_HINT.search(workflow)),
        "workflow invokes tests/build checks",
        "ci",
    )
    _add(
        checks,
        "ci.manuscript",
        "recommended",
        bool(re.search(r"manuscript|render", workflow, re.I)),
        "workflow validates manuscript/docs",
        "ci",
    )

    required = [c for c in checks if c["level"] == "required"]
    recommended = [c for c in checks if c["level"] == "recommended"]
    failed = [c for c in required if c["status"] == "fail"]
    warned = [c for c in recommended if c["status"] == "warn"]
    return {
        "schema": REPORT_SCHEMA,
        "repo": display,
        "root": str(root),
        "visibility": visibility,
        "ok": not failed,
        "score": {
            "required_total": len(required),
            "required_passed": len(required) - len(failed),
            "required_failed": len(failed),
            "recommended_total": len(recommended),
            "recommended_passed": len(recommended) - len(warned),
            "recommended_warnings": len(warned),
        },
        "checks": checks,
    }


def format_repo_conformance(report: dict[str, Any]) -> str:
    """Render a repo conformance report as Markdown."""
    score = report["score"]
    verdict = "PASS" if report["ok"] else "FAIL"
    lines = [
        f"## repo conformance — `{report['repo']}` ({report['visibility']}) — {verdict}",
        "",
        f"- Required: {score['required_passed']}/{score['required_total']} passed",
        f"- Recommended: {score['recommended_passed']}/{score['recommended_total']} passed",
        "",
    ]
    for status, label in (("fail", "Required failures"), ("warn", "Recommended warnings")):
        rows = [item for item in report["checks"] if item["status"] == status]
        if rows:
            lines.append(f"### {label}")
            lines.extend(f"- `{item['id']}` — {item['detail']}" for item in rows)
            lines.append("")
    return "\n".join(lines)


__all__ = ["REPORT_SCHEMA", "check_repo_conformance", "format_repo_conformance"]
