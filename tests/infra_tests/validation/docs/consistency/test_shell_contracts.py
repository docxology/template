"""Tests for shell command conventions and stale shell contract checks."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

from infrastructure.validation.docs.consistency_lint import (
    check_command_conventions,
    check_stale_shell_contracts,
)

from .conftest import scaffold_repo, write_doc


def test_setup_guides_identify_the_ci_uv_pin(repo_root: Path) -> None:
    action = yaml.safe_load((repo_root / ".github/actions/setup-python-env/action.yml").read_text(encoding="utf-8"))
    pin = next(
        step["with"]["version"]
        for step in action["runs"]["steps"]
        if step.get("uses", "").startswith("astral-sh/setup-uv@")
    )
    for path in ("START_HERE.md", "docs/prompts/startup/SKILL.md"):
        text = (repo_root / path).read_text(encoding="utf-8")
        assert any(pin in line for line in text.splitlines() if line.startswith("uv --version")), path


def test_documented_core_commands_parse_without_running_a_pipeline(repo_root: Path) -> None:
    from infrastructure.core.pipeline.multi_project_cli import build_arg_parser
    from infrastructure.orchestration.parser import build_parser

    command = re.compile(r"(scripts/runner/execute_(?:multi_project|pipeline)\.py|\./secure_run\.sh) (--[^\n`]+)")
    for path in ("scripts/README.md", "projects/PROJECTS_PARADIGM.md", "docs/streams/inferant-stream-018-1.md"):
        matches = command.findall((repo_root / path).read_text(encoding="utf-8"))
        assert matches, path
        for runner, arguments in matches:
            argv = shlex.split(arguments)
            if runner.endswith("execute_multi_project.py"):
                parsed = build_arg_parser().parse_args(argv)
            else:
                subcommand = "secure" if runner.endswith(".sh") else "pipeline"
                parsed = build_parser().parse_args([subcommand, *argv])
            if not getattr(parsed, "steganography_only", False):
                assert parsed.mode == "core", (path, runner, arguments)


def test_command_convention_bare_pytest_in_bash_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "guide.md",
        "Run tests:\n\n```bash\npytest tests/ --cov=infrastructure\n```\n",
    )
    issues = check_command_conventions(repo)
    assert len(issues) == 1
    assert issues[0].category == "command-convention"
    assert "pytest" in issues[0].detail
    assert issues[0].line == 4


def test_command_convention_bare_python3_in_sh_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```sh\npython3 scripts/pipeline/stage_01_test.py\n```\n")
    issues = check_command_conventions(repo)
    assert len(issues) == 1
    assert "python3" in issues[0].detail


def test_command_convention_uv_run_is_not_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```bash\nuv run pytest tests/\nuv run python scripts/x.py\n```\n",
    )
    assert check_command_conventions(repo) == []


def test_command_convention_uv_run_python3_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```bash\nuv run python3 scripts/x.py\n```\n")
    issues = check_command_conventions(repo)
    assert len(issues) == 1
    assert "uv run python3" in issues[0].detail


def test_command_convention_unpinned_uvx_ruff_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```bash\nuvx ruff check .\nfind src -print0 | xargs -0 uvx ruff format\n```\n",
    )
    issues = check_command_conventions(repo)
    assert len(issues) == 2
    assert all("unpinned `uvx ruff`" in issue.detail for issue in issues)


def test_command_convention_locked_uv_run_ruff_is_not_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```bash\nuv run ruff check .\n```\n")
    assert check_command_conventions(repo) == []


def test_command_convention_python_block_is_ignored(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```python\npytest_plugins = []\npython3 = 1\n```\n")
    assert check_command_conventions(repo) == []


def test_command_convention_prose_and_nouns_not_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "We use pytest-httpserver. See pytest.ini.\n\n"
        "```bash\n# pytest is invoked via uv\npytest-httpserver --help\n```\n",
    )
    assert check_command_conventions(repo) == []


def test_command_convention_noqa_suppresses(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "Counter-example:\n\n```bash\npytest tests/  # noqa: docs-lint (deliberate)\n```\n",
    )
    assert check_command_conventions(repo) == []


def test_command_convention_prompt_prefix_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```console\n$ pytest -m security\n```\n")
    issues = check_command_conventions(repo)
    assert len(issues) == 1
    assert issues[0].category == "command-convention"


def test_stale_shell_export_pipeline_mode_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "Run `export PIPELINE_MODE=1` before ./run.sh\n")
    issues = check_stale_shell_contracts(repo)
    assert len(issues) == 1
    assert issues[0].category == "shell-contract"


def test_stale_shell_pipeline_mode_not_exported_ok(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "Internal PIPELINE_MODE (bash-local, not exported) in run.sh.\n")
    assert check_stale_shell_contracts(repo) == []


def test_stale_shell_deterministic_strip_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "`secure_run.sh` strips `--deterministic` before forwarding to Python.\n",
    )
    issues = check_stale_shell_contracts(repo)
    assert len(issues) == 1
    assert "deterministic" in issues[0].detail.lower()
