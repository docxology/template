"""Tests for repository metadata, lockfile, rendering, and shipped-path checks (real files)."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

from infrastructure.project.standalone_conformance import audit_repo
from tests._support.standalone_repo import make_conforming_repo

AS_OF = date(2026, 12, 25)
REPOSITORY_URL = "https://github.com/docxology/demo"
NEW_CHECK_IDS = (
    "versioning.pyproject-metadata",
    "versioning.repository-url",
    "versioning.uv-lock",
    "manuscript.render-formats",
    "docs.ignored-shipped-paths",
)


def _check(report: dict, check_id: str) -> dict:
    return next(item for item in report["checks"] if item["id"] == check_id)


def _checks_with_id(report: dict, check_id: str) -> list[dict]:
    return [item for item in report["checks"] if item["id"] == check_id]


def _write_profile(repo: Path, extra: str = "") -> None:
    (repo / "compliance_profile.yaml").write_text(
        f'visibility: public\nrepository_url: "{REPOSITORY_URL}"\n{extra}',
        encoding="utf-8",
    )


def test_conforming_repo_repository_checks_pass_or_skip_cleanly(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    report = audit_repo(repo, as_of=AS_OF)
    assert report["ok"], [item for item in report["checks"] if item["status"] == "fail"]
    assert report["strict_ok"], [item for item in report["checks"] if item["status"] == "warn"]
    expected_status = {
        "versioning.pyproject-metadata": "pass",
        "versioning.repository-url": "pass",
        "versioning.uv-lock": "pass" if shutil.which("uv") else "skip",
        "manuscript.render-formats": "pass",
        "docs.ignored-shipped-paths": "pass",
    }
    for check_id, status in expected_status.items():
        assert len(_checks_with_id(report, check_id)) == 1
        item = _check(report, check_id)
        assert item["status"] == status, item
    found_new_ids = [item["id"] for item in report["checks"] if item["id"] in expected_status]
    assert found_new_ids == list(NEW_CHECK_IDS)


def test_pyproject_metadata_skips_for_missing_invalid_or_projectless_manifest(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    pyproject = repo / "pyproject.toml"
    pyproject.unlink()
    report = audit_repo(repo, as_of=AS_OF)
    meta = _check(report, "versioning.pyproject-metadata")
    assert meta["status"] == "skip"
    assert meta["level"] == "recommended"
    assert "pyproject.toml" in meta["detail"]
    assert _check(report, "versioning.uv-lock")["status"] == "skip"

    pyproject.write_text("[project\nname = 'demo'\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "versioning.pyproject-metadata")["status"] == "skip"
    assert _check(report, "versioning.uv-lock")["status"] == "skip"

    pyproject.write_text('[tool.demo]\nname = "demo"\n', encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    meta = _check(report, "versioning.pyproject-metadata")
    assert meta["status"] == "skip"
    assert "no [project]" in meta["detail"]
    assert _check(report, "versioning.uv-lock")["status"] == "skip"


def test_pyproject_metadata_reports_missing_items_and_accepts_license_forms(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    pyproject = repo / "pyproject.toml"
    pyproject.write_text('[project]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    meta = _check(report, "versioning.pyproject-metadata")
    assert meta["status"] == "warn"
    assert "license" in meta["detail"] and "project.urls" in meta["detail"]

    pyproject.write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'license = { file = "LICENSE-MISSING" }\n'
        "\n"
        "[project.urls]\n"
        'Homepage = "ftp://example.com"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    meta = _check(report, "versioning.pyproject-metadata")
    assert meta["status"] == "warn"
    assert "LICENSE-MISSING" in meta["detail"]
    assert "project.urls" in meta["detail"]

    pyproject.write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'license = { text = "Apache-2.0" }\n'
        "\n"
        "[project.urls]\n"
        'Homepage = "https://github.com/docxology/demo"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "versioning.pyproject-metadata")["status"] == "pass"

    pyproject.write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'license = { file = "LICENSE" }\n'
        "\n"
        "[project.urls]\n"
        'Source = "http://example.com/demo"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "versioning.pyproject-metadata")["status"] == "pass"


def test_repository_url_skips_when_expected_slug_is_unknown(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "compliance_profile.yaml").write_text(
        'visibility: public\nrepository_url: "https://gitlab.com/docxology/demo"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "versioning.repository-url")
    assert item["status"] == "skip"
    assert item["level"] == "required"


def test_repository_url_matches_and_ignores_homepage_and_upstream_urls(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    pyproject = repo / "pyproject.toml"
    pyproject.write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'license = "Apache-2.0"\n'
        "\n"
        "[project.urls]\n"
        'Homepage = "https://github.com/other/homepage"\n'
        f'Repository = "{REPOSITORY_URL}"\n'
        'Upstream = "https://github.com/other/upstream"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "versioning.repository-url")
    assert item["status"] == "pass", item
    assert "docxology/demo" in item["detail"]

    pyproject.write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'license = "Apache-2.0"\n'
        "\n"
        "[project.urls]\n"
        f'Repository = "{REPOSITORY_URL}"\n'
        'source = "https://github.com/other/source"\n'
        'Upstream = "https://github.com/other/upstream"\n',
        encoding="utf-8",
    )
    citation = repo / "CITATION.cff"
    citation.write_text(
        citation.read_text(encoding="utf-8").replace(
            'repository-code: "https://github.com/docxology/demo"',
            'repository-code: "https://github.com/other/citation"',
        ),
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "versioning.repository-url")
    assert item["status"] == "fail"
    assert "CITATION.cff" in item["detail"] and "other/citation" in item["detail"]
    assert "pyproject.toml" in item["detail"] and "other/source" in item["detail"]
    assert "Upstream" not in item["detail"]
    assert "other/upstream" not in item["detail"]


def test_repository_url_passes_when_no_comparable_urls_exist(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    citation = repo / "CITATION.cff"
    citation.write_text(
        citation.read_text(encoding="utf-8").replace('repository-code: "https://github.com/docxology/demo"\n', ""),
        encoding="utf-8",
    )
    (repo / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.11"\n'
        'license = "Apache-2.0"\n'
        "\n"
        "[project.urls]\n"
        'Homepage = "https://github.com/other/homepage"\n'
        'Upstream = "https://github.com/other/upstream"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "versioning.repository-url")
    assert item["status"] == "pass", item
    assert "no comparable" in item["detail"]


def test_uv_lock_missing_warns_and_existing_lock_verifies_or_skips_without_uv(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    lock_path = repo / "uv.lock"
    lock_text = lock_path.read_text(encoding="utf-8")
    lock_path.unlink()
    report = audit_repo(repo, as_of=AS_OF)
    missing = _check(report, "versioning.uv-lock")
    assert missing["status"] == "warn"
    assert missing["level"] == "recommended"
    assert missing["detail"] == "uv.lock missing for pyproject.toml"

    lock_path.write_text(lock_text, encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    existing = _check(report, "versioning.uv-lock")
    if shutil.which("uv") is None:
        assert existing["status"] == "skip"
        assert "uv" in existing["detail"]
        return
    assert existing["status"] == "pass", existing

    pyproject = repo / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8").replace(
            'license = "Apache-2.0"\n',
            'license = "Apache-2.0"\ndependencies = ["typing-extensions>=4"]\n',
        ),
        encoding="utf-8",
    )
    stale_report = audit_repo(repo, as_of=AS_OF)
    stale = _check(stale_report, "versioning.uv-lock")
    assert stale["status"] == "warn"
    assert "uv lock" in stale["detail"]


def test_manuscript_render_formats_all_false_fails_and_enabled_passes(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    config = repo / "docs/manuscript/config.yaml"
    base = config.read_text(encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "manuscript.render-formats")["status"] == "pass"

    config.write_text(base + "render:\n  formats:\n    pdf: false\n    html: null\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "manuscript.render-formats")
    assert item["status"] == "fail"
    assert item["level"] == "required"
    assert "pdf" in item["detail"] and "html" in item["detail"]

    config.write_text(base + "render:\n  formats:\n    pdf: true\n    html: false\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "manuscript.render-formats")["status"] == "pass"

    config.write_text(base + "render:\n  formats: {}\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "manuscript.render-formats")["status"] == "pass"

    config.write_text("render: [unterminated\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "manuscript.config-parse")["status"] == "fail"
    assert _check(report, "manuscript.render-formats")["status"] == "pass"


def test_ignored_shipped_paths_flags_gitignored_claims_and_allows_benign_narratives(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".gitignore").write_text(
        "# local artifacts\ndist/\nbuild/\noutput/\n*.log\n!keep.log\n",
        encoding="utf-8",
    )
    benign = repo / "docs/generated-output.md"
    benign.write_text(
        "# Generated output\n\n"
        "The pipeline writes `output/report.pdf` and `dist/bundle.tar.gz`.\n"
        "Generated artifacts under `output/` are never committed or tracked in Git.\n"
        "Do not ship `dist/app.tar.gz` from local builds.\n"
        "Generated artifacts under `output/` are ignored; commit only source files.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "docs.ignored-shipped-paths")["status"] == "pass"

    release = repo / "docs/release.md"
    release.write_text(
        "# Release\n\n"
        "Release artifacts ship `dist/app.tar.gz` with every tag.\n"
        "The release bundles `./build/` for local use.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "fail"
    assert item["level"] == "required"
    assert "docs/release.md:3" in item["detail"]
    assert "dist/app.tar.gz" in item["detail"]
    assert "docs/release.md:4 claims ignored path build" in item["detail"]


def test_ignored_shipped_paths_ignores_distant_or_unrelated_claims_and_flags_direct_shipping(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".gitignore").write_text(
        "# local artifacts\ndist/\noutput/\noutput/manuscript/\noutput/reports/\ncache/wfz-release/\n",
        encoding="utf-8",
    )
    narrative = repo / "docs/real-world-notes.md"
    narrative.write_text(
        "# Notes\n\n"
        "Static claims in Blakean_Federalism come from tracked facts, and the renderer rebuilds "
        "`output/manuscript/` deterministically.\n"
        "The bond-cli notes summarize committed source files, with generated reports under "
        "`output/reports/`.\n"
        "ant_stack keeps the retained `cache/wfz-release/bundle.json` reference before this change "
        "was committed here.\n"
        "bond-spectre regenerates `output/manuscript/paper.pdf` then refreshes the tracked hydrated path.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "docs.ignored-shipped-paths")["status"] == "pass"

    narrative.write_text(
        narrative.read_text(encoding="utf-8") + "\n"
        "This repository ships `output/manuscript/`.\n"
        "Release commits `dist/release.tar.gz`.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "fail"
    assert "docs/real-world-notes.md:8" in item["detail"]
    assert "output/manuscript" in item["detail"]
    assert "docs/real-world-notes.md:9 claims ignored path dist/release.tar.gz" in item["detail"]


def test_ignored_shipped_paths_ignores_git_refs_and_noun_commit_prose(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".gitignore").write_text(
        "/*\n!/README.md\n/Local/*\n",
        encoding="utf-8",
    )
    notes = repo / "docs/gitvault-notes.md"
    notes.write_text(
        "# GitVault notes\n\n"
        "The exporter keeps committed local `refs/heads/main` history.\n"
        "The original child branch commit under `Local/source-history/`. They remain local and uncommitted.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "docs.ignored-shipped-paths")["status"] == "pass"

    (repo / "docs/release.md").write_text(
        "# Release\n\nRelease commits `dist/release.tar.gz`.\nThis repository ships `output/manuscript/`.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "fail"
    assert "docs/release.md:3 claims ignored path dist/release.tar.gz" in item["detail"]
    assert "docs/release.md:4 claims ignored path output/manuscript" in item["detail"]


def test_ignored_shipped_paths_respects_gitignore_negation_and_token_filters(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".gitignore").write_text(
        "# artifacts\ndist/\n*.tar.gz\n!dist/keep.tar.gz\n",
        encoding="utf-8",
    )
    (repo / "docs/claims.md").write_text(
        "# Claims\n\n"
        "Release ships `dist/drop.tar.gz`.\n"
        "Release ships `dist/keep.tar.gz`.\n"
        "Release ships `docs/guide.md`.\n"
        "Release ships `https://github.com/docxology/demo/archive.tar.gz`.\n"
        "Release ships `/abs/path/archive.tar.gz`.\n"
        "Release ships `output/<name>.pdf`.\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "fail"
    assert "dist/drop.tar.gz" in item["detail"]
    for unflagged in ("keep.tar.gz", "docs/guide.md", "github.com", "/abs/path", "<name>"):
        assert unflagged not in item["detail"]


def test_ignored_shipped_paths_skips_excluded_docs_prefixes(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".gitignore").write_text("dist/\n", encoding="utf-8")
    generated = repo / "docs/_generated/notes.md"
    generated.parent.mkdir(parents=True, exist_ok=True)
    generated.write_text("# Notes\n\nShipped bundles live in `dist/app.tar.gz`.\n", encoding="utf-8")
    report = audit_repo(repo, as_of=AS_OF)
    assert _check(report, "docs.ignored-shipped-paths")["status"] == "pass"


def test_ignored_shipped_paths_uses_git_check_ignore_and_ls_files_when_git_present(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_profile(repo)
    subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True, capture_output=True, timeout=30)
    (repo / ".gitignore").write_text("dist/\n", encoding="utf-8")
    shipped = repo / "docs/shipped.md"
    shipped.write_text("# Shipped\n\nRelease artifacts ship `dist/app.tar.gz`.\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "--", ".gitignore", "docs/shipped.md"],
        cwd=repo,
        check=True,
        capture_output=True,
        timeout=30,
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "fail"
    assert "docs/shipped.md:3" in item["detail"]
    assert "dist/app.tar.gz" in item["detail"]

    artifact = repo / "dist/app.tar.gz"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text("binary\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "-f", "--", "dist/app.tar.gz"],
        cwd=repo,
        check=True,
        capture_output=True,
        timeout=30,
    )
    report = audit_repo(repo, as_of=AS_OF)
    item = _check(report, "docs.ignored-shipped-paths")
    assert item["status"] == "pass", item


def test_npm_calendar_version_is_an_explicit_exact_mapping(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    package = repo / "package.json"
    spec = "versioning:\n  scheme: calver\n  package_json_format: npm\n"

    def status(primary: str, version: object, profile: str = spec) -> str:
        _write_profile(repo, profile)
        (repo / "pyproject.toml").write_text(f'[project]\nname = "demo"\nversion = "{primary}"\n', encoding="utf-8")
        package.write_text(json.dumps({"version": version}), encoding="utf-8")
        report = audit_repo(repo, as_of=AS_OF, require_calver=True)
        return _check(report, "versioning.package-json")["status"]

    assert status("2027.01.02", "2027.1.2") == "pass"
    assert _check(audit_repo(repo, as_of=AS_OF), "versioning.package-json")["status"] == "pass"
    for invalid in ('{"version": "0.1.0", "version": "2027.1.2"}', "{", "[]", "null"):
        package.write_text(invalid, encoding="utf-8")
        assert _check(audit_repo(repo, as_of=AS_OF), "versioning.package-json")["status"] == "fail"
    assert status("2027.01.02", "2027.01.02", spec.replace("npm", "nmp")) == "fail"
    assert status("2027.01.02", "2027.01.02", spec.replace("calver", "semver")) == "fail"
    assert status("2024.02.29", "2024.2.29") == "pass"
    assert status("2026.12.31", "2026.12.31") == "pass"
    assert status("2027.01.02", "2027.1.2", "") == "fail"
    assert status("2027.01.02", "2027.01.02", "") == "pass"
    assert status("2027.01.02", "2027.1.2", spec.replace("calver", "semver")) == "fail"
    assert status("2027.02.29", "2027.2.29") == "fail"
    assert status("2027.01.02.1", "2027.1.2") == "fail"
    assert status("2027.01.02.1", "2027.01.02.1") == "fail"
    for bad in ("2027.01.02", "2027.1.3", "2027.1.2.1", "v2027.1.2", "2027.1.2+build", " 2027.1.2", 2027, None):
        assert status("2027.01.02", bad) == "fail"
    package.unlink()
    assert _check(audit_repo(repo, as_of=AS_OF), "versioning.package-json")["status"] == "fail"
    package.mkdir()
    assert _check(audit_repo(repo, as_of=AS_OF), "versioning.package-json")["status"] == "fail"


def test_npm_calendar_policy_rejects_ambiguous_inputs(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    spec = "versioning:\n  scheme: calver\n  package_json_format: npm\n"
    _write_profile(repo, spec)
    (repo / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "2027.01.02"\n', encoding="utf-8")
    package = repo / "package.json"
    for constant in ("NaN", "Infinity", "-Infinity", "0.125"):
        package.write_text('{"version":"2027.1.2","other":' + constant + "}", encoding="utf-8")
        report = audit_repo(repo, as_of=AS_OF, require_calver=True)
        expected = "pass" if constant == "0.125" else "fail"
        assert _check(report, "versioning.package-json")["status"] == expected
    for invalid in (
        "versioning: {scheme: semver}\n" + spec,
        spec.replace("scheme:", "scheme: semver\n  scheme:"),
        spec.replace("package_json_format:", "package_json_format: other\n  package_json_format:"),
        "policy: &base {scheme: semver}\n" + spec.replace("scheme:", "<<: *base\n  scheme:"),
        "policy: &base {package_json_format: other}\n" + spec.replace("scheme:", "<<: *base\n  scheme:"),
    ):
        _write_profile(repo, invalid)
        report = audit_repo(repo, as_of=AS_OF, require_calver=True)
        assert _check(report, "profile.valid")["status"] == "fail"
