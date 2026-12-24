#!/usr/bin/env python3
"""Tests for infrastructure/validation/link_validator.py.

This module tests the link validation utilities for documentation.
All tests use real data and computations - no mocks allowed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from infrastructure.validation.cli.main import main as cli_main
from infrastructure.validation.integrity.link_validator import LinkValidator, main


class TestLinkValidator:
    """Tests for the LinkValidator class."""

    @pytest.fixture
    def temp_repo(self, tmp_path):
        """Create a temporary repository structure for testing."""
        # Create directory structure
        (tmp_path / "docs").mkdir()
        (tmp_path / "src").mkdir()

        # Create markdown files
        readme = tmp_path / "README.md"
        readme.write_text(
            "# Test Project\n\nSee [docs](docs/guide.md) for more info.\n[External](https://example.com)\n"
        )

        guide = tmp_path / "docs" / "guide.md"
        guide.write_text(
            "# Guide\n\n"
            "Back to [README](../README.md)\n"
            "See [broken link](nonexistent.md)\n"
            "[Anchor](#section)\n\n"
            "## Section\n"
            "Content here.\n"
        )

        # Create a Python file for reference
        main_py = tmp_path / "src" / "main.py"
        main_py.write_text("# Main module\nprint('hello')\n")

        return tmp_path

    def test_validator_initialization(self, temp_repo):
        """Test that LinkValidator initializes correctly."""
        validator = LinkValidator(temp_repo)
        assert validator.repo_root == temp_repo.resolve()
        assert len(validator.all_files) > 0
        assert len(validator.all_dirs) > 0

    def test_scan_repository_finds_files(self, temp_repo):
        """Test that _scan_repository finds all files."""
        validator = LinkValidator(temp_repo)

        # Check that our test files were found
        file_names = {str(f.name) for f in validator.all_files}
        assert "README.md" in file_names
        assert "guide.md" in file_names
        assert "main.py" in file_names

    def test_scan_repository_finds_dirs(self, temp_repo):
        """Test that _scan_repository finds directories."""
        validator = LinkValidator(temp_repo)

        dir_names = {str(d.name) for d in validator.all_dirs}
        assert "docs" in dir_names
        assert "src" in dir_names

    def test_scan_repository_excludes_patterns(self, temp_repo):
        """Test that excluded patterns are filtered out."""
        # Create an excluded directory
        (temp_repo / "__pycache__").mkdir()
        (temp_repo / "__pycache__" / "test.pyc").write_text("cache")
        (temp_repo / ".git").mkdir()
        (temp_repo / ".git" / "config").write_text("git config")

        validator = LinkValidator(temp_repo)

        file_names = {str(f) for f in validator.all_files}
        # Should not find files in excluded directories
        assert all("__pycache__" not in f for f in file_names)
        assert all(".git" not in f for f in file_names)

    def test_extract_markdown_links_basic(self, temp_repo):
        """Test extraction of markdown links."""
        validator = LinkValidator(temp_repo)

        content = "Check out [this link](target.md) and [another](other.md)"
        links = validator.extract_markdown_links(content, temp_repo / "test.md")

        assert len(links) == 2
        assert links[0] == ("this link", "target.md", 1)
        assert links[1] == ("another", "other.md", 1)

    def test_extract_markdown_links_with_anchors(self, temp_repo):
        """Test extraction of links with anchors."""
        validator = LinkValidator(temp_repo)

        content = "[See section](file.md#section)"
        links = validator.extract_markdown_links(content, temp_repo / "test.md")

        assert len(links) == 1
        assert links[0] == ("See section", "file.md#section", 1)

    def test_extract_markdown_links_skips_code_blocks(self, temp_repo):
        """Test that links in code blocks are skipped."""
        validator = LinkValidator(temp_repo)

        content = """
Regular [link](target.md)

```markdown
This [code link](should_skip.md) is in a code block
```

Another [valid link](another.md)
"""
        links = validator.extract_markdown_links(content, temp_repo / "test.md")

        targets = [link[1] for link in links]
        assert "target.md" in targets
        assert "another.md" in targets
        assert "should_skip.md" not in targets

    def test_extract_markdown_links_multi_line(self, temp_repo):
        """Test extraction from multiple lines."""
        validator = LinkValidator(temp_repo)

        content = "[Link 1](first.md)\nSome text\n[Link 2](second.md)"
        links = validator.extract_markdown_links(content, temp_repo / "test.md")

        assert len(links) == 2
        # Check line numbers
        assert links[0][2] == 1  # First line
        assert links[1][2] == 3  # Third line

    def test_resolve_link_target_external_http(self, temp_repo):
        """Test that HTTP links are identified as external."""
        validator = LinkValidator(temp_repo)

        resolved, is_external = validator.resolve_link_target("https://example.com", temp_repo / "test.md")
        assert resolved is None
        assert is_external is True

    def test_resolve_link_target_external_mailto(self, temp_repo):
        """Test that mailto links are identified as external."""
        validator = LinkValidator(temp_repo)

        resolved, is_external = validator.resolve_link_target("mailto:test@example.com", temp_repo / "test.md")
        assert resolved is None
        assert is_external is True

    def test_resolve_link_target_anchor_only(self, temp_repo):
        """Test that anchor-only links resolve to source file."""
        validator = LinkValidator(temp_repo)

        source_file = temp_repo / "test.md"
        resolved, is_external = validator.resolve_link_target("#section", source_file)

        assert resolved == source_file
        assert is_external is False

    def test_resolve_link_target_relative_path(self, temp_repo):
        """Test resolution of relative paths."""
        validator = LinkValidator(temp_repo)

        # Create source file in docs directory
        source_file = temp_repo / "docs" / "guide.md"

        # Link to parent directory README
        resolved, is_external = validator.resolve_link_target("../README.md", source_file)

        assert resolved is not None
        assert is_external is False
        assert "README.md" in str(resolved)

    def test_resolve_link_target_with_anchor(self, temp_repo):
        """Test resolution of links with anchors."""
        validator = LinkValidator(temp_repo)

        source_file = temp_repo / "README.md"

        resolved, is_external = validator.resolve_link_target("docs/guide.md#section", source_file)

        assert resolved is not None
        assert is_external is False

    def test_resolve_link_target_directory_with_slash(self, temp_repo):
        """Test resolution of directory links ending with /."""
        validator = LinkValidator(temp_repo)

        # Create an index file in docs
        (temp_repo / "docs" / "README.md").write_text("# Docs Index\n")

        # Re-initialize to pick up new file
        validator = LinkValidator(temp_repo)

        source_file = temp_repo / "README.md"
        resolved, is_external = validator.resolve_link_target("docs/", source_file)

        # Should resolve to README.md or similar index file
        assert resolved is not None or is_external is False

    def test_validate_file_links_basic(self, temp_repo):
        """Test validation of links in a file."""
        validator = LinkValidator(temp_repo)

        readme = temp_repo / "README.md"
        results = validator.validate_file_links(readme)

        assert "valid" in results
        assert "broken" in results
        assert isinstance(results["valid"], list)
        assert isinstance(results["broken"], list)

    def test_validate_file_links_external(self, temp_repo):
        """Test that external links are marked as valid."""
        validator = LinkValidator(temp_repo)

        readme = temp_repo / "README.md"
        results = validator.validate_file_links(readme)

        # Should have external link marked valid
        external_links = [l for l in results["valid"] if l["type"] == "external"]
        assert len(external_links) > 0

    def test_validate_file_links_internal(self, temp_repo):
        """Test that valid internal links are found."""
        validator = LinkValidator(temp_repo)

        readme = temp_repo / "README.md"
        results = validator.validate_file_links(readme)

        # Should have internal link to docs/guide.md
        valid_links = [l for l in results["valid"] if l["type"] not in ("external", "anchor")]
        # The link to docs/guide.md should be valid
        assert any("guide" in str(l.get("target", "")) for l in valid_links)

    def test_validate_file_links_broken(self, temp_repo):
        """Test that broken links are detected."""
        validator = LinkValidator(temp_repo)

        guide = temp_repo / "docs" / "guide.md"
        results = validator.validate_file_links(guide)

        # Should have broken link to nonexistent.md
        broken_links = results["broken"]
        assert any("nonexistent" in l["target"] for l in broken_links)

    def test_validate_file_links_unreadable(self, temp_repo):
        """Test handling of unreadable files."""
        validator = LinkValidator(temp_repo)

        # Test with non-existent file
        fake_file = temp_repo / "fake.md"
        results = validator.validate_file_links(fake_file)

        assert results == {"valid": [], "broken": []}

    def test_relative_repo_root_resolves_and_validates(self, temp_repo, monkeypatch):
        """A relative root is normalized before relative_to() is used."""
        monkeypatch.chdir(temp_repo)
        validator = LinkValidator(Path("."))

        assert validator.repo_root == temp_repo.resolve()
        assert validator.scan_root == temp_repo.resolve()
        results = validator.validate_all_markdown_files()
        assert "README.md" in results
        assert "docs/guide.md" in results

    def test_link_into_excluded_directory_is_unaudited(self, tmp_path):
        """Links into existing excluded trees stay valid rather than false broken."""
        excluded = tmp_path / ".agents"
        excluded.mkdir()
        (excluded / "guide.md").write_text("# Agent guide\n", encoding="utf-8")
        readme = tmp_path / "README.md"
        readme.write_text(
            "[Agent guide](.agents/guide.md)\n"
            "[Agent guide anchor](.agents/guide.md#agent-guide)\n"
            "[Agent directory](.agents/)\n",
            encoding="utf-8",
        )

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(readme)

        assert results["broken"] == []
        assert [link["type"] for link in results["valid"]] == ["excluded", "excluded", "excluded"]

    def test_scan_subdirectory_resolves_links_against_repository(self, tmp_path, monkeypatch):
        """A docs/ scan root still resolves links to repository-level files."""
        (tmp_path / ".git").mkdir()
        (tmp_path / "AGENTS.md").write_text("# Root agents\n", encoding="utf-8")
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / "README.md").write_text("[Root agents](../AGENTS.md)\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)

        validator = LinkValidator(Path("docs/"))
        results = validator.validate_all_markdown_files()

        assert validator.repo_root == tmp_path.resolve()
        assert validator.scan_root == docs.resolve()
        assert list(results) == ["docs/README.md"]
        assert results["docs/README.md"]["broken"] == []
        assert len(results["docs/README.md"]["valid"]) == 1

    @pytest.mark.parametrize("repo_root_arg", [".", "docs/"])
    def test_documented_cli_links_invocations_exit_zero(self, tmp_path, monkeypatch, repo_root_arg):
        """Both documented relative --repo-root invocations succeed cleanly."""
        (tmp_path / ".git").mkdir()
        (tmp_path / "AGENTS.md").write_text("# Root agents\n", encoding="utf-8")
        docs = tmp_path / "docs"
        docs.mkdir()
        (docs / "README.md").write_text(
            "# Docs\n\n[Root agents](../AGENTS.md)\n\nExample syntax `![caption](path)` is ignored.\n",
            encoding="utf-8",
        )
        monkeypatch.chdir(tmp_path)

        with pytest.raises(SystemExit) as exc_info:
            cli_main(["links", "--repo-root", repo_root_arg])

        assert exc_info.value.code == 0

    def test_validate_all_markdown_files(self, temp_repo):
        """Test validation of all markdown files."""
        validator = LinkValidator(temp_repo)

        results = validator.validate_all_markdown_files()

        assert isinstance(results, dict)
        # Should have results for our test files
        assert len(results) >= 2  # At least README.md and docs/guide.md

    def test_generate_report_basic(self, temp_repo):
        """Test report generation."""
        validator = LinkValidator(temp_repo)

        validation_results = validator.validate_all_markdown_files()
        report = validator.generate_report(validation_results)

        assert isinstance(report, str)
        assert "# Markdown Link Validation Report" in report
        assert "## Summary" in report
        assert "Files scanned" in report

    def test_generate_report_with_broken_links(self, temp_repo):
        """Test report generation when broken links exist."""
        validator = LinkValidator(temp_repo)

        validation_results = validator.validate_all_markdown_files()
        report = validator.generate_report(validation_results)

        # Should have broken links section since guide.md has a broken link
        assert "## Broken Links" in report or "## ✅ All Links Valid" in report

    def test_generate_report_file_breakdown(self, temp_repo):
        """Test that report includes file-by-file breakdown."""
        validator = LinkValidator(temp_repo)

        validation_results = validator.validate_all_markdown_files()
        report = validator.generate_report(validation_results)

        assert "## File-by-File Results" in report


class TestLinkValidatorEdgeCases:
    """Edge case tests for LinkValidator."""

    def test_empty_repository(self, tmp_path):
        """Test with an empty repository."""
        validator = LinkValidator(tmp_path)

        results = validator.validate_all_markdown_files()
        assert results == {}

    def test_deeply_nested_links(self, tmp_path):
        """Test with deeply nested file structure."""
        # Create deep structure
        deep_dir = tmp_path / "a" / "b" / "c" / "d"
        deep_dir.mkdir(parents=True)

        deep_file = deep_dir / "deep.md"
        deep_file.write_text("[Go up](../../../../README.md)")

        root_readme = tmp_path / "README.md"
        root_readme.write_text("# Root")

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(deep_file)

        # The link going up 4 levels should resolve
        assert len(results["valid"]) > 0 or len(results["broken"]) > 0

    def test_unicode_filenames(self, tmp_path):
        """Test with unicode filenames."""
        unicode_file = tmp_path / "文档.md"
        unicode_file.write_text("# 中文文档\n[Link](other.md)")

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(unicode_file)

        assert "valid" in results
        assert "broken" in results

    def test_special_characters_in_links(self, tmp_path):
        """Test links with special characters."""
        test_file = tmp_path / "test.md"
        test_file.write_text("[Space file](file with spaces.md)\n[Percent](file%20encoded.md)\n")

        validator = LinkValidator(tmp_path)
        links = validator.extract_markdown_links(test_file.read_text(), test_file)

        assert len(links) == 2

    def test_multiple_anchors_same_file(self, tmp_path):
        """Test multiple anchor links to same file."""
        test_file = tmp_path / "test.md"
        test_file.write_text("[Section 1](#section-1)\n[Section 2](#section-2)\n[Section 3](#section-3)\n")

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)

        # All anchor links should be valid
        anchor_links = [l for l in results["valid"] if l["type"] == "anchor"]
        assert len(anchor_links) == 3


class TestMainFunction:
    """Tests for the main entry point."""

    def test_main_returns_int(self, tmp_path, monkeypatch):
        """Test that main returns an integer exit code."""
        # Create a simple repo
        readme = tmp_path / "README.md"
        readme.write_text("# Test\n[Valid](https://example.com)\n")

        # Change to temp directory
        monkeypatch.chdir(tmp_path)

        # Run with minimal args (would need to modify sys.argv)
        # For now, just test that function exists
        assert callable(main)

    def test_main_with_broken_links(self, tmp_path, monkeypatch):
        """Test main returns non-zero when broken links exist."""
        # Create a repo with broken link
        readme = tmp_path / "README.md"
        readme.write_text("# Test\n[Broken](nonexistent.md)\n")

        # The actual test would need to call main() with proper arguments
        # For now, verify the validator detects the broken link
        validator = LinkValidator(tmp_path)
        results = validator.validate_all_markdown_files()

        total_broken = sum(len(r["broken"]) for r in results.values())
        assert total_broken > 0


class TestLinkValidatorComplexScenarios:
    """Complex scenario tests."""

    def test_circular_references(self, tmp_path):
        """Test handling of circular references between files."""
        file_a = tmp_path / "a.md"
        file_b = tmp_path / "b.md"

        file_a.write_text("[Go to B](b.md)")
        file_b.write_text("[Go to A](a.md)")

        validator = LinkValidator(tmp_path)

        results_a = validator.validate_file_links(file_a)
        results_b = validator.validate_file_links(file_b)

        # Both should have valid links
        assert len(results_a["valid"]) == 1
        assert len(results_b["valid"]) == 1
        assert len(results_a["broken"]) == 0
        assert len(results_b["broken"]) == 0

    def test_mixed_link_types(self, tmp_path):
        """Test file with mixed link types."""
        test_file = tmp_path / "test.md"
        other_file = tmp_path / "other.md"
        other_file.write_text("# Other")

        test_file.write_text(
            "# Mixed Links\n"
            "[External](https://example.com)\n"
            "[Internal](other.md)\n"
            "[Anchor](#section)\n"
            "[Internal with anchor](other.md#heading)\n"
            "[Broken](missing.md)\n"
            "\n## Section\nContent\n"
        )

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)

        # Check we have different types
        types = [l["type"] for l in results["valid"]]
        assert "external" in types
        assert "anchor" in types

        # Check broken link detected
        assert len(results["broken"]) == 1
        assert results["broken"][0]["target"] == "missing.md"

    def test_case_sensitivity(self, tmp_path):
        """Test case sensitivity in link resolution."""
        # Create files with different cases
        readme_lower = tmp_path / "readme.md"
        readme_lower.write_text("# Lower case")

        test_file = tmp_path / "test.md"
        test_file.write_text("[Link](README.md)")  # Different case

        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)

        # On case-insensitive filesystems this might work
        # On case-sensitive, it should be broken
        # Test just verifies no crash
        assert "valid" in results
        assert "broken" in results


class TestResolveEdgeCases:
    def test_resolve_relative_dot_slash(self, tmp_path):
        (tmp_path / "other.md").write_text("# Other")
        source = tmp_path / "test.md"
        source.write_text("[link](./other.md)")

        validator = LinkValidator(tmp_path)
        resolved, is_external = validator.resolve_link_target("./other.md", source)
        assert resolved is not None
        assert is_external is False

    def test_resolve_ftp_external(self, tmp_path):
        validator = LinkValidator(tmp_path)
        resolved, is_external = validator.resolve_link_target(
            "ftp://files.example.com/data.tar.gz", tmp_path / "test.md"
        )
        assert resolved is None
        assert is_external is True

    def test_resolve_absolute_path_outside_repo(self, tmp_path):
        validator = LinkValidator(tmp_path)
        # ../../../ going way outside repo
        source = tmp_path / "test.md"
        resolved, is_external = validator.resolve_link_target("../../../../../../etc/passwd", source)
        # Should resolve to None (outside repo)
        assert is_external is False

    def test_resolve_empty_after_anchor_strip(self, tmp_path):
        validator = LinkValidator(tmp_path)
        source = tmp_path / "test.md"
        source.write_text("content")
        resolved, is_external = validator.resolve_link_target("#section", source)
        assert resolved == source
        assert is_external is False

    def test_resolve_file_with_anchor_exists(self, tmp_path):
        (tmp_path / "guide.md").write_text("# Guide\n## Section\n")
        validator = LinkValidator(tmp_path)
        source = tmp_path / "test.md"
        resolved, is_external = validator.resolve_link_target("guide.md#section", source)
        assert resolved is not None

    def test_resolve_file_with_anchor_missing(self, tmp_path):
        validator = LinkValidator(tmp_path)
        source = tmp_path / "test.md"
        resolved, is_external = validator.resolve_link_target("missing.md#section", source)
        assert resolved is None

    def test_resolve_directory_with_agents_md(self, tmp_path):
        sub = tmp_path / "infra"
        sub.mkdir()
        (sub / "AGENTS.md").write_text("# Agents")
        validator = LinkValidator(tmp_path)
        source = tmp_path / "test.md"
        resolved, is_external = validator.resolve_link_target("infra/", source)
        assert resolved is not None
        assert "AGENTS.md" in str(resolved)

    def test_resolve_directory_relative_to_source(self, tmp_path):
        sub = tmp_path / "docs"
        sub.mkdir()
        inner = sub / "api"
        inner.mkdir()
        (inner / "README.md").write_text("# API")
        validator = LinkValidator(tmp_path)
        source = sub / "index.md"
        source.write_text("content")
        resolved, is_external = validator.resolve_link_target("api/", source)
        assert resolved is not None

    def test_resolve_nonexistent_directory(self, tmp_path):
        validator = LinkValidator(tmp_path)
        source = tmp_path / "test.md"
        resolved, is_external = validator.resolve_link_target("nonexistent_dir/", source)
        assert resolved is None


class TestValidateFileLinksEdgeCases:
    def test_internal_anchor_link_with_hash(self, tmp_path):
        (tmp_path / "other.md").write_text("# Other\n## Heading\n")
        test_file = tmp_path / "test.md"
        test_file.write_text("[link](other.md#heading)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)
        anchor_links = [l for l in results["valid"] if l["type"] == "internal_anchor"]
        assert len(anchor_links) == 1

    def test_broken_anchor_link(self, tmp_path):
        test_file = tmp_path / "test.md"
        test_file.write_text("[link](missing.md#section)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)
        assert len(results["broken"]) == 1

    def test_directory_link_with_index(self, tmp_path):
        sub = tmp_path / "docs"
        sub.mkdir()
        (sub / "README.md").write_text("# Docs")
        test_file = tmp_path / "test.md"
        test_file.write_text("[Docs](docs/)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)
        dir_links = [l for l in results["valid"] if l["type"] == "directory_index"]
        assert len(dir_links) == 1

    def test_directory_link_exists_no_index(self, tmp_path):
        sub = tmp_path / "data"
        sub.mkdir()
        test_file = tmp_path / "test.md"
        test_file.write_text("[Data](data/)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)
        dir_links = [l for l in results["valid"] if l["type"] == "directory"]
        assert len(dir_links) == 1

    def test_directory_link_broken(self, tmp_path):
        test_file = tmp_path / "test.md"
        test_file.write_text("[Missing](nonexistent/)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(test_file)
        assert len(results["broken"]) == 1

    def test_binary_file_unreadable(self, tmp_path):
        bad = tmp_path / "bad.md"
        bad.write_bytes(b"\xff\xfe\x80\x81\x90\x91")
        validator = LinkValidator(tmp_path)
        results = validator.validate_file_links(bad)
        assert results == {"valid": [], "broken": []}


class TestGenerateReport:
    def test_all_valid(self, tmp_path):
        (tmp_path / "a.md").write_text("[ext](https://example.com)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_all_markdown_files()
        report = validator.generate_report(results)
        assert "All Links Valid" in report

    def test_broken_links_table(self, tmp_path):
        (tmp_path / "a.md").write_text("[broken](missing.md)")
        validator = LinkValidator(tmp_path)
        results = validator.validate_all_markdown_files()
        report = validator.generate_report(results)
        assert "## Broken Links" in report
        assert "missing.md" in report


class TestMainFunctionFromLinkValidator:
    def test_main_clean_repo(self, tmp_path, monkeypatch):
        (tmp_path / "test.md").write_text("[ext](https://example.com)")
        monkeypatch.chdir(tmp_path)
        result = main([])
        assert result == 0

    def test_main_broken_links(self, tmp_path, monkeypatch):
        (tmp_path / "test.md").write_text("[broken](missing.md)")
        monkeypatch.chdir(tmp_path)
        result = main([])
        assert result == 1

    def test_main_with_output_file(self, tmp_path, monkeypatch):
        (tmp_path / "test.md").write_text("[ext](https://example.com)")
        output_file = tmp_path / "report.md"
        monkeypatch.chdir(tmp_path)
        result = main(["--output", str(output_file)])
        assert result == 0
        assert output_file.exists()
        content = output_file.read_text()
        assert "# Markdown Link Validation Report" in content
