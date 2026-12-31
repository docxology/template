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


def test_nonstandard_license_url_in_public_citations(tmp_path: Path) -> None:
    repo = _planned_repo(tmp_path)
    citation = repo / "CITATION.cff"
    original = citation.read_text(encoding="utf-8")
    key = "license: Apache-2.0\n"
    assert original.count(key) == 1
    for scheme in ("https", "http", "ftp", "sftp"):
        field = f'license-url: "{scheme}://example.org/terms%20of%20use"\n'
        citation.write_text(original.replace(key, field), encoding="utf-8")
        assert audit_repo(repo, require_calver=True)["ok"], scheme

    for invalid in (
        "null",
        "[]",
        '"LICENSE"',
        '"file:///LICENSE"',
        '"https:///LICENSE"',
        '"https://example.org/bad path"',
        '"https://[broken"',
        '"https://example.org:invalid"',
        '"https://example.org/%GG"',
        '"https://example.org/terms"\nlicense: null',
    ):
        citation.write_text(original.replace(key, f"license-url: {invalid}\n"), encoding="utf-8")
        assert "versioning.citation.fields" in _failed(audit_repo(repo)), invalid

    # A license URL cannot waive a release date for an already published edition.
    published = original.replace(key, "license-url: https://example.org/terms\n") + "doi: 10.1000/123\n"
    citation.write_text(published, encoding="utf-8")
    assert "versioning.citation.fields" in _failed(audit_repo(repo))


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
        "date-released: 2026-02-29",
        'date-released: "2026-01-01"\nmalformed: [',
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
def test_mirror_rejects_unrelated_or_stale_publication_evidence(
    tmp_path: Path, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _published_repo(tmp_path)
    if change == "origin":
        trace = tmp_path / "origin-trace.jsonl"
        with monkeypatch.context() as env:
            env.setenv("GIT_TRACE2_EVENT", str(trace))
            assert audit_repo(repo, respect_mirror_publications=True)["ok"]
        events = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
        lookups = [
            item
            for item in events
            if item["event"] == "start" and item.get("argv", [])[-3:] == ["remote", "get-url", "origin"]
        ]
        assert len(lookups) == 1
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
    if change == "origin":
        # A configured URL can satisfy metadata but cannot grant a historical edition.
        profile = repo / "compliance_profile.yaml"
        profile.write_text("repository_url: https://github.com/docxology/template_demo\n", encoding="utf-8")
        assert _failed(audit_repo(repo, respect_mirror_publications=True)) == failures - {"versioning.repository-url"}
        _git(repo, "remote", "set-url", "origin", "https://github.com/docxology/template_demo")
        assert audit_repo(repo, respect_mirror_publications=True)["ok"]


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


def _index_citation_edition(repo: Path) -> None:
    """Bind these exact offline fixture bytes to both export and publication destination."""
    export = repo / ".template-export.json"
    data = json.loads(export.read_text(encoding="utf-8"))
    files = {
        name: hashlib.sha256((repo / name).read_bytes()).hexdigest()
        for name in ("CITATION.cff", "STANDALONE.md", "codemeta.json", ".zenodo.json")
    }
    data["files"] = files
    export.write_text(json.dumps(data), encoding="utf-8")
    files[export.name] = hashlib.sha256(export.read_bytes()).hexdigest()
    inventory = {
        "schema_version": "template-publication-tree/1",
        "destination": {"branch": "main", "repository": "https://github.com/docxology/" + data["exported_project"]},
        "files": {name: {"mode": 0o644, "sha256": digest} for name, digest in files.items()},
    }
    (repo / ".template-publication-tree.json").write_text(json.dumps(inventory), encoding="utf-8")


def _citation_repo(tmp_path: Path, project: str = "template_madlib") -> Path:
    repo = _published_repo(tmp_path)
    _git(repo, "remote", "set-url", "origin", "https://github.com/docxology/" + project)
    for name in (
        "pyproject.toml",
        "CITATION.cff",
        "docs/manuscript/config.yaml",
        "codemeta.json",
        ".template-export.json",
    ):
        path = repo / name
        path.write_text(path.read_text(encoding="utf-8").replace("template_demo", project), encoding="utf-8")
    citation = repo / "CITATION.cff"
    content = citation.read_text(encoding="utf-8").replace("2026.12.29.1", "0.2.0")
    citation.write_text(content + "doi: 10.5281/zenodo.123\n", encoding="utf-8")
    (repo / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [2026.12.29.1] (planned)\n", encoding="utf-8"
    )
    (repo / "STANDALONE.md").write_text(
        "<!-- BEGIN:PUBLICATION_INDEX -->\n"
        f"- Standalone repository: [docxology/{project}](https://github.com/docxology/{project})\n"
        "- Intended / published version: `0.3.0 pending; last published 0.2.0`\n"
        "- Stable concept DOI: [10.5281/zenodo.123](https://doi.org/10.5281/zenodo.123)\n"
        "- Latest deposited version DOI: [10.5281/zenodo.124](https://zenodo.org/records/124)\n"
        "<!-- END:PUBLICATION_INDEX -->\n",
        encoding="utf-8",
    )
    for name, metadata in (
        (
            "codemeta.json",
            {
                "name": "demo",
                "license": "https://spdx.org/licenses/Apache-2.0",
                "@type": "SoftwareSourceCode",
                "author": [{"familyName": "Author", "givenName": "Example"}],
            },
        ),
        (
            ".zenodo.json",
            {
                "title": "demo",
                "license": "Apache-2.0",
                "upload_type": "software",
                "creators": [{"name": "Author, Example"}],
            },
        ),
    ):
        path = repo / name
        data = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps({**data, **metadata}), encoding="utf-8")
    _index_citation_edition(repo)
    return repo


def test_citation_for_exact_exported_edition_requires_mirror_policy(tmp_path: Path) -> None:
    repo = _citation_repo(tmp_path)
    assert _failed(audit_repo(repo, require_calver=True)) == {
        "versioning.citation",
        "versioning.zenodo",
        "versioning.codemeta",
    }
    report = audit_repo(repo, require_calver=True, respect_mirror_publications=True)
    assert report["ok"], _failed(report)
    assert sum("exported DOI edition" in item["detail"] for item in report["checks"]) == 3
    assert audit_fleet(tmp_path, require_calver=True, respect_mirror_publications=True)["reports"][0]["ok"]


@pytest.mark.parametrize(
    ("name", "old", "new"),
    [
        ("CITATION.cff", "zenodo.123", "zenodo.124"),
        ("CITATION.cff", "docxology/template_madlib", "docxology/template_elsewhere"),
        ("CITATION.cff", 'version: "0.2.0"', 'version: "0.1.9"'),
        ("CITATION.cff", "2026-01-01", "2026-02-31"),
        ("CITATION.cff", 'date-released: "2026-01-01"\n', ""),
        ("CITATION.cff", "license: Apache-2.0\n", ""),
        ("CITATION.cff", "cff-version: 1.2.0", "cff-version: 0.0.0"),
        ("codemeta.json", "zenodo.123", "zenodo.222"),
        (".zenodo.json", "0.2.0", "0.2.1"),
        ("STANDALONE.md", "zenodo.123", "zenodo.125"),
        ("STANDALONE.md", "zenodo.124", "zenodo.125"),
        ("CHANGELOG.md", "(planned)", "- 2026-12-29"),
        ("docs/manuscript/config.yaml", "last_published_version: 0.2.0", "last_published_version: 0.1.0"),
        ("docs/manuscript/config.yaml", "unreleased", "published"),
        ("docs/manuscript/config.yaml", "124", "125"),
        ("docs/manuscript/config.yaml", "2026.12.29.1", "2026.11.21"),
    ],
)
def test_mixed_publication_rejected_even_with_matching_hashes(tmp_path: Path, name: str, old: str, new: str) -> None:
    repo = _citation_repo(tmp_path)
    path = repo / name
    content = path.read_text(encoding="utf-8")
    assert old in content
    path.write_text(content.replace(old, new), encoding="utf-8")
    _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    "change",
    ["unknown", "foreign", "no-export", "no-inventory", "wrong-inventory", "guide", "citation", "export", "zenodo"],
)
def test_historical_citation_requires_public_origin_and_local_export_records(tmp_path: Path, change: str) -> None:
    repo = _citation_repo(tmp_path, "template_unknown" if change == "unknown" else "template_madlib")
    inventory = repo / ".template-publication-tree.json"
    if change == "foreign":
        _git(repo, "remote", "set-url", "origin", "https://github.com/other/template_madlib")
    elif change == "no-export":
        (repo / ".template-export.json").unlink()
    elif change == "no-inventory":
        inventory.unlink()
    elif change == "wrong-inventory":
        data = json.loads(inventory.read_text(encoding="utf-8"))
        data["destination"]["repository"] = "https://github.com/docxology/template_other"
        inventory.write_text(json.dumps(data), encoding="utf-8")
    elif change != "unknown":
        filename = {
            "guide": "STANDALONE.md",
            "citation": "CITATION.cff",
            "export": ".template-export.json",
            "zenodo": ".zenodo.json",
        }[change]
        path = repo / filename
        path.write_bytes(path.read_bytes() + b"\n")
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


def test_regular_repository_still_needs_current_citation(tmp_path: Path) -> None:
    repo = _planned_repo(tmp_path)
    citation = repo / "CITATION.cff"
    text = citation.read_text(encoding="utf-8").replace("2026.12.29.1", "0.2.0")
    citation.write_text(text + 'date-released: "2026-01-01"\n', encoding="utf-8")
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    "change",
    [
        "missing-guide",
        "missing-zenodo",
        "malformed-code",
        "non-mapping",
        "bad-date",
        "schema",
        "stale-exported-hash",
        "duplicate-version-link",
        "unexpected-published-version",
    ],
)
def test_deposit_check_rejects_partial_or_ambiguous_records(tmp_path: Path, change: str) -> None:
    repo = _citation_repo(tmp_path)
    guide = repo / "STANDALONE.md"
    citation = repo / "CITATION.cff"
    if change == "missing-guide":
        guide.unlink()
    elif change == "missing-zenodo":
        (repo / ".zenodo.json").unlink()
    elif change in {"schema", "stale-exported-hash"}:
        export_path = repo / ".template-export.json"
        data = json.loads(export_path.read_text(encoding="utf-8"))
        if change == "schema":
            data["schema_version"] = 1
        else:
            data["files"]["CITATION.cff"] = "a" * 64
        export_path.write_text(json.dumps(data), encoding="utf-8")
        inventory = repo / ".template-publication-tree.json"
        records = json.loads(inventory.read_text(encoding="utf-8"))
        records["files"][export_path.name]["sha256"] = hashlib.sha256(export_path.read_bytes()).hexdigest()
        inventory.write_text(json.dumps(records), encoding="utf-8")
    else:
        if change == "malformed-code":
            (repo / "codemeta.json").write_text("{", encoding="utf-8")
        elif change == "non-mapping":
            citation.write_text("[]\n", encoding="utf-8")
        elif change == "bad-date":
            text = citation.read_text(encoding="utf-8").replace("2026-01-01", "20260101")
            citation.write_text(text, encoding="utf-8")
        else:
            line = "- Latest deposited version DOI: [10.5281/zenodo.125](https://zenodo.org/records/125)"
            text = guide.read_text(encoding="utf-8")
            if change == "duplicate-version-link":
                text = text.replace("<!-- END:", line + "\n<!-- END:")
            else:
                text = text.replace("last published 0.2.0", "last published 0.2.1")
            guide.write_text(text, encoding="utf-8")
        _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    ("path", "field", "value"),
    [
        ("codemeta.json", "datePublished", "2025-02-01"),
        ("codemeta.json", "@type", "Article"),
        ("codemeta.json", "author", []),
        ("codemeta.json", "author", [{"familyName": "Author", "givenName": "Example", "name": "Another Person"}]),
        ("codemeta.json", "author", [{"familyName": "Author", "givenName": "Example", "@type": "Organization"}]),
        ("codemeta.json", "author", [{"familyName": "Different", "givenName": "Example"}]),
        (".zenodo.json", "creators", None),
        (".zenodo.json", "creators", [6]),
        (".zenodo.json", "creators", [{"name": "Other, Example"}]),
        (".zenodo.json", "creators", [{"name": "Author, Example", "orcid": "0000-0000-0000-0001"}]),
        ("codemeta.json", "name", "A different project"),
        ("codemeta.json", "license", "https://spdx.org/licenses/MIT"),
        (".zenodo.json", "publication_date", "2026-01-02"),
        (".zenodo.json", "doi", "10.5281/zenodo.123"),
        (".zenodo.json", "upload_type", "publication"),
        (".zenodo.json", "title", "Another record"),
        (".zenodo.json", "license", "MIT"),
        (
            ".zenodo.json",
            "related_identifiers",
            [
                {"relation": "isVersionOf", "scheme": "doi", "identifier": "10.5281/zenodo.123"},
                {"relation": "isVersionOf", "scheme": "doi", "identifier": "10.5281/zenodo.125"},
            ],
        ),
        (".zenodo.json", "related_identifiers", ["bad entry"]),
    ],
)
def test_historical_citation_rejects_conflicting_sidecars(tmp_path: Path, path: str, field: str, value: object) -> None:
    repo = _citation_repo(tmp_path)
    target = repo / path
    data = json.loads(target.read_text(encoding="utf-8"))
    data[field] = value
    target.write_text(json.dumps(data), encoding="utf-8")
    _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        ("CITATION.cff", "2026-01-01", "2026-12-30"),
        ("CITATION.cff", '"2026-01-01"', "2026-02-29"),
        ("CITATION.cff", 'title: "demo"', "title: []"),
        ("CITATION.cff", 'family-names: "Author"', 'family-names: ""'),
        ("CITATION.cff", 'message: "Cite this repository."', 'message: ""'),
        ("CITATION.cff", "doi: 10.5281/zenodo.123", "doi: 10.5281/zenodo.125\ndoi: 10.5281/zenodo.123"),
        ("codemeta.json", '"version":', '"version":"0.1.0","version":'),
        ("STANDALONE.md", "0.3.0 pending", "not-a-version pending"),
        ("STANDALONE.md", "0.3.0 pending", "0.2.0 pending"),
        ("STANDALONE.md", "0.3.0 pending", "0.1.9 pending"),
        ("STANDALONE.md", "0.3.0 pending", "2026.12.28 pending"),
        ("STANDALONE.md", "0.3.0 pending", "2026.11.31 pending"),
        ("STANDALONE.md", "docxology/template_madlib", "other/template_madlib"),
        ("STANDALONE.md", "<!-- END:", "<!-- BEGIN:PUBLICATION_INDEX -->\n<!-- END:"),
        (
            "docs/manuscript/config.yaml",
            "github_repository:",
            "repository_url: https://github.com/other/repo\n  github_repository:",
        ),
    ],
)
def test_reindexed_malformed_publication_is_not_a_historical_citation(
    tmp_path: Path, path: str, before: str, after: str
) -> None:
    repo = _citation_repo(tmp_path)
    target = repo / path
    original = target.read_text(encoding="utf-8")
    assert before in original
    target.write_text(original.replace(before, after), encoding="utf-8")
    _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    ("edition", "released", "eligible"),
    [
        ("2026.12.29", "2026-12-29", True),
        ("2026.12.29.2", "2026-12-29", False),
        ("2026.02.29", "2026-02-28", False),
        ("2026.11.31", "2026-11-30", False),
        ("2026.01.03", "2026-01-02", False),
        ("2026.12.28", "2026-12-29", True),
        ("1.2.3", "2026-01-01", True),
        ("1.2.3.4", "2026-01-01", False),
    ],
)
def test_citation_release_must_precede_the_planned_calendar_position(
    tmp_path: Path,
    edition: str,
    released: str,
    eligible: bool,
) -> None:
    repo = _citation_repo(tmp_path)
    for name in ("docs/manuscript/config.yaml", "STANDALONE.md", "CITATION.cff", "codemeta.json", ".zenodo.json"):
        path = repo / name
        text = path.read_text(encoding="utf-8")
        text = text.replace("0.3.0 pending", "2026.12.29.1 pending")
        path.write_text(text.replace("0.2.0", edition).replace("2026-01-01", released), encoding="utf-8")
    _index_citation_edition(repo)
    report = audit_repo(repo, require_calver=True, respect_mirror_publications=True)
    assert ("versioning.citation" not in _failed(report)) is eligible
    assert report["ok"] is eligible


@pytest.mark.parametrize(
    ("edition", "pending", "eligible"),
    [
        ("0.1", "0.2.0", True),
        ("0.1", "0.1.1", True),
        ("0.10", "0.11.0", True),
        ("0.1", "2026.12.29.1", True),
        ("0.1", "0.1.0", False),
        ("0.10", "0.9.9", False),
        ("0.1", "0.2", False),
        ("0.1", "2026.12.28", False),
        ("0.01", "0.2.0", False),
        ("00.1", "0.2.0", False),
        ("2026.12", "2026.12.29.1", False),
    ],
)
def test_two_part_deposit_keeps_its_identity(tmp_path: Path, edition: str, pending: str, eligible: bool) -> None:
    repo = _citation_repo(tmp_path)
    config = repo / "docs/manuscript/config.yaml"
    data = yaml.safe_load(config.read_text(encoding="utf-8"))
    data["publication"]["last_published_version"] = edition
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    for name in ("STANDALONE.md", "CITATION.cff", "codemeta.json", ".zenodo.json"):
        path = repo / name
        text = path.read_text(encoding="utf-8").replace("0.2.0", edition)
        path.write_text(text.replace("0.3.0 pending", f"{pending} pending"), encoding="utf-8")
    _index_citation_edition(repo)
    report = audit_repo(repo, require_calver=True, respect_mirror_publications=True)
    assert ("versioning.citation" not in _failed(report)) is eligible
    assert report["ok"] is eligible
    if eligible:
        assert "versioning.citation" in _failed(audit_repo(repo, require_calver=True))
        for different in (float(edition), f"v{edition}", f"{edition}.0"):
            data["publication"]["last_published_version"] = different
            config.write_text(yaml.safe_dump(data), encoding="utf-8")
            assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


def test_exported_historical_citation_is_public_only(tmp_path: Path) -> None:
    repo = _citation_repo(tmp_path)
    report = audit_repo(repo, visibility="private", require_calver=True, respect_mirror_publications=True)
    assert "versioning.citation" in _failed(report)


@pytest.mark.parametrize(
    "credit, valid",
    [
        ({"name": "Demo Group"}, True),
        ({"name": "Demo Group", "@type": "Organization"}, True),
        ({"name": "Other Group"}, False),
        ({"name": "Demo Group", "givenName": "Example"}, False),
        ({"name": "Demo Group", "familyName": "Author"}, False),
        ({"name": "Demo Group", "@type": "Person"}, False),
    ],
)
def test_exported_group_credit_must_match(tmp_path: Path, credit: dict[str, str], valid: bool) -> None:
    repo = _citation_repo(tmp_path)
    for path, key in (("CITATION.cff", "authors"), ("codemeta.json", "author"), (".zenodo.json", "creators")):
        record = repo / path
        data = yaml.safe_load(record.read_text(encoding="utf-8"))
        data[key] = [credit if path == "codemeta.json" else {"name": "Demo Group"}]
        record.write_text(json.dumps(data), encoding="utf-8")
    _index_citation_edition(repo)
    assert audit_repo(repo, require_calver=True, respect_mirror_publications=True)["ok"] is valid


def test_offline_mirror_policy_only_establishes_internal_consistency(tmp_path: Path) -> None:
    """A second coherent synthetic record set does not require independent release evidence."""
    repo = _citation_repo(tmp_path)
    for name in ("docs/manuscript/config.yaml", "STANDALONE.md", "CITATION.cff", "codemeta.json", ".zenodo.json"):
        path = repo / name
        text = path.read_text(encoding="utf-8").replace("zenodo.123", "zenodo.323")
        text = text.replace("zenodo.124", "zenodo.324").replace("records/124", "records/324")
        path.write_text(text, encoding="utf-8")
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))
    _index_citation_edition(repo)
    assert audit_repo(repo, require_calver=True, respect_mirror_publications=True)["ok"]
    assert "versioning.citation" in _failed(audit_repo(repo, require_calver=True))


@pytest.mark.parametrize(
    "extra",
    [
        "identifiers: null",
        "identifiers: [{type: other, value: 10.5281/zenodo.333}]",
        "identifiers: [{type: other, value: 10.12345/other-edition}]",
        "identifiers: [invalid]",
        "identifiers: [{type: doi}]",
        "identifiers: [{type: DOI, value: 10.5281/zenodo.333}]",
        "identifiers: [{type: url, value: 'https://doi.org/10.5281/zenodo.333'}]",
        "identifiers: [{type: doi, value: 10.5281/zenodo.333, value: 10.5281/zenodo.123}]",
        "identifiers: &cycle [*cycle]",
    ],
)
def test_software_identifiers_must_belong_to_the_released_edition(tmp_path: Path, extra: str) -> None:
    repo = _citation_repo(tmp_path)
    with (repo / "CITATION.cff").open("a", encoding="utf-8") as stream:
        stream.write(extra + "\n")
    _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


def test_publication_identity_is_separate_from_references_and_render_defaults(tmp_path: Path) -> None:
    repo = _citation_repo(tmp_path)
    with (repo / "CITATION.cff").open("a", encoding="utf-8") as stream:
        stream.write(
            "identifiers:\n"
            "  - {type: doi, value: 10.5281/zenodo.123}\n"
            "  - {type: doi, value: 10.5281/zenodo.124}\n"
            "  - {type: other, value: 10.5281/zenodo.124}\n"
            "  - {type: url, value: 'https://example.org/software'}\n"
            "  - {type: url, value: 'https://example.org/10.5281/zenodo.333'}\n"
            "references:\n  - {type: article, title: Prior, doi: 10.0000/unrelated}\n"
            "preferred-citation:\n  type: article\n  doi: 10.0000/paper\n"
        )
    with (repo / "docs/manuscript/config.yaml").open("a", encoding="utf-8") as stream:
        stream.write("layout: &layout {width: 6}\nfigure: {<<: *layout, width: 7}\n")
    _index_citation_edition(repo)
    assert audit_repo(repo, require_calver=True, respect_mirror_publications=True)["ok"]


@pytest.mark.parametrize("extra", ['family-names: "Other"', "<<: {family-names: Other}", 'name: "Other Group"'])
def test_ambiguous_creator_cannot_qualify_a_citation(tmp_path: Path, extra: str) -> None:
    repo = _citation_repo(tmp_path)
    path = repo / "CITATION.cff"
    text = path.read_text(encoding="utf-8")
    edited = text.replace('family-names: "Author"', extra + '\n    family-names: "Author"')
    assert text != edited
    path.write_text(edited, encoding="utf-8")
    _index_citation_edition(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, respect_mirror_publications=True))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("publication:", "publication: {release_status: published}\npublication:"),
        ("publication:", "publication:\n  <<: {release_status: published}"),
        ("publication:", "publication:\n  release_status: published"),
        ("publication:", "publication:\n  issued: 2026-02-29"),
        ("publication:", "publication: &pub\n  circular: *pub"),
        ("paper:", "paper:\n  version: 0.1.0"),
    ],
)
def test_invalid_publication_yaml_fails_the_audit_without_stopping_the_fleet(
    tmp_path: Path, old: str, new: str
) -> None:
    repo = _citation_repo(tmp_path)
    path = repo / "docs/manuscript/config.yaml"
    data = path.read_text(encoding="utf-8")
    assert old in data
    path.write_text(data.replace(old, new), encoding="utf-8")
    report = audit_fleet(tmp_path, require_calver=True, respect_mirror_publications=True)["reports"][0]
    assert "manuscript.config-parse" in _failed(report)


@pytest.mark.parametrize("tag", ["!!timestamp pending", "!!bool 2026-12-31", "!!int ''"])
def test_invalid_citation_tag_preserves_later_fleet_results(tmp_path: Path, tag: str) -> None:
    repo = _citation_repo(tmp_path)
    path = repo / "CITATION.cff"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"2026-01-01"', tag), encoding="utf-8")
    _index_citation_edition(repo)
    healthy = make_conforming_repo(tmp_path, "healthy")
    _git(healthy, "init", "-q")
    first, second = audit_fleet(tmp_path, respect_mirror_publications=True)["reports"]
    assert first["repo"] == repo.name
    assert "versioning.citation.fields" in _failed(first)
    assert second["repo"] == healthy.name and second["ok"]


@pytest.mark.parametrize("name", ["Example Author", "Author, Example"])
def test_exported_person_accepts_consistent_display_name(tmp_path: Path, name: str) -> None:
    repo = _citation_repo(tmp_path)
    path = repo / "codemeta.json"
    metadata = json.loads(path.read_text(encoding="utf-8"))
    metadata["author"][0].update({"@type": "Person", "name": name})
    path.write_text(json.dumps(metadata), encoding="utf-8")
    _index_citation_edition(repo)
    assert audit_repo(repo, respect_mirror_publications=True)["ok"]


@pytest.mark.parametrize("value", ["10.5281/zenodo.333", "https://doi.org/10.5281/zenodo.333"])
def test_pending_citation_cannot_disguise_a_software_doi(tmp_path: Path, value: str) -> None:
    repo = _planned_repo(tmp_path)
    with (repo / "CITATION.cff").open("a", encoding="utf-8") as stream:
        stream.write(f"identifiers: [{{type: other, value: '{value}'}}]\n")
    assert "versioning.citation.fields" in _failed(audit_repo(repo, require_calver=True))


def _history_fixture(
    root: Path, *, altered_resource: bool = False, revised_plan: bool = False, invalid: str = ""
) -> Path:
    """Build and adapt a real four-commit mirror while leaving the published records intact."""
    repo = _citation_repo(root)
    _git(repo, "config", "user.name", "Example Author")
    _git(repo, "config", "user.email", "example@example.org")

    def save(label: str) -> str:
        _git(repo, "add", "--all")
        _git(repo, "commit", "-q", "-m", label)
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True, timeout=15).strip()

    release = save("Published metadata")
    _git(repo, "tag", "v0.2.0")
    guide = repo / "STANDALONE.md"
    old = "[`manuscript/config.yaml`](manuscript/config.yaml)"
    new = "[`docs/manuscript/config.yaml`](docs/manuscript/config.yaml)"
    text = guide.read_text(encoding="utf-8").replace("<!-- END:", f"- Metadata source: {old}\n<!-- END:")
    guide.write_text(text, encoding="utf-8")
    _index_citation_edition(repo)
    resource = repo / "_template_resources" / "payload"
    resource.parent.mkdir()
    resource.write_bytes(b"v1")
    export = repo / ".template-export.json"
    owner = repo / ".template-publication-tree.json"
    data = json.loads(export.read_bytes())
    inventory = json.loads(owner.read_bytes())
    key = resource.relative_to(repo).as_posix()
    digest = hashlib.sha256(resource.read_bytes()).hexdigest()
    if invalid == "missing":
        (resource.parent / "unlisted").write_bytes(b"not declared")
    if invalid == "schema":
        data["schema_version"] = 2.0
    data["files"][key] = digest
    export.write_text(json.dumps(data), encoding="utf-8")
    inventory["files"][key] = {"mode": 0o644, "sha256": digest}
    inventory["files"][export.name]["sha256"] = hashlib.sha256(export.read_bytes()).hexdigest()
    owner.write_text(json.dumps(inventory), encoding="utf-8")
    if altered_resource:
        resource.write_bytes(b"changed")
    publisher = save("Export from upstream")
    del data["files"][key]
    del inventory["files"][key]
    if invalid != "retained":
        resource.unlink()
    data["schema_version"] = 2
    if invalid == "mode":
        inventory["files"]["CITATION.cff"]["mode"] = 420.0
    export.write_text(json.dumps(data), encoding="utf-8")
    owner.write_text(json.dumps(inventory), encoding="utf-8")
    projection = save("Install independently")
    text = text.replace(old, new)
    if revised_plan:
        text = text.replace("0.3.0 pending", "0.4.0 pending")
    guide.write_text(text + "\nLocal installation instructions.\n", encoding="utf-8")
    migrated = save("Move the manuscript guide")
    proof = {
        "schema_version": "template-publication-history/1",
        "release": release,
        "publisher": publisher,
        "projection": projection,
        "guide": migrated,
    }
    (repo / ".template-publication-history.json").write_text(json.dumps(proof), encoding="utf-8")
    save("Reference the reviewed history")
    return repo


def _citation_rejected(repo: Path) -> bool:
    report = audit_repo(repo, require_calver=True, respect_mirror_publications=True)
    return "versioning.citation" in _failed(report)


def test_history_projection_checks_tagged_and_generated_evidence(tmp_path: Path) -> None:
    repo = _history_fixture(tmp_path)
    assert not _citation_rejected(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, require_calver=True))
    for name in (".template-export.json", ".template-publication-tree.json", "STANDALONE.md", "CITATION.cff"):
        path = repo / name
        old = path.read_bytes()
        path.write_bytes(old + b"\n")
        assert _citation_rejected(repo), name
        path.write_bytes(old)
    proof = repo / ".template-publication-history.json"
    saved = proof.read_bytes()
    proof.unlink()
    assert _citation_rejected(repo)
    proof.write_bytes(saved)
    assert not _citation_rejected(repo)
    _git(repo, "tag", "-d", "v0.2.0")
    assert _citation_rejected(repo)
    _git(repo, "branch", "refs/tags/v0.2.0", json.loads(saved)["release"])
    assert _citation_rejected(repo)
    _git(repo, "tag", "-a", "v0.2.0", "-m", "Published", json.loads(saved)["release"])
    assert not _citation_rejected(repo)


@pytest.mark.parametrize("invalid", ["missing", "retained", "mode", "schema"])
def test_history_requires_exact_resources_and_integer_inventory(tmp_path: Path, invalid: str) -> None:
    assert _citation_rejected(_history_fixture(tmp_path, invalid=invalid))


@pytest.mark.parametrize("key", ["release", "publisher", "projection", "guide"])
def test_history_requires_all_declared_commits(tmp_path: Path, key: str) -> None:
    repo = _history_fixture(tmp_path)
    proof = repo / ".template-publication-history.json"
    data = json.loads(proof.read_bytes())
    data[key] = "f" * 40
    proof.write_text(json.dumps(data), encoding="utf-8")
    _git(repo, "add", proof.name)
    assert _citation_rejected(repo)


@pytest.mark.parametrize("bad_input", ["resource", "guide"])
def test_history_rejects_inconsistent_publisher_or_changed_plan(tmp_path: Path, bad_input: str) -> None:
    repo = _history_fixture(tmp_path, altered_resource=bad_input == "resource", revised_plan=bad_input == "guide")
    assert _citation_rejected(repo)


def _edition_fixture(tmp_path: Path, *, reindex: bool = False, tagged_extra: str = "") -> Path:
    """GitHub release, later metadata export and independently adapted installation."""
    repo = _citation_repo(tmp_path)
    _git(repo, "config", "user.name", "Example Author")
    _git(repo, "config", "user.email", "example@example.org")

    def save(label: str) -> str:
        _git(repo, "add", "--all")
        _git(repo, "commit", "-q", "-m", label)
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True, timeout=15).strip()

    citation = repo / "CITATION.cff"
    old = citation.read_text(encoding="utf-8")
    if tagged_extra:
        citation.write_text(old + tagged_extra + "\n", encoding="utf-8")
    released = save("Published edition")
    _git(repo, "tag", "v0.2.0")
    new = old.replace('date-released: "2026-01-01"', "date-released: '2026-01-10'")
    assert new != old
    citation.write_text(new, encoding="utf-8")
    code = repo / "codemeta.json"
    data = json.loads(code.read_bytes())
    code.write_text(json.dumps({**data, "dateModified": "2026-01-10"}), encoding="utf-8")
    guide = repo / "STANDALONE.md"
    marker = "[`manuscript/config.yaml`](manuscript/config.yaml)"
    initial = guide.read_text(encoding="utf-8").replace("<!-- END:", f"- Metadata source: {marker}\n<!-- END:")
    guide.write_text(initial, encoding="utf-8")
    _index_citation_edition(repo)
    publisher = save("Publisher export")
    guide.write_text(initial.replace("manuscript/config.yaml", "docs/manuscript/config.yaml"), encoding="utf-8")
    migrated = save("Move the manuscript")
    projection = publisher
    if reindex:
        citation.write_text(new.replace("0.2.0", "0.3.0"), encoding="utf-8")
        _index_citation_edition(repo)
        projection = save("Index the installed project")
    citation.write_text(new.replace("2026-01-10", "2026-01-01"), encoding="utf-8")
    url = "https://github.com/docxology/template_madlib/releases/tag/v0.2.0"
    evidence = {
        "schema_version": "template-release-evidence/1",
        "release": released,
        "publisher": publisher,
        "projection": projection,
        "guide": migrated,
        "github": {"html_url": url, "tag_name": "v0.2.0", "published_at": "2026-01-01T00:04:17Z"},
        "zenodo": {
            "doi": "10.5281/zenodo.124",
            "version": "0.2.0",
            "publication_date": "2026",
            "release": {"identifier": url, "relation": "isSupplementTo", "scheme": "url", "resource_type": "software"},
        },
    }
    (repo / ".template-release-evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
    save("Correct the software release date")
    return repo


@pytest.mark.parametrize(
    ("extra", "rejected"),
    [
        ("identifiers: [{type: doi, value: 10.5281/zenodo.124}]", False),
        ("references: [{type: article, doi: 10.5281/zenodo.333}]", False),
        ("identifiers: [{type: doi, value: 10.5281/zenodo.333}]", True),
        ("identifiers: [{type: url, value: 'https://doi.org/10.5281/zenodo.333'}]", True),
        ("identifiers: null", True),
    ],
)
def test_release_tag_checks_software_identifiers_separately(tmp_path: Path, extra: str, rejected: bool) -> None:
    repo = _edition_fixture(tmp_path, tagged_extra=extra)
    assert extra not in (repo / "CITATION.cff").read_text(encoding="utf-8")
    assert _citation_rejected(repo) is rejected


def _require_exact_release_tag(repo: Path) -> None:
    """An ordinary branch with a tag-shaped name cannot supply the missing release."""
    release = json.loads((repo / ".template-release-evidence.json").read_bytes())["release"]
    tag = "v0.2.0"
    _git(repo, "tag", "-d", tag)
    assert _citation_rejected(repo)
    _git(repo, "branch", f"refs/tags/{tag}", release)
    assert _citation_rejected(repo)
    _git(repo, "tag", "-a", tag, "-m", "Published edition", release)
    assert not _citation_rejected(repo)


@pytest.mark.parametrize("reindex", [False, True])
def test_reviewed_software_date_requires_unchanged_evidence(tmp_path: Path, reindex: bool) -> None:
    repo = _edition_fixture(tmp_path, reindex=reindex)
    assert not _citation_rejected(repo)
    assert "versioning.citation" in _failed(audit_repo(repo, require_calver=True))
    for name in (
        "CITATION.cff",
        "codemeta.json",
        ".zenodo.json",
        "STANDALONE.md",
        ".template-export.json",
        ".template-publication-tree.json",
    ):
        path = repo / name
        raw = path.read_bytes()
        path.write_bytes(raw + b"\n")
        assert _citation_rejected(repo), name
        path.write_bytes(raw)
    assert not _citation_rejected(repo)
    _require_exact_release_tag(repo)


def test_software_date_is_independent_of_deposit_year_and_tag(tmp_path: Path) -> None:
    repo = _edition_fixture(tmp_path)
    path = repo / ".template-release-evidence.json"
    raw = path.read_bytes()
    for section, key, value in [
        ("github", "published_at", "2026-01-10T00:04:17Z"),
        ("github", "html_url", "https://github.com/docxology/template_madlib/releases/tag/v0.3.0"),
        ("github", "tag_name", "v0.3.0"),
        ("zenodo", "publication_date", "2025"),
        ("zenodo", "doi", "10.5281/zenodo.123"),
        ("zenodo", "version", "0.3.0"),
        ("zenodo", "release", {}),
    ]:
        data = json.loads(raw)
        data[section][key] = value
        path.write_text(json.dumps(data), encoding="utf-8")
        _git(repo, "add", path.name)
        assert _citation_rejected(repo), key
    path.write_bytes(raw)
    _git(repo, "add", path.name)
    assert not _citation_rejected(repo)
    path.unlink()
    assert _citation_rejected(repo)


def test_reindexed_edition_requires_committed_inventory_and_evidence(tmp_path: Path) -> None:
    repo = _edition_fixture(tmp_path, reindex=True)
    evidence = repo / ".template-release-evidence.json"
    proof = json.loads(evidence.read_bytes())
    evidence.write_text(json.dumps({**proof, "installation": "reindexed"}), encoding="utf-8")
    _index_citation_edition(repo)
    manifest = repo / ".template-export.json"
    owner = repo / ".template-publication-tree.json"
    export = json.loads(manifest.read_bytes())
    inventory = json.loads(owner.read_bytes())
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    export["files"][evidence.name] = digest
    manifest.write_text(json.dumps(export), encoding="utf-8")
    inventory["files"][evidence.name] = {"mode": 0o644, "sha256": digest}
    inventory["files"][manifest.name]["sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    owner.write_text(json.dumps(inventory), encoding="utf-8")
    _git(repo, "add", "--all")
    assert _citation_rejected(repo)
    _git(repo, "commit", "-q", "-m", "Refresh the full installed inventory")
    assert not _citation_rejected(repo)
    _require_exact_release_tag(repo)
    original = evidence.read_bytes()
    evidence.unlink()
    assert _citation_rejected(repo)
    evidence.write_bytes(original + b" ")
    _git(repo, "add", evidence.name)
    assert _citation_rejected(repo)
