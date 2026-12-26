"""Non-destructive stub generation for migrating legacy standalone repositories."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import yaml

from infrastructure.project.standalone_conformance.metadata import (
    package_json_info,
    pyproject_version,
    version_file_info,
)
from infrastructure.project.standalone_conformance.profile import load_profile


def _primary_version(root: Path) -> str:
    for candidate in (pyproject_version(root)[0], package_json_info(root)[0], version_file_info(root)[0]):
        if candidate:
            return candidate
    return "0.1.0"


def _stub_content(rel: str, repo: str, version: str, as_of: str) -> str:
    if rel == "README.md":
        return (
            f"# {repo}\n\n"
            "TODO: one-paragraph description of this repository.\n\n"
            "## Documentation\n\n"
            "- [Documentation](docs/README.md)\n"
            "- [Testing](docs/guides/testing.md)\n\n"
            "## Tests\n\n"
            "Run `pytest -q` (or the repository's documented test command).\n\n"
            "## License and citation\n\n"
            "See [LICENSE](LICENSE). Cite this repository using [CITATION.cff](CITATION.cff).\n"
        )
    if rel == "CITATION.cff":
        return (
            "cff-version: 1.2.0\n"
            'message: "If you use this repository, please cite it."\n'
            f'title: "{repo}"\n'
            "type: software\n"
            "authors:\n"
            '  - given-names: "TODO"\n'
            '    family-names: "Author"\n'
            f'repository-code: "https://github.com/docxology/{repo}"\n'
            "license: Apache-2.0\n"
            f'version: "{version}"\n'
            f'date-released: "{as_of}"\n'
        )
    if rel == "CHANGELOG.md":
        return (
            "# Changelog\n\n"
            "All notable changes to this project are documented here.\n\n"
            "## [Unreleased]\n\n"
            f"## [{version}] - {as_of}\n\n"
            "- TODO: summarize this release.\n"
        )
    if rel == "AGENTS.md":
        return (
            f"# {repo} — contributor and AI-agent rules\n\n"
            "- Never commit secrets, tokens, credentials, or private data to tracked files.\n"
            "- Do not force-push shared branches, move tags, or bypass failing gates.\n"
            "- Do not hand-edit generated artifacts; regenerate them with the owning command.\n"
            "- Keep documentation and metadata aligned with the code and configuration.\n"
        )
    if rel == "CONTRIBUTING.md":
        return (
            f"# Contributing to {repo}\n\n"
            "1. Create a focused branch and make the smallest coherent change.\n"
            "2. Run the repository checks documented in `docs/verification.md`.\n"
            "3. Open a pull request describing the change and its validation evidence.\n\n"
            "TODO: add setup prerequisites, review expectations, and release steps.\n"
        )
    if rel == "docs/README.md":
        return (
            f"# {repo} documentation\n\n"
            "## Documentation map\n\n"
            "- [Documentation index](documentation-index.md)\n"
            "- [Repository standard](repository-standard.md)\n"
            "- [Verification](verification.md)\n"
            "- [API reference](api/README.md)\n"
            "- [Manuscript](manuscript/README.md)\n"
            "- [Guides](guides/getting-started.md)\n"
        )
    if rel == "docs/documentation-index.md":
        return (
            "# Documentation index\n\n"
            "- [Documentation front door](README.md)\n"
            "- [Repository standard](repository-standard.md)\n"
            "- [Verification](verification.md)\n"
            "- [API reference](api/README.md)\n"
            "- [Manuscript](manuscript/README.md)\n"
            "- [Getting started](guides/getting-started.md)\n"
            "- [Testing](guides/testing.md)\n"
        )
    if rel == "docs/repository-standard.md":
        return (
            "# Repository standard\n\n"
            f"{repo} follows the docxology standalone repository conformance standard\n"
            "(aligned with `docxology/template` and `docxology/template_docxology_public`).\n\n"
            "Run the audit with:\n\n"
            "```bash\n"
            "python scripts/audit/check_standalone_conformance.py --repo .\n"
            "```\n\n"
            "TODO: document any repository-specific exemptions in `compliance_profile.yaml`.\n"
        )
    if rel == "docs/verification.md":
        return (
            "# Verification\n\n"
            "Record the exact commands run for a change and what they prove.\n\n"
            "```bash\n"
            "pytest -q\n"
            "```\n\n"
            "TODO: list lint, test, manuscript validation, and conformance audit results.\n"
        )
    if rel == "docs/api/README.md":
        return (
            "# API reference\n\n"
            "TODO: describe how API documentation is organized and generated.\n\n"
            "Keep generated API indexes reproducible and never hand-edit them.\n"
        )
    if rel == "docs/manuscript/README.md":
        return (
            "# Manuscript\n\n"
            "TODO: describe how the manuscript under `docs/manuscript/` is validated and rendered.\n\n"
            "Declare sources in `docs/manuscript/config.yaml` with an ordered `files` list and\n"
            "`docs/manuscript/references.bib`.\n"
        )
    if rel == "docs/guides/getting-started.md":
        return f"# Getting started with {repo}\n\nTODO: installation, first run, and where outputs are written.\n"
    if rel == "docs/guides/testing.md":
        return (
            "# Testing\n\n"
            "Run the repository test suite:\n\n"
            "```bash\n"
            "pytest -q\n"
            "```\n\n"
            "TODO: describe test layout, fixtures, and what the tests prove.\n"
        )
    return f"# {repo}\n\nTODO: complete {rel}.\n"


STUB_PATHS: tuple[str, ...] = (
    "README.md",
    "CITATION.cff",
    "CHANGELOG.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "compliance_profile.yaml",
    "docs/README.md",
    "docs/documentation-index.md",
    "docs/repository-standard.md",
    "docs/verification.md",
    "docs/api/README.md",
    "docs/manuscript/README.md",
    "docs/guides/getting-started.md",
    "docs/guides/testing.md",
)

STUB_SUGGESTIONS: tuple[str, ...] = (
    "Add an OSI-approved LICENSE file (Apache-2.0 by default) or declare it in NOTICE.md.",
    "Add a package manifest (pyproject.toml or package.json) declaring the version.",
    "Add real tests under tests/ (at least one test file).",
    "Add .github/workflows/ci.yml running tests and checks, or set ci.local_only with a reason.",
    "Add docs/manuscript/config.yaml, references.bib, and section files, or set manuscript.not_planned with a reason.",
    "Generate docs/api/index.md with your API-docs generator instead of hand-editing it.",
    "Replace TODO placeholders in generated stubs and verify all relative links.",
)


def write_stubs(
    root: Path | str,
    *,
    visibility: str | None = None,
    profile_path: Path | str | None = None,
    as_of: date | None = None,
) -> dict[str, list[str]]:
    """Write minimal missing stub files without ever overwriting existing content."""
    root_path = Path(root).resolve()
    profile = load_profile(root_path, visibility=visibility, profile_path=profile_path)
    effective_visibility = str(profile.get("visibility", "public"))
    repo = root_path.name
    version = _primary_version(root_path)
    stamp = (as_of or date.today()).isoformat()
    created: list[str] = []
    skipped_existing: list[str] = []
    for rel in STUB_PATHS:
        target = root_path / rel
        try:
            target.resolve().relative_to(root_path)
        except (OSError, RuntimeError, ValueError):
            continue
        if target.exists() or target.is_symlink():
            skipped_existing.append(rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if rel == "compliance_profile.yaml":
            profile_payload = {key: value for key, value in profile.items() if not key.startswith("_")}
            profile_payload["visibility"] = effective_visibility
            content = yaml.safe_dump(profile_payload, sort_keys=False)
        else:
            content = _stub_content(rel, repo, version, stamp)
        target.write_text(content, encoding="utf-8")
        created.append(rel)
    return {
        "created": sorted(created),
        "skipped_existing": sorted(skipped_existing),
        "suggestions": list(STUB_SUGGESTIONS),
    }


__all__ = ["STUB_PATHS", "STUB_SUGGESTIONS", "write_stubs"]
