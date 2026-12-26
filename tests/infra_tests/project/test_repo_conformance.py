"""Tests for infrastructure.project.repo_conformance (real temp repositories)."""

from __future__ import annotations

from pathlib import Path

from infrastructure.project.repo_conformance import check_repo_conformance, format_repo_conformance


def _passing_repo(root: Path) -> Path:
    files = {
        "README.md": "# Demo\n\nDocs under docs/, tests, license and citation.\n",
        "LICENSE": "Apache-2.0\n",
        "CONTRIBUTING.md": "Contribute with tests.\n",
        "AGENTS.md": "# Agents\n",
        "CITATION.cff": 'cff-version: 1.2.0\ntitle: Demo\nauthors:\n  - name: A\nlicense: Apache-2.0\nrepository-code: https://example.invalid/demo\nversion: 1.0.0\ndate-released: "2026-01-01"\n',
        "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-01-01\n\n- First.\n",
        "pyproject.toml": '[project]\nname = "demo"\nversion = "1.0.0"\n',
        "docs/README.md": "# Docs\n",
        "docs/AGENTS.md": "# docs agents\n",
        "docs/api/README.md": "# API\n",
        "docs/api/AGENTS.md": "# api agents\n",
        "docs/manuscript/README.md": "# Manuscript\n",
        "docs/manuscript/AGENTS.md": "# manuscript agents\n",
        "docs/manuscript/references.bib": "@misc{x, title={X}}\n",
        "docs/manuscript/config.yaml": 'paper:\n  title: "Demo"\n  version: "1.0.0"\nauthors:\n  - name: A\nfiles:\n  - "00_abstract.md"\n',
        "docs/manuscript/00_abstract.md": "# Abstract\n",
        "tests/test_demo.py": "def test_ok():\n    assert True\n",
        ".github/workflows/ci.yml": "name: CI\nsteps:\n  - run: pytest\n",
    }
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def _failed_ids(report: dict) -> set[str]:
    return {item["id"] for item in report["checks"] if item["status"] == "fail"}


def test_passing_public_repo(tmp_path: Path) -> None:
    report = check_repo_conformance(_passing_repo(tmp_path), "public")
    assert report["ok"] is True
    assert report["score"]["required_failed"] == 0
    assert "PASS" in format_repo_conformance(report)


def test_missing_docs_api_fails(tmp_path: Path) -> None:
    root = _passing_repo(tmp_path)
    (root / "docs" / "api" / "README.md").unlink()
    report = check_repo_conformance(root, "public")
    assert report["ok"] is False
    assert "files.docs/api/README.md" in _failed_ids(report)


def test_version_and_citation_mismatch_fails(tmp_path: Path) -> None:
    root = _passing_repo(tmp_path)
    citation = root / "CITATION.cff"
    citation.write_text(citation.read_text().replace("version: 1.0.0", "version: 0.9.0"), encoding="utf-8")
    report = check_repo_conformance(root)
    assert "citation.version" in _failed_ids(report)


def test_manuscript_at_root_instead_of_docs_fails(tmp_path: Path) -> None:
    root = _passing_repo(tmp_path)
    (root / "docs" / "manuscript" / "config.yaml").unlink()
    report = check_repo_conformance(root)
    failed = _failed_ids(report)
    assert "manuscript.config" in failed
    assert "manuscript.config.title" in failed


def test_private_repo_accepts_notice_instead_of_license(tmp_path: Path) -> None:
    root = _passing_repo(tmp_path)
    (root / "LICENSE").unlink()
    (root / "NOTICE.md").write_text("Private rights and attribution.\n", encoding="utf-8")
    report = check_repo_conformance(root, "private")
    assert report["ok"] is True


def test_missing_ci_test_invocation_fails(tmp_path: Path) -> None:
    root = _passing_repo(tmp_path)
    (root / ".github" / "workflows" / "ci.yml").write_text("name: CI\non: [push]\n", encoding="utf-8")
    report = check_repo_conformance(root)
    assert "ci.runs-tests" in _failed_ids(report)
