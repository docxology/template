"""Tests for standalone conformance runtime checks (real files, no mocks)."""

from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path

from infrastructure.project.standalone_conformance import audit_repo
from infrastructure.project.standalone_conformance.remote import (
    actions_permissions_from_payload,
    repository_slug,
)
from tests._support.standalone_repo import PINNED_CHECKOUT, make_conforming_repo

GITHUB_SCRIPT_PIN = PINNED_CHECKOUT.replace("actions/checkout", "actions/github-script")

AUTO_CLOSE_WORKFLOW = (
    "name: Close issues on open\n"
    "on:\n"
    "  issues:\n"
    "    types: [opened]\n"
    "permissions:\n"
    "  issues: write\n"
    "jobs:\n"
    "  close:\n"
    "    runs-on: ubuntu-latest\n"
    "    steps:\n"
    f"      - uses: {GITHUB_SCRIPT_PIN}\n"
    "        with:\n"
    "          script: |\n"
    "            github.rest.issues.update({\n"
    "              owner: context.repo.owner,\n"
    "              repo: context.repo.repo,\n"
    "              issue_number: context.issue.number,\n"
    "              state: 'closed'\n"
    "            });\n"
)

BENIGN_ISSUE_WORKFLOW = (
    "name: Triage opened issues\n"
    "on:\n"
    "  issues:\n"
    "    types: [opened]\n"
    "permissions:\n"
    "  issues: write\n"
    "jobs:\n"
    "  triage:\n"
    "    runs-on: ubuntu-latest\n"
    "    steps:\n"
    f"      - uses: {GITHUB_SCRIPT_PIN}\n"
    "        with:\n"
    "          script: |\n"
    "            github.rest.issues.update({\n"
    "              owner: context.repo.owner,\n"
    "              repo: context.repo.repo,\n"
    "              issue_number: context.issue.number,\n"
    "              labels: ['triage'],\n"
    "              state: 'open'\n"
    "            });\n"
)


def _check(report: dict, check_id: str) -> dict:
    return next(item for item in report["checks"] if item["id"] == check_id)


def _write_workflow(repo: Path, name: str, text: str) -> Path:
    path = repo / ".github" / "workflows" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_actions_permissions_from_payload_parses_and_rejects_non_mappings() -> None:
    assert actions_permissions_from_payload(
        {"enabled": True, "allowed_actions": "selected", "sha_pinning_required": True}
    ) == {
        "enabled": True,
        "allowed_actions": "selected",
        "sha_pinning_required": True,
    }
    assert actions_permissions_from_payload({"enabled": "true", "sha_pinning_required": 1}) == {
        "enabled": False,
        "allowed_actions": "",
        "sha_pinning_required": False,
    }
    assert actions_permissions_from_payload({"enabled": True, "allowed_actions": "all"}) == {
        "enabled": True,
        "allowed_actions": "all",
        "sha_pinning_required": False,
    }
    for invalid in (None, [], "enabled", 1):
        assert actions_permissions_from_payload(invalid) is None


def test_offline_audit_skips_remote_checks_but_evaluates_inherited_workflows(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [item for item in report["checks"] if item["status"] == "fail"]
    actions = _check(report, "ci.actions-enabled")
    workflows = _check(report, "ci.workflow-enabled")
    assert actions["status"] == "skip"
    assert actions["level"] == "required"
    assert "offline" in actions["detail"] and "--check-gh" in actions["detail"]
    assert workflows["status"] == "skip"
    assert workflows["level"] == "required"
    assert "offline" in workflows["detail"] and "--check-gh" in workflows["detail"]
    inherited = _check(report, "ci.inherited-workflows")
    assert inherited["status"] == "pass"
    assert inherited["level"] == "required"


def test_local_only_skips_remote_checks_and_still_checks_inherited_workflows(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    (repo / "compliance_profile.yaml").write_text(
        'visibility: public\nci:\n  local_only: true\n  local_only_reason: "No hosted CI"\n',
        encoding="utf-8",
    )
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [item for item in report["checks"] if item["status"] == "fail"]
    assert _check(report, "ci.local-only")["status"] == "pass"
    for check_id in (
        "ci.workflows",
        "ci.runs-tests",
        "ci.checks-manuscript",
        "ci.pinned-actions",
        "ci.locked-uv",
        "ci.actions-enabled",
        "ci.workflow-enabled",
    ):
        item = _check(report, check_id)
        assert item["status"] == "skip"
        assert "local-only" in item["detail"]
    assert _check(report, "ci.inherited-workflows")["status"] == "pass"

    _write_workflow(repo, "close-on-open.yml", AUTO_CLOSE_WORKFLOW)
    failing = audit_repo(repo, as_of=date(2026, 12, 25))
    inherited = _check(failing, "ci.inherited-workflows")
    assert inherited["status"] == "fail"
    assert ".github/workflows/close-on-open.yml" in inherited["detail"]
    assert _check(failing, "ci.actions-enabled")["status"] == "skip"
    assert _check(failing, "ci.workflow-enabled")["status"] == "skip"


def test_auto_close_on_open_workflow_fails_inherited_workflows_check(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_workflow(repo, "close-on-open.yml", AUTO_CLOSE_WORKFLOW)
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert not report["ok"]
    check = _check(report, "ci.inherited-workflows")
    assert check["status"] == "fail"
    assert check["level"] == "required"
    assert ".github/workflows/close-on-open.yml" in check["detail"]
    assert ".github/workflows/close-on-open.yml" in check["remediation"]
    assert "remove upstream issue auto-closers after provenance review" in check["remediation"].lower()


def test_benign_issue_workflow_passes_inherited_workflows_check(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    _write_workflow(repo, "triage.yml", BENIGN_ISSUE_WORKFLOW)
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert report["ok"], [item for item in report["checks"] if item["status"] == "fail"]
    assert _check(report, "ci.inherited-workflows")["status"] == "pass"


def test_no_workflows_passes_inherited_workflows_check(tmp_path: Path) -> None:
    repo = make_conforming_repo(tmp_path)
    for path in (repo / ".github" / "workflows").iterdir():
        path.unlink()
    report = audit_repo(repo, as_of=date(2026, 12, 25))
    assert _check(report, "ci.inherited-workflows")["status"] == "pass"


def test_repository_slug_only_trusts_origin_at_repository_root(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    nested = repo / "nested" / "child"
    plain = tmp_path / "plain"
    nested.mkdir(parents=True)
    plain.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/acme/widgets.git"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    assert repository_slug(repo) == "acme/widgets"
    assert repository_slug(nested) is None
    assert repository_slug(plain) is None
    assert repository_slug(nested, "https://github.com/other/project.git") == "other/project"
    assert repository_slug(plain, "https://github.com/other/project.git") == "other/project"
