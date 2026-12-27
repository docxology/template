"""Real-filesystem fixtures for standalone repository conformance tests."""

from __future__ import annotations

import json
from pathlib import Path

PINNED_CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
PINNED_SETUP_PYTHON = "actions/setup-python@a309ff8b426b58ec0e2a45f0f869d46889d02405"


def _write(root: Path, rel: str, content: str) -> Path:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def make_conforming_repo(root: Path, name: str = "demo") -> Path:
    """Create a standalone repository fixture that satisfies every default check."""
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    _write(
        repo,
        "README.md",
        "# demo\n\nDocumentation lives in docs/. Run the test suite before changes.\n"
        "See LICENSE for terms and cite this repository using citation metadata.\n",
    )
    _write(repo, "LICENSE", "Apache License 2.0\n\nCopyright (c) 2026 Example\n")
    _write(
        repo,
        "CITATION.cff",
        "cff-version: 1.2.0\n"
        'message: "Cite this repository."\n'
        'title: "demo"\n'
        "type: software\n"
        "authors:\n"
        '  - given-names: "Example"\n'
        '    family-names: "Author"\n'
        'repository-code: "https://github.com/docxology/demo"\n'
        "license: Apache-2.0\n"
        'version: "0.1.0"\n'
        'date-released: "2026-01-01"\n',
    )
    _write(
        repo,
        "CHANGELOG.md",
        "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n- Initial release.\n",
    )
    _write(
        repo,
        "AGENTS.md",
        "# Agent rules\n\n"
        "- Never commit secrets to tracked files.\n"
        "- Do not force-push shared branches or move tags.\n"
        "- Never hand-edit generated artifacts.\n",
    )
    _write(repo, "CONTRIBUTING.md", "# Contributing\n\nRun tests and open a pull request.\n")
    _write(
        repo,
        "pyproject.toml",
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'license = "Apache-2.0"\n'
        "\n"
        "[project.urls]\n"
        'Homepage = "https://github.com/docxology/demo"\n'
        'Repository = "https://github.com/docxology/demo"\n',
    )
    _write(
        repo,
        "uv.lock",
        "version = 1\n"
        "revision = 5\n"
        'requires-python = ">=3.11"\n'
        "\n"
        "[[package]]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'source = { virtual = "." }\n',
    )
    _write(repo, "src/demo/__init__.py", '"""Demo package."""\n\n__version__ = "0.1.0"\n')
    _write(repo, "codemeta.json", json.dumps({"name": "demo", "version": "0.1.0"}) + "\n")
    _write(repo, "compliance_profile.yaml", "visibility: public\n")
    _write(repo, "run.sh", "#!/usr/bin/env bash\nset -euo pipefail\necho checks\n")
    _write(
        repo,
        "docs/README.md",
        "# Documentation\n\n"
        "- [Documentation index](documentation-index.md)\n"
        "- [Repository standard](repository-standard.md)\n"
        "- [Verification](verification.md)\n"
        "- [API reference](api/README.md)\n"
        "- [Manuscript](manuscript/README.md)\n"
        "- [Getting started](guides/getting-started.md)\n",
    )
    _write(
        repo,
        "docs/documentation-index.md",
        "# Documentation index\n\n"
        "- [Front door](README.md)\n"
        "- [Repository standard](repository-standard.md)\n"
        "- [Verification](verification.md)\n"
        "- [API reference](api/README.md)\n"
        "- [Manuscript](manuscript/README.md)\n"
        "- [Testing guide](guides/testing.md)\n",
    )
    _write(
        repo,
        "docs/repository-standard.md",
        "# Repository standard\n\nThis repository follows the docxology standalone repository standard.\n",
    )
    _write(
        repo,
        "docs/verification.md",
        "# Verification\n\nRun `pytest -q` and the conformance audit to verify this repository.\n",
    )
    _write(
        repo,
        "docs/guides/getting-started.md",
        "# Getting started\n\nInstall the package and run the documented commands.\n",
    )
    _write(
        repo,
        "docs/guides/testing.md",
        "# Testing\n\nRun `pytest -q` and record the result in docs/verification.md.\n",
    )
    _write(
        repo,
        "docs/api/README.md",
        "# API reference\n\nThe public package exposes the demo module.\n"
        "See [the generated index](index.md); do not edit it by hand.\n",
    )
    _write(
        repo,
        "docs/api/index.md",
        "# API index\n\n## demo\n\n- `demo.__version__`: package version string.\n",
    )
    _write(
        repo, "docs/api/AGENTS.md", "# API docs agents\n\nRegenerate index.md from the package; never hand-edit it.\n"
    )
    _write(
        repo,
        "docs/manuscript/README.md",
        "# Manuscript\n\nSources live beside this README and render from config.yaml.\n",
    )
    _write(
        repo,
        "docs/manuscript/config.yaml",
        "paper:\n"
        '  title: "Demo Manuscript"\n'
        '  version: "0.1.0"\n'
        "manuscript_dir: docs/manuscript\n"
        "authors:\n"
        "  - name: Example Author\n"
        "publication:\n"
        "  release_status: unreleased\n"
        "files:\n"
        "  - 00_abstract.md\n",
    )
    _write(repo, "docs/manuscript/00_abstract.md", "# Abstract\n\nA short real abstract for the demo manuscript.\n")
    _write(
        repo, "docs/manuscript/references.bib", "@article{demo, title={Demo}, author={Author, Example}, year={2026}}\n"
    )
    _write(repo, "docs/manuscript/figures/README.md", "# Figures\n\nFigure registry for the demo manuscript.\n")
    _write(repo, "docs/releases/v0.1.0.md", "# v0.1.0\n\nInitial release notes and verification evidence.\n")
    _write(
        repo,
        "tests/test_demo.py",
        "def test_demo_version() -> None:\n    assert True\n",
    )
    _write(
        repo,
        ".github/workflows/ci.yml",
        "name: CI\n"
        "on: [push, pull_request]\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        f"      - uses: {PINNED_CHECKOUT}\n"
        f"      - uses: {PINNED_SETUP_PYTHON}\n"
        "      - run: uv sync --locked\n"
        "      - run: uv run pytest -q\n"
        "      - run: uv run python scripts/check_versioning.py\n"
        "      - run: uv run python scripts/render_manuscript.py --check\n",
    )
    return repo


__all__ = ["PINNED_CHECKOUT", "PINNED_SETUP_PYTHON", "make_conforming_repo"]
