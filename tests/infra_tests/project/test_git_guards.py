#!/usr/bin/env python3
"""Tests for infrastructure.project.git_guards."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from infrastructure.project.git_guards import (
    is_generated_artifact_path,
    is_public_template_output_path,
    offending_tracked_projects,
    public_template_output_budget_findings,
    staged_diff_secret_findings,
    tracked_generated_artifacts,
    tracked_public_output_local_paths,
    tracked_public_output_secrets,
    tracked_secret_findings,
)


def _init_git_repo(root: Path) -> None:
    subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=root, check=True)


def _github_credential(marker: str) -> str:
    """Build a high-confidence fixture without tracking a token-shaped literal."""
    return "ghp_" + (marker * 40)[:40]


def _slack_credential() -> str:
    """Build a Slack-shaped fixture without tracking a token-shaped literal."""
    return "xox" + "b-" + "1" * 12 + "-" + "2" * 13 + "-" + "Z9" * 13


def _huggingface_credential() -> str:
    """Build a HuggingFace-shaped fixture without tracking a token-shaped literal."""
    return "hf_" + "Z9" * 17


def _slack_documented_fixture() -> str:
    """Assemble the documented Slack fixture at runtime (no tracked token literal)."""
    return "xoxb-" + "123456789012" + "-" + "1234567890123" + "-" + "abcdefghijklmnopqrstuvwxyz"


def _huggingface_documented_fixture() -> str:
    """Assemble the documented HuggingFace fixture at runtime (no tracked token literal)."""
    return "hf_" + "abcdefghij" + "klmnopqrstuvwxyz0123456789ABCD"


def _aws_access_key_id_documented_fixture() -> str:
    """Assemble the documented AWS access key id at runtime (no tracked key literal)."""
    return "AKIA" + "ABCDEFGHIJKLMNOP"


def _github_pat_documented_fixture() -> str:
    """Assemble the documented GitHub PAT fixture at runtime (no tracked token literal)."""
    return "ghp_" + "abcdefghijklmnopqrstuvwxyz" + "ABCDEFGHIJ"


def _openai_documented_fixture() -> str:
    """Assemble the documented OpenAI fixture at runtime (no tracked token literal)."""
    return "sk-proj-" + "abcdefghijklmnopqrstuvwxyz" + "123456"


def _high_entropy_documented_fixture() -> str:
    """Assemble the documented high-entropy fixture at runtime (no tracked 40+ char run)."""
    return "abcdefghij" + "klmnopqrstuvwxyz" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ" + "0123456789ab"


def _gcp_private_key_id() -> str:
    """Build a 32-hex service-account id without tracking a flaggable literal."""
    return "a1b2c3d4" + "e5f6a7b8" + "c9d0e1f2" + "a3b4c5d6"


def _gcp_type_marker() -> str:
    """Build the service-account JSON type marker without tracking a flaggable literal."""
    return '"type"' + ': "service_account"'


def _gcp_service_account_email() -> str:
    """Build a service-account email without tracking a flaggable literal."""
    return "ci-runner@" + "example-project" + ".iam.gserviceaccount.com"


def _high_entropy_credential() -> str:
    """Build a 48-char mixed-class value without tracking a flaggable literal."""
    return "Z9" * 24


def _commit_all(root: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", message], cwd=root, check=True, capture_output=True)


def test_staged_secret_scan_reads_secret_from_index_when_worktree_is_safe(tmp_path: Path) -> None:
    """A safe unstaged edit must not hide the credential staged for commit."""
    _init_git_repo(tmp_path)
    note = tmp_path / "note.txt"
    note.write_text("baseline\n", encoding="utf-8")
    _commit_all(tmp_path, "baseline")

    secret = _github_credential("Z9")
    note.write_text(f"staged\n{secret}\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.txt"], cwd=tmp_path, check=True)
    note.write_text("safe worktree edit\n", encoding="utf-8")

    findings = staged_diff_secret_findings(tmp_path)
    assert findings == ["note.txt:2:github-token"]
    assert secret not in "\n".join(findings)


def test_staged_secret_scan_ignores_unstaged_secret_when_index_is_safe(tmp_path: Path) -> None:
    """An unstaged credential must not create a finding for a safe staged blob."""
    _init_git_repo(tmp_path)
    note = tmp_path / "note.txt"
    note.write_text("baseline\n", encoding="utf-8")
    _commit_all(tmp_path, "baseline")

    note.write_text("safe staged edit\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.txt"], cwd=tmp_path, check=True)
    secret = _github_credential("Y8")
    note.write_text(f"unstaged\n{secret}\n", encoding="utf-8")

    assert staged_diff_secret_findings(tmp_path) == []


def test_staged_secret_scan_covers_added_copied_modified_and_renamed_blobs(tmp_path: Path) -> None:
    """Every non-deleted staged post-image classification is scanned."""
    _init_git_repo(tmp_path)
    copied_source = tmp_path / "copy-source.txt"
    modified = tmp_path / "modified.txt"
    copied_source.write_text(f"copy source\n{_github_credential('C7')}\n", encoding="utf-8")
    modified.write_text("stable header\nbaseline\nstable footer\n", encoding="utf-8")
    _commit_all(tmp_path, "baseline")

    renamed = tmp_path / "renamed.txt"
    subprocess.run(["git", "mv", copied_source.name, renamed.name], cwd=tmp_path, check=True)
    shutil.copyfile(renamed, tmp_path / "copied.txt")
    (tmp_path / "added.txt").write_text(f"added\n{_github_credential('A1')}\n", encoding="utf-8")
    modified.write_text(
        f"stable header\n{_github_credential('M5')}\nstable footer\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    status = subprocess.run(
        ["git", "diff", "--cached", "--find-renames", "--find-copies", "--name-status"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert {"A", "C", "M", "R"} <= {line[0] for line in status}

    findings = staged_diff_secret_findings(tmp_path)
    assert findings == [
        "added.txt:2:github-token",
        "copied.txt:2:github-token",
        "modified.txt:2:github-token",
        "renamed.txt:2:github-token",
    ]


def test_staged_secret_scan_skips_real_gitlink_but_scans_regular_blob(tmp_path: Path) -> None:
    """A local submodule update is non-blob state, not a reason to skip blobs."""
    dependency = tmp_path / "dependency"
    dependency.mkdir()
    _init_git_repo(dependency)
    (dependency / "README.md").write_text("# local dependency\n", encoding="utf-8")
    _commit_all(dependency, "dependency baseline")

    parent = tmp_path / "parent"
    parent.mkdir()
    _init_git_repo(parent)
    subprocess.run(
        [
            "git",
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            str(dependency),
            "vendor/dependency",
        ],
        cwd=parent,
        check=True,
        capture_output=True,
    )
    _commit_all(parent, "parent baseline")

    submodule = parent / "vendor" / "dependency"
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=submodule, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=submodule, check=True)
    (submodule / "README.md").write_text("# updated local dependency\n", encoding="utf-8")
    _commit_all(submodule, "dependency update")
    subprocess.run(["git", "add", "vendor/dependency"], cwd=parent, check=True)

    secret = _github_credential("G4")
    (parent / "note.txt").write_text(f"{secret}\n", encoding="utf-8")
    subprocess.run(["git", "add", "note.txt"], cwd=parent, check=True)

    assert staged_diff_secret_findings(parent) == ["note.txt:1:github-token"]


def test_staged_secret_scan_fails_closed_for_unreadable_blob(tmp_path: Path) -> None:
    """A non-gitlink index object that Git cannot read must abort the scan."""
    _init_git_repo(tmp_path)
    subprocess.run(
        ["git", "commit", "--allow-empty", "-m", "baseline"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    missing_blob = "a" * 40
    subprocess.run(
        [
            "git",
            "update-index",
            "--add",
            "--info-only",
            "--cacheinfo",
            f"100644,{missing_blob},broken.txt",
        ],
        cwd=tmp_path,
        check=True,
    )

    with pytest.raises(RuntimeError, match="git guard subprocess failed"):
        staged_diff_secret_findings(tmp_path)


def test_offending_tracked_projects_flags_non_exemplar(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    secret = tmp_path / "projects" / "secret_project" / "src"
    secret.mkdir(parents=True)
    (secret / "module.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True)

    offenders = offending_tracked_projects(tmp_path)
    assert "projects/secret_project/src/module.py" in offenders


def test_offending_tracked_projects_allows_exemplars(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    for name in ("template_code_project", "template_prose_project", "template_autoresearch_project"):
        src = tmp_path / "projects" / "templates" / name / "src"
        src.mkdir(parents=True)
        (src / "x.py").write_text("pass\n")
    (tmp_path / "projects" / "README.md").write_text("# projects\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "exemplars"], cwd=tmp_path, check=True)

    assert offending_tracked_projects(tmp_path) == []


def test_offending_tracked_projects_allows_known_nav_docs(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    for doc in ("README.md", "AGENTS.md", "PROJECTS_PARADIGM.md"):
        (tmp_path / "projects" / doc).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "projects" / doc).write_text(f"# {doc}\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "nav docs"], cwd=tmp_path, check=True)

    assert offending_tracked_projects(tmp_path) == []


def test_offending_tracked_projects_allows_templates_agents_doc(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    doc = tmp_path / "projects" / "templates" / "AGENTS.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# template agents\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "templates agents"], cwd=tmp_path, check=True)

    assert offending_tracked_projects(tmp_path) == []


def test_offending_tracked_projects_allows_templates_design_doc(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    doc = tmp_path / "projects" / "templates" / "DESIGN.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# template design\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "templates design"], cwd=tmp_path, check=True)

    assert offending_tracked_projects(tmp_path) == []


def test_offending_tracked_projects_flags_unknown_templates_toplevel_doc(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    doc = tmp_path / "projects" / "templates" / "NOTES.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# notes\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "unknown templates doc"], cwd=tmp_path, check=True)

    assert "projects/templates/NOTES.md" in offending_tracked_projects(tmp_path)


def test_offending_tracked_projects_flags_unknown_toplevel_md(tmp_path: Path) -> None:
    """A non-allowlisted top-level projects/*.md must NOT slip past the guard.

    Regression for the wildcard ``projects/[^/]+\\.md`` rule that would have let
    any markdown file (e.g. a leaked private roster) be tracked under projects/.
    """
    _init_git_repo(tmp_path)
    (tmp_path / "projects").mkdir(parents=True)
    (tmp_path / "projects" / "secret_roster.md").write_text("# confidential\n")
    (tmp_path / "projects" / "PAI.md").write_text("# retired instructions\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "leak"], cwd=tmp_path, check=True)

    assert set(offending_tracked_projects(tmp_path)) == {"projects/PAI.md", "projects/secret_roster.md"}


def test_tracked_generated_artifacts_allows_only_project_local_public_output(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    project_artifact = tmp_path / "projects" / "templates" / "template_code_project" / "output" / "data" / "x.csv"
    copied_artifact = tmp_path / "output" / "templates" / "template_code_project" / "pdf" / "x.pdf"
    project_artifact.parent.mkdir(parents=True)
    copied_artifact.parent.mkdir(parents=True)
    project_artifact.write_text("a,b\n")
    copied_artifact.write_bytes(b"%PDF-1.7\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "artifact"], cwd=tmp_path, check=True)

    assert tracked_generated_artifacts(tmp_path) == ["output/templates/template_code_project/pdf/x.pdf"]


def test_tracked_generated_artifacts_detects_private_output_tree(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    artifact = tmp_path / "projects" / "working" / "secret_project" / "output" / "data" / "x.csv"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("a,b\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "artifact"], cwd=tmp_path, check=True)

    assert "projects/working/secret_project/output/data/x.csv" in tracked_generated_artifacts(tmp_path)


def test_forced_public_packaging_intermediates_are_rejected(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    generated = [
        "projects/templates/template_code_project/build/lib/model.py",
        "projects/templates/template_code_project/dist/model.whl",
    ]
    authored = [
        "docs/operational/build/README.md",
        "projects/templates/template_code_project/src/fixtures/build/model.py",
    ]
    (tmp_path / ".gitignore").write_text("build/\ndist/\n", encoding="utf-8")
    for name in generated + authored:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("source = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "-f", "--", *generated, *authored], cwd=tmp_path, check=True)
    assert tracked_generated_artifacts(tmp_path) == generated
    assert all(not is_generated_artifact_path(name) for name in authored)


def test_tracked_generated_artifacts_detects_oversized_public_template_output(
    tmp_path: Path,
) -> None:
    _init_git_repo(tmp_path)
    artifact = tmp_path / "output" / "templates" / "template_code_project" / "data" / "too-large.bin"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"12345")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "artifact"], cwd=tmp_path, check=True)
    assert "output/templates/template_code_project/data/too-large.bin" in tracked_generated_artifacts(
        tmp_path, public_output_max_bytes=4
    )


def test_tracked_public_output_local_paths_detects_machine_home(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/reports/report.json"
    output.parent.mkdir(parents=True)
    output.write_text('{"path": "/Users/alice/research/result.csv"}\n', encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert tracked_public_output_local_paths(tmp_path) == [
        "projects/templates/template_code_project/output/reports/report.json"
    ]


def test_tracked_public_output_local_paths_allows_portable_and_source_paths(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/reports/report.json"
    source = tmp_path / "projects/templates/template_code_project/src/example.py"
    output.parent.mkdir(parents=True)
    source.parent.mkdir(parents=True)
    output.write_text('{"path": "output/data/result.csv"}\n', encoding="utf-8")
    source.write_text('EXAMPLE = "/Users/alice/research/result.csv"\n', encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert tracked_public_output_local_paths(tmp_path) == []


def test_tracked_public_output_local_paths_detects_windows_home(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/reports/report.json"
    output.parent.mkdir(parents=True)
    output.write_text(r'{"path": "C:\\Users\\alice\\research\\result.csv"}' + "\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert tracked_public_output_local_paths(tmp_path) == [
        "projects/templates/template_code_project/output/reports/report.json"
    ]


@pytest.mark.parametrize(
    "secret",
    [
        "-----BEGIN PRIVATE KEY-----",
        _github_pat_documented_fixture(),
        _aws_access_key_id_documented_fixture(),
        _openai_documented_fixture(),
    ],
)
def test_tracked_public_output_secrets_detects_structured_credentials(tmp_path: Path, secret: str) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/reports/report.json"
    output.parent.mkdir(parents=True)
    output.write_text('{"credential": ' + repr(secret) + "}\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert tracked_public_output_secrets(tmp_path) == [
        "projects/templates/template_code_project/output/reports/report.json"
    ]


def test_tracked_public_output_secrets_ignores_generic_placeholders(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/reports/report.json"
    output.parent.mkdir(parents=True)
    output.write_text('{"credential": "${GITHUB_TOKEN}"}\n', encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)

    assert tracked_public_output_secrets(tmp_path) == []


def test_tracked_generated_artifacts_detects_codegraph_index(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    artifact = tmp_path / ".codegraph" / "codegraph.db"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("local index\n")
    leann_index = tmp_path / ".leann" / "indexes" / "template-public" / "index.faiss"
    leann_index.parent.mkdir(parents=True)
    leann_index.write_text("local semantic index\n")
    local_agent_state = tmp_path / ".omo" / "ulw-loop" / "ledger.jsonl"
    local_agent_state.parent.mkdir(parents=True)
    local_agent_state.write_text("{}\n")
    project_artifact = tmp_path / "projects" / "templates" / "template_code_project" / ".codegraph" / "codegraph.db"
    project_artifact.parent.mkdir(parents=True)
    project_artifact.write_text("project index\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "artifact"], cwd=tmp_path, check=True)

    tracked = tracked_generated_artifacts(tmp_path)
    assert ".codegraph/codegraph.db" in tracked
    assert ".leann/indexes/template-public/index.faiss" in tracked
    assert ".omo/ulw-loop/ledger.jsonl" in tracked
    assert "projects/templates/template_code_project/.codegraph/codegraph.db" in tracked


def test_generated_artifact_matcher_detects_agent_state_roots() -> None:
    assert is_generated_artifact_path(".codegraph")
    assert is_generated_artifact_path("projects/templates/template_code_project/.codegraph")
    assert is_generated_artifact_path(".leann")
    assert is_generated_artifact_path("projects/templates/template_code_project/.leann/indexes/x")
    assert is_generated_artifact_path(".omo")
    assert is_generated_artifact_path(".omo/ulw-loop/ledger.jsonl")


def test_public_template_output_path_matcher_is_closed_to_private_outputs() -> None:
    assert is_public_template_output_path("projects/templates/template_code_project/output/data/results.json")
    assert not is_public_template_output_path("output/templates/template_code_project/pdf/paper.pdf")
    assert not is_public_template_output_path("projects/working/private/output/data/results.json")
    assert not is_public_template_output_path("output/private_project/pdf/paper.pdf")


def test_public_output_budgets_fail_when_ratchet_is_exceeded(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/data"
    output.mkdir(parents=True)
    (output / "a.txt").write_text("duplicate\n", encoding="utf-8")
    (output / "b.txt").write_text("duplicate\n", encoding="utf-8")
    subprocess.run(["git", "add", "-f", "projects/templates"], cwd=tmp_path, check=True)
    findings = public_template_output_budget_findings(tmp_path, max_files=1, max_total_bytes=1, max_duplicate_bytes=1)

    assert any("file count" in finding for finding in findings)
    assert any("aggregate bytes" in finding for finding in findings)
    assert any("duplicate bytes" in finding for finding in findings)


def test_public_output_budget_flags_single_file_over_advisory_ceiling(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    output = tmp_path / "projects/templates/template_code_project/output/data"
    output.mkdir(parents=True)
    payload = b"x" * 1024
    (output / "big.bin").write_bytes(payload)
    subprocess.run(["git", "add", "-f", "projects/templates"], cwd=tmp_path, check=True)

    findings = public_template_output_budget_findings(tmp_path, max_single_file_bytes=512)
    assert any("single-file bytes exceed advisory ceiling" in finding for finding in findings)
    assert "big.bin" in findings[0]

    findings_under = public_template_output_budget_findings(tmp_path, max_single_file_bytes=2048)
    assert not any("single-file bytes exceed advisory ceiling" in finding for finding in findings_under)


def test_run_git_raises_diagnostic_on_git_failure(tmp_path: Path) -> None:
    """Negative control: a git failure inside a guard becomes a named RuntimeError.

    A directory that is not a git checkout makes ``git ls-files`` exit 128;
    the guard must fail closed with the failing argv, exit code, and git's
    stderr instead of a raw CalledProcessError traceback.
    """
    from infrastructure.project.git_guards import _run_git

    with pytest.raises(RuntimeError) as excinfo:
        _run_git(tmp_path, ["ls-files", "-z"])
    message = str(excinfo.value)
    assert "git guard subprocess failed" in message
    assert "exit 128" in message
    assert "git ls-files -z" in message


def test_run_git_timeout_diagnoses_slow_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative control: a git subprocess exceeding the guard timeout names the argv.

    A git wrapper that busy-loops forever (placed first on PATH) reproduces a
    stalled spindle-disk git call; the guard must fail closed with an
    explicit timeout diagnostic rather than hanging or raising bare
    TimeoutExpired.
    """
    import infrastructure.project.git_guards as guards

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "git"
    stub.write_text("#!/bin/sh\nwhile true; do :; done\n")  # busy-loop: no PATH deps
    stub.chmod(0o755)

    original = guards._GIT_TIMEOUT_SEC
    guards._GIT_TIMEOUT_SEC = 1
    try:
        with monkeypatch.context() as m:
            m.setenv("PATH", str(bin_dir))  # environment isolation: route to the stub git
            with pytest.raises(RuntimeError) as excinfo:
                guards._run_git(tmp_path, ["status", "--porcelain"])
    finally:
        guards._GIT_TIMEOUT_SEC = original
    message = str(excinfo.value)
    assert "timed out after 1s" in message
    assert "git status --porcelain" in message


def test_tracked_secret_findings_fail_closed_with_diagnostic(tmp_path: Path) -> None:
    """Negative control: the guard-level entry points fail closed, not silently.

    Running ``tracked_secret_findings`` against a non-checkout must raise the
    guard diagnostic (never return an all-clear list) so a broken git state
    cannot be mistaken for a clean scan.
    """
    with pytest.raises(RuntimeError, match="git guard subprocess failed"):
        tracked_secret_findings(tmp_path)


def _tracked_finding(tmp_path: Path, content: str, expected: str) -> None:
    """Commit content into a scratch checkout and assert one exact finding."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "note.txt").write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "--quiet"], cwd=repo_root, check=True, timeout=30)
    subprocess.run(["git", "add", "-A"], cwd=repo_root, check=True, timeout=30)

    assert tracked_secret_findings(repo_root) == [expected]


def test_tracked_secret_scan_flags_slack_token_but_not_documented_fixture(tmp_path: Path) -> None:
    """Negative control: a real xoxb token is flagged; documented fixtures are not."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    secret = _slack_credential()
    (repo_root / "note.txt").write_text(f"token\n{secret}\n", encoding="utf-8")
    (repo_root / "fixture.md").write_text(
        "example\n" + _slack_documented_fixture() + "\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "--quiet"], cwd=repo_root, check=True, timeout=30)
    subprocess.run(["git", "add", "-A"], cwd=repo_root, check=True, timeout=30)

    assert tracked_secret_findings(repo_root) == ["note.txt:2:slack-token"]


def test_tracked_secret_scan_flags_huggingface_token(tmp_path: Path) -> None:
    _tracked_finding(tmp_path, f"{_huggingface_credential()}\n", "note.txt:1:huggingface-token")


def test_tracked_secret_scan_flags_gcp_service_account_type_marker(tmp_path: Path) -> None:
    _tracked_finding(
        tmp_path,
        "{" + _gcp_type_marker() + ', "project_id": "example-prod"}\n',
        "note.txt:1:gcp-service-account",
    )


def test_tracked_secret_scan_flags_gcp_service_account_email(tmp_path: Path) -> None:
    content = f"rotation owner {_gcp_service_account_email()}\n"
    _tracked_finding(tmp_path, content, "note.txt:1:gcp-service-account")


def test_tracked_secret_scan_flags_gcp_service_account_private_key_id(tmp_path: Path) -> None:
    content = '{"private_key_id": "' + _gcp_private_key_id() + '"}\n'
    _tracked_finding(tmp_path, content, "note.txt:1:gcp-service-account")


@pytest.mark.parametrize(
    "template",
    [
        'API_TOKEN = "{value}"\n',
        "secret_access_key: {value}\n",
        '"client_secret": "{value}"\n',
    ],
)
def test_tracked_secret_scan_flags_high_entropy_assignment(tmp_path: Path, template: str) -> None:
    _tracked_finding(
        tmp_path,
        template.format(value=_high_entropy_credential()),
        "note.txt:1:high-entropy-assignment",
    )


@pytest.mark.parametrize(
    "content",
    [
        _slack_documented_fixture() + "\n",
        _huggingface_documented_fixture() + "\n",
        '{"private_key_id": "abcdefghijklmnopqrstuvwxyz0123456"}\n',
        'API_KEY = "' + _high_entropy_documented_fixture() + '"\n',
        # The four original families keep their documented fixtures, too.
        _github_pat_documented_fixture() + "\n",
        _aws_access_key_id_documented_fixture() + "\n",
        _openai_documented_fixture() + "\n",
    ],
)
def test_tracked_secret_scan_ignores_documented_fixtures(tmp_path: Path, content: str) -> None:
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / "fixture.md").write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "--quiet"], cwd=repo_root, check=True, timeout=30)
    subprocess.run(["git", "add", "-A"], cwd=repo_root, check=True, timeout=30)

    assert tracked_secret_findings(repo_root) == []


def test_git_guard_rejects_force_added_local_agent_state(tmp_path: Path) -> None:
    """Ignored personal state stays rejected even after real Git force-add."""
    _init_git_repo(tmp_path)
    (tmp_path / ".gitignore").write_text("/.agents/state/*\n/.cursor/hooks/state/*\n", encoding="utf-8")
    private_paths = [
        ".agents/state/continual-learning-memory.json",
        ".agents/state/nested/README.md",
        ".agents/state/transcript-index.json",
        ".cursor/hooks/state/continual-learning-memory.json",
        ".cursor/hooks/state/session.json",
    ]
    public_paths = [
        ".agents/state/README.md",
        ".agents/state/continual-learning-memory.example.json",
        ".cursor/hooks/state/README.md",
        ".cursor/hooks/state/continual-learning-memory.example.json",
        ".agents/workflows/local/SKILL.md",
        "projects/example/.agents/state/README.md",
    ]
    for name in private_paths + public_paths:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("local fixture\n", encoding="utf-8")
    ignored = subprocess.run(
        ["git", "check-ignore", *private_paths],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert sorted(ignored) == sorted(private_paths)
    assert tracked_generated_artifacts(tmp_path) == []
    subprocess.run(["git", "add", "-f", *private_paths, *public_paths], cwd=tmp_path, check=True)
    assert tracked_generated_artifacts(tmp_path) == sorted(private_paths)
    for name in private_paths:
        assert is_generated_artifact_path(name.replace("/", "\\"))
    for name in public_paths:
        assert not is_generated_artifact_path(name)
