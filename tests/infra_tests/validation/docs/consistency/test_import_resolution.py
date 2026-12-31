"""Tests for documentation import resolution checks."""

from __future__ import annotations

from pathlib import Path

from infrastructure.validation.docs.consistency_lint import check_doc_imports_resolve

from .conftest import scaffold_repo, write_doc


def test_doc_import_real_symbol_resolves(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\nfrom infrastructure.core.logging.utils import get_logger\n```\n",
    )
    assert check_doc_imports_resolve(repo) == []


def test_recommended_project_and_exception_imports_resolve(repo_root: Path, tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    # The project paradigm lives above the individual exemplar scan roots.
    for guide, symbol in (
        ("projects/PROJECTS_PARADIGM.md", "FigureManager"),
        ("docs/rules/infrastructure_modules.md", "RenderingError"),
    ):
        lines = (repo_root / guide).read_text(encoding="utf-8").splitlines()
        examples = [line for line in lines if line.startswith("from infrastructure.") and symbol in line]
        assert examples and all("noqa" not in example for example in examples), guide
        write_doc(repo / "docs" / Path(guide).name, "```python\n" + "\n".join(examples) + "\n```\n")
    assert check_doc_imports_resolve(repo) == []


def test_doc_import_bad_symbol_is_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\nfrom infrastructure.core import NoSuchSymbolXYZ\n```\n",
    )
    issues = check_doc_imports_resolve(repo)
    assert len(issues) == 1
    assert issues[0].category == "doc-import"
    assert "NoSuchSymbolXYZ" in issues[0].detail


def test_doc_import_noqa_suppresses(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\nfrom infrastructure.new_feature import thing  # noqa: docs-lint\n```\n",
    )
    assert check_doc_imports_resolve(repo) == []


def test_doc_import_dash_m_nonexistent_flagged(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```bash\nuv run python -m infrastructure.totally.fake\n```\n")
    issues = check_doc_imports_resolve(repo)
    assert len(issues) == 1
    assert "infrastructure.totally.fake" in issues[0].detail


def test_retired_module_is_historical_only_in_released_changelog_entries(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    command = "python -m infrastructure.publishing.metadata_export_cli"
    changelog = repo / "CHANGELOG.md"
    guide = repo / "docs" / "guide.md"
    write_doc(changelog, f"## [Unreleased]\n`{command}`\n## [3.8.0]\nFormer shim: ``{command}``\n")
    write_doc(guide, f"`{command}`\n```yaml\nrun: {command}\n```\n```sh\n{command}\n```\n")
    issues = check_doc_imports_resolve(repo)
    assert [(issue.file, issue.line) for issue in issues] == [(changelog, 2), (guide, 1), (guide, 3), (guide, 6)]
    assert all(command in issue.detail for issue in issues)


def test_doc_cli_requires_package_entry_point_and_checks_inline_and_yaml_commands(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "`uv run python -m infrastructure.llm query`\n"
        "```yaml\nrun: uv run python -m infrastructure.reporting.cli generate-report\n```\n"
        "```bash\nuv run python -m infrastructure.llm.cli template --list\n```\n"
        "`uv run python -m infrastructure.transmission.transmission_page_check file.pdf`\n",
    )
    issues = check_doc_imports_resolve(repo)
    assert [issue.line for issue in issues] == [1, 3]
    assert "infrastructure.llm" in issues[0].detail
    assert "infrastructure.reporting.cli" in issues[1].detail


def test_doc_import_non_code_fence_ignored(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(repo / "docs" / "g.md", "```yaml\nfrom infrastructure.core import Bogus\n```\n")
    assert check_doc_imports_resolve(repo) == []


def test_doc_import_multiline_parenthesised(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\nfrom infrastructure.core import (\n    NopeOne,\n    NopeTwo,\n)\n```\n",
    )
    issues = check_doc_imports_resolve(repo)
    assert len(issues) == 1 and issues[0].category == "doc-import"


def test_doc_import_comment_with_parens_does_not_truncate(tmp_path: Path) -> None:
    """A trailing comment containing its own '(...)' must not stop multi-line accumulation early.

    Regression for the fonds/rules/tools/connectors SKILL.md false-positive: a
    line like ``get_logger,  # existing (used everywhere)`` has a balanced
    paren pair inside the comment, which previously satisfied the naive
    ``")" not in stmt`` continuation check and truncated the import before its
    real closing paren, reporting a spurious "unparseable import".
    """
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\n"
        "from infrastructure.core.logging.utils import (\n"
        "    get_logger,            # existing (used everywhere)\n"
        "    get_log_level_from_env,  # returns configured level\n"
        ")\n"
        "```\n",
    )
    assert check_doc_imports_resolve(repo) == []


def test_doc_import_comment_parens_still_flags_real_bad_symbol(tmp_path: Path) -> None:
    """The comment-parens fix must not mask a genuinely bad symbol name."""
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "docs" / "g.md",
        "```python\n"
        "from infrastructure.core.logging.utils import (\n"
        "    NoSuchLogger,           # existing (used everywhere)\n"
        ")\n"
        "```\n",
    )
    issues = check_doc_imports_resolve(repo)
    assert len(issues) == 1
    assert "NoSuchLogger" in issues[0].detail


def test_tests_dir_is_in_scope_blind_spot_closed(tmp_path: Path) -> None:
    repo = scaffold_repo(tmp_path, n_packages=15)
    write_doc(
        repo / "tests" / "infra_tests" / "x" / "AGENTS.md",
        "```python\nfrom infrastructure.core import NoSuchSymbolABC\n```\n",
    )
    issues = check_doc_imports_resolve(repo)
    assert any("tests/infra_tests/x/AGENTS.md" in str(i.file) and i.category == "doc-import" for i in issues)
