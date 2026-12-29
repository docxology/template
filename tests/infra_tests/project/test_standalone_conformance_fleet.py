"""End-to-end controls for explicit fleet policies, real Git indexes and mirror evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from infrastructure.project.standalone_conformance import audit_fleet, audit_repo
from infrastructure.project.standalone_conformance.metadata import is_valid_calver, tracked_markdown_files
from tests._support.standalone_repo import make_conforming_repo

CLI = Path(__file__).resolve().parents[3] / "scripts" / "audit" / "check_standalone_conformance.py"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True, timeout=30)


def _failed(report: dict) -> set[str]:
    return {check["id"] for check in report["checks"] if check["status"] == "fail"}


def test_one_inventory_per_audit_with_empty_and_changed_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = make_conforming_repo(tmp_path)
    _git(repo, "init", "-q")
    (repo / ".gitignore").write_text("dist/\n", encoding="utf-8")
    (repo / "guide.md").write_text(
        "[missing](missing.md)\n\nShipped bundles include `dist/absent.tar`.\n", encoding="utf-8"
    )
    assert tracked_markdown_files(repo) == []
    trace = tmp_path / "git-trace.jsonl"
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))
    assert audit_repo(repo)["ok"]
    _git(repo, "add", "--", "guide.md")
    assert {"links.relative", "docs.ignored-shipped-paths"} <= _failed(audit_repo(repo))
    (repo / "compliance_profile.yaml").write_text("links:\n  exclude: [guide.md]\n", encoding="utf-8")
    assert audit_repo(repo)["ok"]
    starts = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    inventories = [
        item
        for item in starts
        if item["event"] == "start" and item.get("argv", [])[-4:] == ["ls-files", "-z", "--", "*.md"]
    ]
    assert len(inventories) == 3


def test_fleet_accepts_only_a_real_dotgithub_checkout_among_hidden_directories(tmp_path: Path) -> None:
    github = make_conforming_repo(tmp_path, ".github")
    hidden = make_conforming_repo(tmp_path, ".other")
    _git(hidden, "init", "-q")
    assert audit_fleet(tmp_path)["repo_count"] == 0
    _git(github, "init", "-q")
    report = audit_fleet(tmp_path)
    assert [row["repo"] for row in report["reports"]] == [".github"]


@pytest.mark.parametrize(
    "value, valid",
    [
        ("2024.02.29", True),
        ("2026.12.29.2", True),
        ("2000.02.29.0", True),
        ("1900.02.29", False),
        ("2026.02.29", False),
        ("2026.2.03", False),
        ("2026.01.1", False),
        ("2026.00.12", False),
        ("2026.12.00", False),
        ("2026.12.29.rc1", False),
        ("2026.12.29.2.3", False),
        ("2026.12.29-rc1", False),
        ("1.2.3", False),
        (None, False),
    ],
)
def test_calver_checks_calendar_dates_and_optional_revision(value: str | None, valid: bool) -> None:
    assert is_valid_calver(value) is valid


def _calendar_repo(tmp_path: Path) -> Path:
    repo = make_conforming_repo(tmp_path)
    for name in (
        "pyproject.toml",
        "uv.lock",
        "src/demo/__init__.py",
        "CITATION.cff",
        "CHANGELOG.md",
        "codemeta.json",
        "docs/manuscript/config.yaml",
    ):
        path = repo / name
        path.write_text(path.read_text(encoding="utf-8").replace("0.1.0", "2026.12.29.1"), encoding="utf-8")
    return repo


def _planned_repo(tmp_path: Path) -> Path:
    repo = _calendar_repo(tmp_path)
    citation = repo / "CITATION.cff"
    text = citation.read_text(encoding="utf-8").replace('date-released: "2026-01-01"\n', "")
    citation.write_text(text, encoding="utf-8")
    (repo / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [2026.12.29.1] (planned)\n\n"
        "- Adopt CalVer.\n\n## [0.1.0] - 2026-01-01\n\n- Initial release.\n",
        encoding="utf-8",
    )
    return repo


@pytest.mark.parametrize(
    "example",
    [
        "<!-- notes -->",
        "<!--\n## [0.1.0]\n-->",
        "````markdown\n## [0.1.0]\n```\n````",
        "~~~\n## [2026.12.29.1] - 2026-12-29\n~~~",
    ],
)
def test_examples_before_a_planned_heading_do_not_count_as_releases(tmp_path: Path, example: str) -> None:
    repo = _planned_repo(tmp_path)
    changelog = repo / "CHANGELOG.md"
    changelog.write_text(example + "\n\n" + changelog.read_text(encoding="utf-8"), encoding="utf-8")
    assert audit_repo(repo, require_calver=True)["ok"]


def test_planned_calver_omits_only_the_unpublished_date(tmp_path: Path) -> None:
    repo = _planned_repo(tmp_path)
    citation = repo / "CITATION.cff"
    text = citation.read_text(encoding="utf-8") + "references:\n  - type: article\n    doi: 10.1000/123\n"
    citation.write_text(text, encoding="utf-8")
    for strict_calendar in (False, True):
        report = audit_repo(repo, require_calver=strict_calendar)
        assert report["ok"]
        check = next(item for item in report["checks"] if item["id"] == "versioning.citation.fields")
        assert check["status"] == "pass"
        assert "Planned CalVer 2026.12.29.1" in check["detail"]
    citation.write_text(text.replace("license: Apache-2.0\n", ""), encoding="utf-8")
    assert "versioning.citation.fields" in _failed(audit_repo(repo))


@pytest.mark.parametrize(
    "heading",
    [
        "## [2026.12.29.1] - 2026-12-29",
        "## [2026.12.29.1]",
        "## [2026.12.29] (planned)",
        "## [2026.12.29.1] (planned) - released",
        "## [2026.12.30] - 2026-12-30\n## [2026.12.29.1] (planned)",
        "## [2026.12.29.1] (planned)\n## [v2026.12.29.1] - 2026-12-29",
        "```markdown\n## [2026.12.29.1] (planned)\n```",
        "<!--\n## [2026.12.29.1] (planned)\n-->",
        "~~~markdown\n## [2026.12.29.1] (planned)",
        "## [2026.12.29.1] (planned)\n  ## [2026.12.29.1] - 2026-12-29",
        "## [Unreleased]",
    ],
)
def test_date_exception_needs_one_exact_planned_heading(tmp_path: Path, heading: str) -> None:
    repo = _planned_repo(tmp_path)
    (repo / "CHANGELOG.md").write_text(f"# Changelog\n\n{heading}\n", encoding="utf-8")
    assert "versioning.citation.fields" in _failed(audit_repo(repo))


@pytest.mark.parametrize("invalid", ["1.2.3", "2026.02.29"])
def test_planned_heading_does_not_exempt_non_calendar_versions(tmp_path: Path, invalid: str) -> None:
    repo = _planned_repo(tmp_path)
    for name in ("pyproject.toml", "CHANGELOG.md", "CITATION.cff", "docs/manuscript/config.yaml"):
        path = repo / name
        path.write_text(path.read_text(encoding="utf-8").replace("2026.12.29.1", invalid), encoding="utf-8")
    assert "versioning.citation.fields" in _failed(audit_repo(repo))


@pytest.mark.parametrize(
    "extra",
    [
        "doi: 10.1000/123",
        "identifiers:\n  - type: doi\n    value: 10.1000/123",
        "date-released: null",
        "malformed: [",
    ],
)
def test_planned_citation_rejects_release_claims_and_invalid_yaml(tmp_path: Path, extra: str) -> None:
    repo = _planned_repo(tmp_path)
    with (repo / "CITATION.cff").open("a", encoding="utf-8") as stream:
        stream.write(extra + "\n")
    assert "versioning.citation.fields" in _failed(audit_repo(repo))


@pytest.mark.parametrize(
    "claim",
    [
        {"release_status": "published"},
        {"doi": "10.1000/123"},
        {"version_doi": "10.1000/123"},
        {"last_published_version": "v2026.12.29.1"},
        {"intended_version": "2026.12.29.2"},
    ],
)
def test_planned_citation_rejects_conflicting_publication(tmp_path: Path, claim: dict[str, str]) -> None:
    repo = _planned_repo(tmp_path)
    config = repo / "docs/manuscript/config.yaml"
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["publication"].update(claim)
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert "versioning.citation.fields" in _failed(audit_repo(repo, respect_mirror_publications=True))


def test_calendar_policy_is_opt_in_for_both_cli_scopes(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    assert audit_repo(repo)["ok"]
    for option, target in (("--repo", repo), ("--fleet", tmp_path)):
        outcome = subprocess.run(
            [sys.executable, str(CLI), option, str(target), "--require-calver", "--json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert outcome.returncode == 1, outcome.stderr
        result = json.loads(outcome.stdout)
        report = result if option == "--repo" else result["reports"][0]
        assert _failed(report) == {"versioning.calver"}


def test_calver_checks_all_python_packages_and_present_metadata(tmp_path: Path) -> None:
    repo = _calendar_repo(tmp_path)
    assert audit_repo(repo, require_calver=True)["ok"]
    package = repo / "src/second"
    package.mkdir()
    (package / "__init__.py").write_text('__version__ = "2026.01.10"\n', encoding="utf-8")
    (repo / ".zenodo.json").write_text("{}\n", encoding="utf-8")
    assert audit_repo(repo)["ok"]
    config = repo / "docs/manuscript/config.yaml"
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["publication"]["intended_version"] = "2026.12.30"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert _failed(audit_repo(repo, require_calver=True)) == {
        "versioning.package",
        "versioning.zenodo",
        "versioning.intended",
    }


def _published_repo(tmp_path: Path) -> Path:
    repo = _calendar_repo(tmp_path)
    _git(repo, "init", "-q")
    url = "https://github.com/docxology/template_demo"
    _git(repo, "remote", "add", "origin", url)
    for name in ("pyproject.toml", "CITATION.cff"):
        path = repo / name
        path.write_text(path.read_text(encoding="utf-8").replace("docxology/demo", "docxology/template_demo"))
    config = repo / "docs/manuscript/config.yaml"
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    doi = "10.5281/zenodo.123"
    data["publication"].update(
        intended_version="2026.12.29.1",
        last_published_version="0.2.0",
        github_repository="docxology/template_demo",
        doi=doi,
        version_doi="10.5281/zenodo.124",
        version_record="https://zenodo.org/records/124",
    )
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    files = {}
    for name, metadata in (
        ("codemeta.json", {"identifier": doi, "codeRepository": url}),
        (".zenodo.json", {"related_identifiers": [{"scheme": "doi", "relation": "isVersionOf", "identifier": doi}]}),
    ):
        payload = json.dumps({"version": "0.2.0", **metadata}).encode()
        (repo / name).write_bytes(payload)
        files[name] = hashlib.sha256(payload).hexdigest()
    export = {
        "schema_version": 2,
        "source_commit": "a" * 40,
        "source_project": "templates/template_demo",
        "exported_project": "template_demo",
        "files": files,
    }
    (repo / ".template-export.json").write_text(json.dumps(export), encoding="utf-8")
    return repo


def test_exported_published_sidecars_require_opt_in_and_exact_bytes(tmp_path: Path) -> None:
    repo = _published_repo(tmp_path)
    assert _failed(audit_repo(repo)) == {"versioning.codemeta", "versioning.zenodo"}
    report = audit_repo(repo, respect_mirror_publications=True, require_calver=True)
    assert report["ok"], _failed(report)
    assert sum("exported DOI edition" in item["detail"] for item in report["checks"]) == 2
    sidecar = repo / ".zenodo.json"
    sidecar.write_bytes(sidecar.read_bytes() + b"\n")
    citation = repo / "CITATION.cff"
    citation.write_text(citation.read_text(encoding="utf-8").replace("2026.12.29.1", "0.2.0"), encoding="utf-8")
    report = audit_repo(repo, respect_mirror_publications=True, require_calver=True)
    assert _failed(report) == {"versioning.zenodo", "versioning.citation"}


@pytest.mark.parametrize("change", ["origin", "doi", "edition", "intended", "status", "record", "source"])
def test_mirror_rejects_unrelated_or_stale_publication_evidence(tmp_path: Path, change: str) -> None:
    repo = _published_repo(tmp_path)
    if change == "origin":
        _git(repo, "remote", "set-url", "origin", "https://github.com/other/template_demo")
    elif change == "source":
        export = repo / ".template-export.json"
        payload = json.loads(export.read_text(encoding="utf-8"))
        payload["source_project"] = "templates/template_elsewhere"
        export.write_text(json.dumps(payload), encoding="utf-8")
    else:
        config = repo / "docs/manuscript/config.yaml"
        data = yaml.safe_load(config.read_text(encoding="utf-8"))
        key, value = {
            "doi": ("doi", "10.5281/zenodo.125"),
            "edition": ("last_published_version", "0.1.0"),
            "intended": ("intended_version", "1.2.3"),
            "status": ("release_status", "published"),
            "record": ("version_record", "https://zenodo.org/records/123"),
        }[change]
        data["publication"][key] = value
        config.write_text(yaml.safe_dump(data), encoding="utf-8")
    report = audit_fleet(tmp_path, respect_mirror_publications=True)["reports"][0]
    failures = {"versioning.codemeta", "versioning.zenodo"}
    if change == "origin":
        failures.add("versioning.repository-url")
    assert _failed(report) == failures


def test_standalone_source_tree_does_not_borrow_a_parent_git_index(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    nested = tmp_path / "standalone"
    nested.mkdir()
    guide = nested / "README.md"
    guide.write_text("# Standalone project", encoding="utf-8")
    assert tracked_markdown_files(nested) == [guide]


def test_github_substring_is_not_a_github_hostname(tmp_path: Path) -> None:
    repo = _published_repo(tmp_path)
    _git(repo, "remote", "set-url", "origin", "https://notgithub.com/docxology/template_demo")
    report = audit_repo(repo, respect_mirror_publications=True)
    assert {"versioning.codemeta", "versioning.zenodo"} <= _failed(report)
