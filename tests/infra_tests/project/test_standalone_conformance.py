"""Tests for standalone repository conformance audits (real files, no mocks)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from infrastructure.project.standalone_conformance import (
    FLEET_SCHEMA,
    PRIVATE_REQUIRED_FILES,
    PUBLIC_REQUIRED_FILES,
    SCHEMA,
    audit_fleet,
    audit_repo,
    default_profile,
    format_fleet_report,
    format_report,
    json_dump,
    load_profile,
    parse_as_of,
    write_stubs,
)
from infrastructure.project.standalone_conformance.links import check_markdown_file, find_link_issues, iter_links
from infrastructure.project.standalone_conformance.remote import (
    parse_github_slug,
    workflow_states_from_payload,
)
from tests._support.standalone_repo import PINNED_CHECKOUT, make_conforming_repo


def _check(report: dict, check_id: str) -> dict:
    return next(item for item in report["checks"] if item["id"] == check_id)


def _failed_ids(report: dict) -> set[str]:
    return {item["id"] for item in report["checks"] if item["status"] == "fail"}


def _warn_ids(report: dict) -> set[str]:
    return {item["id"] for item in report["checks"] if item["status"] == "warn"}


def test_conforming_repo_passes_required_and_strict(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [c for c in report["checks"] if c["status"] == "fail"]
    assert report["strict_ok"], [c for c in report["checks"] if c["status"] == "warn"]
    assert report["schema"] == SCHEMA
    assert report["visibility"] == "public"
    assert report["score"]["required_failed"] == 0
    assert report["checks"] == audit_repo(repo, as_of=date(2026, 12, 25))["checks"]
    assert json.loads(json_dump(report))["repo"] == "demo"
    formatted = format_report(report)
    assert "Required: **PASS**" in formatted
    assert "Visibility **public**" in formatted


def test_missing_required_file_fails_with_actionable_finding(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "LICENSE").unlink()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert not report["ok"]
    assert "files.required.LICENSE" in _failed_ids(report)
    assert "LICENSE" in _check(report, "files.required.LICENSE")["detail"]


def test_license_declared_in_notice_is_accepted(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "LICENSE").unlink()
    (repo / "NOTICE.md").write_text("# Notice\n\nLicensed under the Apache License, Version 2.0.\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [c for c in report["checks"] if c["status"] == "fail"]
    check = _check(report, "files.required.LICENSE")
    assert check["status"] == "pass"
    assert "NOTICE.md" in check["detail"]


def test_private_profile_skips_citation_requirement(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "CITATION.cff").unlink()
    (repo / "README.md").write_text(
        "# demo\n\nDocumentation lives in docs/. Run the test suite. See LICENSE.\n", encoding="utf-8"
    )
    assert "CITATION.cff" not in PRIVATE_REQUIRED_FILES
    assert "CITATION.cff" in PUBLIC_REQUIRED_FILES
    private_report = audit_repo(repo, visibility="private", as_of=date(2026, 12, 25))
    assert private_report["ok"], [c for c in private_report["checks"] if c["status"] == "fail"]
    assert private_report["visibility"] == "private"
    public_report = audit_repo(repo, visibility="public", as_of=date(2026, 12, 25))
    assert not public_report["ok"]
    assert "files.required.CITATION.cff" in _failed_ids(public_report)


def test_version_mismatches_fail_every_source(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "CITATION.cff").write_text(
        (repo / "CITATION.cff").read_text(encoding="utf-8").replace('version: "0.1.0"', 'version: "0.2.0"'),
        encoding="utf-8",
    )
    codemeta = json.loads((repo / "codemeta.json").read_text(encoding="utf-8"))
    codemeta["version"] = "0.3.0"
    (repo / "codemeta.json").write_text(json.dumps(codemeta), encoding="utf-8")
    config = (
        (repo / "docs/manuscript/config.yaml")
        .read_text(encoding="utf-8")
        .replace('version: "0.1.0"', 'version: "0.4.0"')
    )
    (repo / "docs/manuscript/config.yaml").write_text(config, encoding="utf-8")
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [0.5.0] - 2026-01-01\n", encoding="utf-8")
    (repo / "src/demo/__init__.py").write_text('__version__ = "0.6.0"\n', encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert {
        "versioning.citation",
        "versioning.codemeta",
        "versioning.manuscript",
        "versioning.changelog",
        "versioning.package",
    }.issubset(failed)
    assert "0.2.0" in _check(report, "versioning.citation")["detail"]


def test_citation_missing_fields_fail_for_public(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "CITATION.cff").write_text("cff-version: 1.2.0\ntitle: Demo\nauthors:\n  - name: A\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert "versioning.citation.fields" in failed
    detail = _check(report, "versioning.citation.fields")["detail"]
    for field in ("license", "repository-code", "version", "date-released"):
        assert field in detail


@pytest.mark.parametrize(
    ("status", "conflicts"),
    [
        ("Intended release: v0.1.0 — unreleased.", True),
        ("**Demo** · intended v0.1.0 (unreleased) · MIT", True),
        ("Intended release: v0.2.0 — unreleased.", False),
        ("Current release: v0.1.0.", False),
    ],
)
def test_public_citation_release_state(tmp_path: Path, status: str, conflicts: bool) -> None:
    repo = make_conforming_repo(tmp_path)
    readme = repo / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + f"\n\n{status}\n", encoding="utf-8")

    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert ("versioning.citation.release-state" in _failed_ids(report)) == conflicts


def test_changelog_and_format_version_rules(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n- No release yet.\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "versioning.changelog" in _failed_ids(report)
    (repo / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "not-a-version"\n', encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "versioning.format" in _failed_ids(report)


def test_optional_version_sources_detected(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "package.json").write_text(json.dumps({"name": "demo", "version": "0.2.0"}), encoding="utf-8")
    (repo / ".zenodo.json").write_text(json.dumps({"version": "0.3.0"}), encoding="utf-8")
    (repo / "VERSION").write_text("0.4.0\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert {"versioning.package-json", "versioning.zenodo", "versioning.version-file"}.issubset(failed)


def test_manuscript_schema_sources_placeholders_and_bibliography(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    config = 'paper:\n  title: ""\nauthors: []\nfiles:\n  - missing_section.md\n  - 00_abstract.md\n'
    (repo / "docs/manuscript/config.yaml").write_text(config, encoding="utf-8")
    (repo / "docs/manuscript/00_abstract.md").write_text(
        "# Abstract\n\nResult is {{RESULT_TOKEN}}.\n", encoding="utf-8"
    )
    (repo / "docs/manuscript/references.bib").write_text("not bibtex\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert {
        "manuscript.paper.title",
        "manuscript.paper.version",
        "manuscript.authors",
        "manuscript.sources",
        "manuscript.placeholders",
        "manuscript.bibliography",
    }.issubset(failed)
    assert "missing_section.md" in _check(report, "manuscript.sources")["detail"]
    assert "{{RESULT_TOKEN}}" in _check(report, "manuscript.placeholders")["detail"]
    warns = _warn_ids(report)
    assert {"manuscript.publication", "manuscript.publication.release-status", "manuscript.dir-field"}.issubset(warns)


def test_manuscript_source_escape_is_rejected(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    config = (
        (repo / "docs/manuscript/config.yaml")
        .read_text(encoding="utf-8")
        .replace("  - 00_abstract.md", "  - ../../README.md")
    )
    (repo / "docs/manuscript/config.yaml").write_text(config, encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "manuscript.sources" in _failed_ids(report)
    assert "escapes" in _check(report, "manuscript.sources")["detail"]


def test_manuscript_legacy_root_path_is_flagged(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    legacy = repo / "manuscript"
    legacy.mkdir()
    (legacy / "config.yaml").write_text("paper:\n  title: x\n", encoding="utf-8")
    import shutil

    shutil.rmtree(repo / "docs/manuscript")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert "manuscript.location" in failed
    assert "manuscript.path-convention" in failed
    assert "legacy root manuscript/" in _check(report, "manuscript.location")["detail"]


def test_manuscript_not_planned_requires_reason_and_skips(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    profile = 'visibility: public\nmanuscript:\n  not_planned: true\n  not_planned_reason: "Data-only repository"\n'
    (repo / "compliance_profile.yaml").write_text(profile, encoding="utf-8")
    (repo / "docs/README.md").write_text("# Documentation\n\nSee the repository standard and API.\n", encoding="utf-8")
    (repo / "docs/documentation-index.md").write_text("# Index\n\nSee the guides and API.\n", encoding="utf-8")
    for rel in ("docs/manuscript/README.md", "docs/manuscript/config.yaml", "docs/manuscript/references.bib"):
        (repo / rel).unlink()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [c for c in report["checks"] if c["status"] == "fail"]
    assert _check(report, "manuscript.scope")["status"] == "skip"
    (repo / "compliance_profile.yaml").write_text(
        "visibility: public\nmanuscript:\n  not_planned: true\n", encoding="utf-8"
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "manuscript.not-planned" in _failed_ids(report)


def test_api_placeholder_and_recommended_artifacts(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/api/README.md").write_text("# API\n\nTODO\n", encoding="utf-8")
    (repo / "docs/api/index.md").unlink()
    (repo / "docs/api/AGENTS.md").unlink()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "api.placeholder" in _failed_ids(report)
    warns = _warn_ids(report)
    assert {"api.index", "api.agents"}.issubset(warns)
    assert not report["strict_ok"]


_API_PROSE = "# Reference\n\nRead a worksheet and return the selected rows in document order.\n\n"


@pytest.mark.parametrize(
    "example",
    [
        "Consult the [documentation backlog](../TODO.md).",
        "Consult [pending work](../TODO.md#api).",
        "Read [maintenance notes][work].\n\n[work]: ../TODO.md",
        "The syntax `<<TOKEN>>` identifies a field.",
        "Call `standardize_placeholders` to normalize a row.",
        "The `placeholder_overview` function lists input cells.",
        "Create `{{TOKEN}}` values for the manuscript.",
        "Hydrate `{{TOKEN}}` templates from generated JSON.",
        "The literal `{{TOKEN}}` denotes a field.",
        "Use synthetic placeholders for examples.",
        "Select any entry apart from the placeholder option.",
        "The mask is `1 << bit`, with bits numbered from zero.",
        "Get the high bit with `1 << (width - 1)`.",
        "Compute the masked result with `(x << 4) >> 2`.",
        "The `__placeholder_overview__` method takes a table.",
        "Read __standardize_placeholders__ before calling the renderer.",
        "```python\nmask = flags << 1\n```",
    ],
)
def test_api_marker_examples_are_documentation(tmp_path: Path, example: str) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/TODO.md").write_text("# API\n\nPending tasks.\n", encoding="utf-8")
    index = repo / "docs/api/index.md"
    index.write_text(_API_PROSE + example + "\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert _check(report, "api.placeholder")["status"] == "pass"
    assert _check(report, "api.index")["status"] == "pass"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "# API\n\nTiny.",
        "# A very long heading with no details, arguments or usage example",
        _API_PROSE + "ToDo: document the return type.",
        _API_PROSE + "[TODO](../TODO.md)",
        _API_PROSE + "TBD",
        _API_PROSE + "Placeholder",
        _API_PROSE + "Coming soon.",
        _API_PROSE + "Lorem ipsum",
        _API_PROSE + "To be written.",
        _API_PROSE + "![example](filename.png)",
        _API_PROSE + "Deterministic {{TOKEN}} generation.",
        _API_PROSE + "Result: `{{RESULT}}`",
        _API_PROSE + "Result: `{{TOKEN}}`",
        _API_PROSE + "Create `{{TOKEN}}` values, then fill in {{RESULT}}.",
        _API_PROSE + "Result: <<MISSING>>",
        _API_PROSE + "`value <<RESULT>>`",
        _API_PROSE + "`value <<session.user>>`",
        _API_PROSE + "`1 << (width - 1)`, followed by `left <<field>>`.",
        _API_PROSE + "`(x << 4) >> 2` and <<MISSING>>",
        _API_PROSE + "`value << FIRST NAME >>`",
        _API_PROSE + "Use `mask << bit` here. Result: <<VALUE>>.",
        _API_PROSE + "```text\n<<VALUE>>\n```",
        _API_PROSE + "Unfinished {{",
        _API_PROSE + "Unfinished <<",
        _API_PROSE + "`TODO` in a code span",
        _API_PROSE + '[notes](../TODO.md "TODO")',
        _API_PROSE + "```python\n# TODO: describe the shift\nmask = flags << 1\n```",
        _API_PROSE + "`standardize_placeholders` — TODO",
        _API_PROSE + "[pending work](../TODO.md) and TBD",
    ],
)
def test_api_marker_unfinished_pages_fail(tmp_path: Path, text: str) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/api/index.md").write_text(text, encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "api.placeholder" in _failed_ids(report)
    assert "api.index" in _warn_ids(report)


@pytest.mark.parametrize("page", ["README.md", "index.md"])
@pytest.mark.parametrize("marker", ["__TODO__", "_TBD_", "__Placeholder__", "__TODO: finish this__"])
def test_api_marker_emphasis_cannot_hide_stubs(tmp_path: Path, page: str, marker: str) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/api" / page).write_text(_API_PROSE + marker, encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "api.placeholder" in _failed_ids(report)
    assert ("api.index" in _warn_ids(report)) == (page == "index.md")


def test_tests_suite_alternate_layout_and_stray_files(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "tests/test_demo.py").write_text("", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "tests.suite" in _failed_ids(report)
    (repo / "scripts").mkdir()
    (repo / "scripts/test_demo.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "tests.suite" in _failed_ids(report)
    assert "stray tests" in _check(report, "tests.suite")["detail"]
    shutil_move = repo / "test"
    shutil_move.mkdir()
    (shutil_move / "demo.test.ts").write_text("test('x', () => {});\n", encoding="utf-8")
    for item in (repo / "tests").iterdir():
        item.unlink()
    (repo / "tests").rmdir()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [c for c in report["checks"] if c["status"] == "fail"]
    assert _check(report, "dirs.required.tests")["detail"] == "alternate test/ directory carries the suite"


def test_ci_workflow_rules_and_pins(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    workflows = repo / ".github/workflows"
    (workflows / "ci.yml").write_text(
        "name: CI\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - run: uv sync\n"
        "      - run: pytest -q\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"]
    assert "ci.pinned-actions" in _warn_ids(report)
    assert "ci.locked-uv" in _warn_ids(report)
    assert "ci.checks-manuscript" in _warn_ids(report)
    strict_report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert not strict_report["strict_ok"]


def test_ci_no_workflow_or_dependabot_only_fails(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    workflow = repo / ".github/workflows/ci.yml"
    workflow.unlink()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert {"ci.workflows", "ci.runs-tests"}.issubset(_failed_ids(report))
    workflow.write_text(
        "version: 2\nupdates:\n  - package-ecosystem: pip\n    directory: /\n    schedule:\n      interval: weekly\n",
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "ci.runs-tests" in _failed_ids(report)


def test_ci_local_only_requires_reason_and_skips(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / ".github/workflows/ci.yml").unlink()
    (repo / ".github/workflows").rmdir()
    (repo / ".github").rmdir()
    (repo / "compliance_profile.yaml").write_text(
        'visibility: public\nci:\n  local_only: true\n  local_only_reason: "Data-only repository"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [c for c in report["checks"] if c["status"] == "fail"]
    assert _check(report, "ci.local-only")["status"] == "pass"
    assert _check(report, "ci.workflows")["status"] == "skip"
    (repo / "compliance_profile.yaml").write_text("visibility: public\nci:\n  local_only: true\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    failed = _failed_ids(report)
    assert "ci.local-only" in failed
    assert "ci.workflows" in failed


def test_require_pinned_actions_can_be_required(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    workflow = (
        (repo / ".github/workflows/ci.yml").read_text(encoding="utf-8").replace(PINNED_CHECKOUT, "actions/checkout@v4")
    )
    (repo / ".github/workflows/ci.yml").write_text(workflow, encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"]
    assert "ci.pinned-actions" in _warn_ids(report)
    (repo / "compliance_profile.yaml").write_text(
        "visibility: public\nci:\n  require_pinned_actions: true\n", encoding="utf-8"
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "ci.pinned-actions" in _failed_ids(report)


def test_remote_workflow_state_helpers() -> None:
    assert parse_github_slug("git@github.com:docxology/demo.git") == "docxology/demo"
    assert parse_github_slug("https://github.com/docxology/demo") == "docxology/demo"
    assert parse_github_slug("https://example.com/docxology/demo") is None
    payload = {
        "workflows": [
            {"name": "CI", "path": ".github/workflows/ci.yml", "state": "active"},
            {"name": "Old", "path": ".github/workflows/old.yml", "state": "disabled_manually"},
        ]
    }
    states = workflow_states_from_payload(payload)
    assert states[".github/workflows/ci.yml"]["state"] == "active"
    assert states[".github/workflows/old.yml"]["state"] == "disabled_manually"
    assert workflow_states_from_payload([]) == {}


def test_markdown_links_keep_line_numbers_and_fence_state() -> None:
    lines = [
        "Prose without markup",
        "   ~~~text",
        "[hidden](one)",
        "```",
        "[still hidden](two)",
        " ~~~",
        "[label]`removed`(joined.md) and ![alt](plot.png)",
        "`[hidden](three)` [shown](last.md)",
        "\t```",
        "[hidden](four)",
        "```",
        "[final](done.md)",
    ]
    assert iter_links("\n".join(lines)) == [(7, "joined.md"), (7, "plot.png"), (8, "last.md"), (12, "done.md")]


def test_links_relative_absolute_escape_placeholder_and_generated(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    docs = repo / "docs"
    (docs / "broken.md").write_text(
        "# Broken\n\n"
        "[missing](missing.md)\n"
        "[root](/docs/README.md)\n"
        "[escape](../../outside.md)\n"
        "[placeholder](figures/filename.png)\n"
        "[generated](../output/figures/chart.png)\n"
        "`[inline](ignored-missing.md)`\n\n"
        "```markdown\n[fenced](also-ignored.md)\n```\n",
        encoding="utf-8",
    )
    issues = find_link_issues(repo)
    kinds = {(issue.target, issue.kind) for issue in issues}
    assert ("missing.md", "broken") in kinds
    assert ("/docs/README.md", "absolute") in kinds
    assert ("../../outside.md", "escape") in kinds
    assert ("figures/filename.png", "placeholder") in kinds
    assert ("../output/figures/chart.png", "generated") in kinds
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "links.relative" in _failed_ids(report)
    assert "links.generated" in _warn_ids(report)
    links_ignored = iter_links((docs / "broken.md").read_text(encoding="utf-8"))
    assert [raw for _, raw in links_ignored] == [
        "missing.md",
        "/docs/README.md",
        "../../outside.md",
        "figures/filename.png",
        "../output/figures/chart.png",
    ]


def test_link_check_accepts_existing_and_encoded_targets(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/with space.md").write_text("# Spaces\n\nReal file.\n", encoding="utf-8")
    (repo / "docs/good.md").write_text(
        "# Good\n\n[space](with%20space.md) [anchor](README.md#documentation) [web](https://example.com)\n",
        encoding="utf-8",
    )
    assert check_markdown_file(repo, repo / "docs/good.md") == []


def test_exemptions_apply_expire_and_validate(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "LICENSE").unlink()
    (repo / "compliance_profile.yaml").write_text(
        "visibility: public\n"
        "exemptions:\n"
        "  - id: files.required.LICENSE\n"
        '    reason: "License documented in NOTICE.md"\n'
        '    expires: "2027-01-01"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"]
    license_check = _check(report, "files.required.LICENSE")
    assert license_check["status"] == "skip"
    assert "License documented in NOTICE.md" in license_check["detail"]
    records = report["exemptions"]
    assert records[0]["status"] == "applied"
    expired = audit_repo(repo, as_of=date(2027, 1, 2))
    assert not expired["ok"]
    assert "files.required.LICENSE" in _failed_ids(expired)
    assert "exemptions.valid" in _failed_ids(expired)
    assert expired["exemptions"][0]["status"] == "expired"


def test_invalid_exemption_and_profile_errors_fail(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "compliance_profile.yaml").write_text(
        "visibility: public\nexemptions:\n  - id: files.required.LICENSE\n", encoding="utf-8"
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "exemptions.valid" in _failed_ids(report)
    assert report["exemptions"][0]["status"] == "invalid"
    (repo / "compliance_profile.yaml").write_text("visibility: [broken\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "profile.valid" in _failed_ids(report)
    (repo / "compliance_profile.yaml").write_text("visibility: public\nrequired_files: []\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert not any(item["id"].startswith("files.required.") for item in report["checks"])


def test_profile_loading_defaults_and_explicit_visibility(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    profile = load_profile(repo, visibility="private")
    assert profile["visibility"] == "private"
    assert "CITATION.cff" not in profile["required_files"]
    default = default_profile("private")
    assert "CITATION.cff" not in default["required_files"]
    assert default_profile("public")["required_files"] == list(PUBLIC_REQUIRED_FILES)
    explicit = tmp_path / "custom_profile.yaml"
    explicit.write_text("visibility: private\nrecommended_files: []\n", encoding="utf-8")
    loaded = load_profile(repo / "missing", profile_path=explicit)
    assert loaded["visibility"] == "private"
    assert loaded["recommended_files"] == []
    bad = audit_repo(repo, visibility="weird", as_of=date(2026, 12, 25))
    assert "profile.valid" in _failed_ids(bad)


def test_parse_as_of_and_local_path_hygiene(tmp_path: Path) -> None:
    assert parse_as_of("2026-12-25") == date(2026, 12, 25)
    assert parse_as_of(None) == date.today()
    with pytest.raises(ValueError):
        parse_as_of("25-12-2026")
    repo = make_conforming_repo(tmp_path)
    (repo / "docs/local.md").write_text("# Local\n\nCLI path /Users/alice/project/file.txt\n", encoding="utf-8")
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "hygiene.local-paths" in _warn_ids(report)
    assert "docs/local.md:3" in _check(report, "hygiene.local-paths")["detail"]


def test_fleet_audit_aggregates_and_handles_empty(tmp_path: Path) -> None:
    base = tmp_path / "fleet"
    base.mkdir()
    make_conforming_repo(base, "alpha")
    broken = make_conforming_repo(base, "beta")
    (broken / "CHANGELOG.md").unlink()
    (base / "not_a_repo").mkdir()
    (base / ".hidden").mkdir()
    fleet = audit_fleet(base, as_of=date(2026, 12, 25))
    assert fleet["schema"] == FLEET_SCHEMA
    assert fleet["repo_count"] == 2
    assert fleet["passed"] == 1
    assert fleet["failed"] == 1
    assert not fleet["ok"]
    assert not fleet["strict_ok"]
    text = format_fleet_report(fleet)
    assert "beta" in text
    assert "1 passing" in text
    empty = tmp_path / "empty_fleet"
    empty.mkdir()
    empty_fleet = audit_fleet(empty, as_of=date(2026, 12, 25))
    assert empty_fleet["repo_count"] == 0
    assert not empty_fleet["ok"]
    assert "no repositories" in empty_fleet["error"]
    missing = audit_fleet(tmp_path / "nope", as_of=date(2026, 12, 25))
    assert not missing["ok"]
    assert "not a directory" in missing["error"]


def test_write_stubs_never_overwrites_existing_content(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    original_readme = "# Custom README\n\nKeep this content.\n"
    (repo / "README.md").write_text(original_readme, encoding="utf-8")
    for rel in ("docs/README.md", "docs/api/README.md", "CONTRIBUTING.md", "compliance_profile.yaml"):
        (repo / rel).unlink()
    result = write_stubs(repo, as_of=date(2026, 12, 25))
    assert "docs/README.md" in result["created"]
    assert "docs/api/README.md" in result["created"]
    assert "CONTRIBUTING.md" in result["created"]
    assert "compliance_profile.yaml" in result["created"]
    assert "README.md" in result["skipped_existing"]
    assert (repo / "README.md").read_text(encoding="utf-8") == original_readme
    assert not (repo / "LICENSE").exists() or (repo / "LICENSE").is_file()
    assert not (repo / "docs/api/index.md").read_text(encoding="utf-8").startswith("TODO")
    assert result["suggestions"]
    second = write_stubs(repo, as_of=date(2026, 12, 25))
    assert second["created"] == []
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert "api.placeholder" in _failed_ids(report)
