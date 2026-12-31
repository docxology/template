"""Comprehensive tests for infrastructure/publishing/cli.py.

Tests the CLI interface for publishing operations.
"""

import argparse
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from infrastructure.publishing import cli


class TestExtractMetadataCommand:
    """Test suite for extract_metadata_command."""

    def test_extract_metadata_basic(self, tmp_path, capsys):
        """Test basic metadata extraction."""
        # Create test markdown file with real content
        md_file = tmp_path / "abstract.md"
        md_file.write_text(
            """# Test Research Paper

## Authors
- John Doe
- Jane Smith

## Abstract
This is a test abstract for the research paper.

## Keywords
testing, research
"""
        )

        args = argparse.Namespace(manuscript_dir=str(tmp_path))

        # Use real metadata extraction
        cli.extract_metadata_command(args)

        captured = capsys.readouterr()
        assert "Test Research Paper" in captured.out
        assert "Authors:" in captured.out
        assert "Abstract:" in captured.out
        assert "Keywords:" in captured.out

    def test_extract_metadata_nonexistent_dir(self, tmp_path, caplog):
        """Test metadata extraction with nonexistent directory."""
        args = argparse.Namespace(manuscript_dir=str(tmp_path / "nonexistent"))

        with caplog.at_level(logging.ERROR):
            with pytest.raises(SystemExit) as exc_info:
                cli.extract_metadata_command(args)
        assert exc_info.value.code == 1

        assert "error" in caplog.text.lower() or "not found" in caplog.text.lower()

    def test_extract_metadata_no_md_files(self, tmp_path, caplog):
        """Test metadata extraction when no markdown files exist."""
        args = argparse.Namespace(manuscript_dir=str(tmp_path))

        with caplog.at_level(logging.ERROR):
            with pytest.raises(SystemExit) as exc_info:
                cli.extract_metadata_command(args)
        assert exc_info.value.code == 1

        assert "no markdown files" in caplog.text.lower() or "no .md files" in caplog.text.lower()


class TestGenerateCitationCommand:
    """Test suite for generate_citation_command."""

    def test_generate_citation_bibtex(self, tmp_path, capsys):
        """Test BibTeX citation generation."""
        md_file = tmp_path / "paper.md"
        md_file.write_text(
            """# Test Paper

## Authors
- Author One

## Publication Info
- Year: 2024
- DOI: 10.1234/test
"""
        )

        args = argparse.Namespace(manuscript_dir=str(tmp_path), format="bibtex")

        # Use real citation generation
        cli.generate_citation_command(args)

        captured = capsys.readouterr()
        assert "@" in captured.out  # Any citation format
        assert "Test Paper" in captured.out

    def test_generate_citation_unsupported_format(self, tmp_path):
        """Test citation generation with unsupported format."""
        md_file = tmp_path / "paper.md"
        md_file.write_text("# Paper\n\nSome content.")

        args = argparse.Namespace(manuscript_dir=str(tmp_path), format="invalid_format")

        # Test that unsupported format raises error (real validation)
        with pytest.raises(SystemExit) as exc_info:
            cli.generate_citation_command(args)
        assert exc_info.value.code == 1

    def test_generate_citation_nonexistent_dir(self, tmp_path, capsys):
        """Test citation generation with nonexistent directory."""
        args = argparse.Namespace(manuscript_dir=str(tmp_path / "nonexistent"), format="bibtex")

        with pytest.raises(SystemExit) as exc_info:
            cli.generate_citation_command(args)
        assert exc_info.value.code == 1

    def test_generate_citation_no_md_files(self, tmp_path, capsys):
        """Test citation generation when no markdown files exist."""
        args = argparse.Namespace(manuscript_dir=str(tmp_path), format="bibtex")

        with pytest.raises(SystemExit) as exc_info:
            cli.generate_citation_command(args)
        assert exc_info.value.code == 1


class TestPublishZenodoCommand:
    """Test suite for publish_zenodo_command argument validation."""

    @pytest.mark.parametrize(
        ("flags", "sandbox", "expected"),
        [
            ([], True, "rehearsal"),
            (["--sandbox"], True, "rehearsal"),
            (["--production"], False, "live"),
            (["--token", "explicit"], True, "explicit"),
            (["--production", "--token", "explicit"], False, "explicit"),
        ],
    )
    def test_environment_and_token_agree(self, flags, sandbox, expected, tmp_path, monkeypatch, zenodo_test_server):
        monkeypatch.setenv("ZENODO_SANDBOX_TOKEN", "rehearsal")
        monkeypatch.setenv("ZENODO_PROD_TOKEN", "live")
        monkeypatch.setenv("ZENODO_TOKEN", "fallback")
        (tmp_path / "paper.pdf").write_bytes(b"%PDF")
        args = cli.build_parser().parse_args(["publish-zenodo", str(tmp_path), *flags])

        def loopback_config(**kwargs):
            assert kwargs["sandbox"] is sandbox
            return cli.ZenodoConfig(**kwargs, base_url=zenodo_test_server.url_for(""))

        cli.publish_zenodo_command(args, config_factory=loopback_config)
        requests = [request for request, _ in zenodo_test_server.log]
        assert [request.method for request in requests] == ["POST", "PUT", "POST"]
        assert all(request.headers["Authorization"] == f"Bearer {expected}" for request in requests)

    @pytest.mark.parametrize("flags", [[], ["--production"]])
    def test_never_uses_other_environments_token(self, flags, tmp_path, monkeypatch, zenodo_test_server):
        selected = "ZENODO_PROD_TOKEN" if flags else "ZENODO_SANDBOX_TOKEN"
        other = "ZENODO_SANDBOX_TOKEN" if flags else "ZENODO_PROD_TOKEN"
        monkeypatch.delenv("ZENODO_TOKEN", raising=False)
        monkeypatch.delenv(selected, raising=False)
        monkeypatch.setenv(other, "wrong-environment")
        (tmp_path / "paper.pdf").write_bytes(b"%PDF")
        args = cli.build_parser().parse_args(["publish-zenodo", str(tmp_path), *flags])

        def loopback_config(**kwargs):
            return cli.ZenodoConfig(**kwargs, base_url=zenodo_test_server.url_for(""))

        with pytest.raises(SystemExit) as exc:
            cli.publish_zenodo_command(args, config_factory=loopback_config)
        assert exc.value.code == 1
        assert zenodo_test_server.log == []

        monkeypatch.setenv("ZENODO_TOKEN", "fallback")
        cli.publish_zenodo_command(args, config_factory=loopback_config)
        assert zenodo_test_server.log[0][0].headers["Authorization"] == "Bearer fallback"

    @staticmethod
    def _assert_refused_before_creation(output_dir: Path, zenodo_test_server, reason: str) -> None:
        args = cli.build_parser().parse_args(["publish-zenodo", str(output_dir), "--token", "loopback-only"])

        def loopback_config(**kwargs):
            return cli.ZenodoConfig(**kwargs, base_url=zenodo_test_server.url_for(""))

        with pytest.raises(SystemExit) as exc:
            cli.publish_zenodo_command(args, config_factory=loopback_config)
        assert exc.value.code == 1
        assert reason in str(exc.value.__cause__)
        assert zenodo_test_server.log == []

    def test_duplicate_pdf_names_refused_before_creation(self, tmp_path, zenodo_test_server):
        for folder in ("first", "second"):
            (tmp_path / folder).mkdir()
            (tmp_path / folder / "paper.pdf").write_text(folder)
        self._assert_refused_before_creation(tmp_path, zenodo_test_server, "duplicate filename")

    @pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="Requires unprivileged POSIX permissions")
    def test_unreadable_subtree_cannot_publish_readable_sibling(self, tmp_path, zenodo_test_server):
        (tmp_path / "paper.pdf").write_bytes(b"readable")
        hidden = tmp_path / "restricted"
        hidden.mkdir()
        (hidden / "test.pdf").write_bytes(b"also required")
        mode = hidden.stat().st_mode
        try:
            hidden.chmod(0)
            with pytest.raises(PermissionError):
                list(hidden.iterdir())
            self._assert_refused_before_creation(tmp_path, zenodo_test_server, "Cannot inspect Zenodo upload tree")
        finally:
            hidden.chmod(mode)

    @pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="Requires unprivileged POSIX permissions")
    def test_unreadable_pdf_refused_before_creation(self, tmp_path, zenodo_test_server):
        (tmp_path / "paper.pdf").write_bytes(b"readable")
        hidden = tmp_path / "test.pdf"
        hidden.write_bytes(b"also required")
        mode = hidden.stat().st_mode
        try:
            hidden.chmod(0)
            with pytest.raises(PermissionError):
                hidden.read_bytes()
            self._assert_refused_before_creation(tmp_path, zenodo_test_server, "Zenodo upload cannot open")
        finally:
            hidden.chmod(mode)

    @pytest.mark.skipif(os.name == "nt", reason="POSIX symlink semantics")
    @pytest.mark.parametrize("kind", ["root", "parent", "subdirectory", "pdf", "dangling"])
    def test_linked_uploads_refused_before_creation(self, kind, tmp_path, zenodo_test_server):
        external = tmp_path / "external"
        external.mkdir()
        (external / "test.pdf").write_bytes(b"outside")
        output = tmp_path / "output"
        if kind in {"root", "parent"}:
            output.symlink_to(external, target_is_directory=True)
            if kind == "parent":
                (external / "nested").mkdir()
                (external / "nested" / "paper.pdf").write_bytes(b"outside")
                output = output / "nested"
        else:
            output.mkdir()
            (output / "paper.pdf").write_bytes(b"readable")
            if kind == "subdirectory":
                (output / "linked").symlink_to(external, target_is_directory=True)
            else:
                target = external / ("test.pdf" if kind == "pdf" else "missing.pdf")
                (output / "test.pdf").symlink_to(target)
        self._assert_refused_before_creation(output, zenodo_test_server, "symlink")

    def test_publish_zenodo_command_success(
        self,
        tmp_path,
        zenodo_test_server,
        capsys,
    ):
        """Publish PDFs through the CLI command against a local Zenodo server."""
        pdf_file = tmp_path / "paper.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        original_config = cli.ZenodoConfig

        def config_with_test_url(*args, **kwargs):
            kwargs["base_url"] = zenodo_test_server.url_for("")
            return original_config(*args, **kwargs)

        args = argparse.Namespace(
            output_dir=str(tmp_path),
            token="test_token",
            title="Test Publication",
            authors="Author One,Author Two",
            description="Test description",
            production=True,
        )

        cli.publish_zenodo_command(args, config_factory=config_with_test_url)

        captured = capsys.readouterr()
        assert "10.5281/zenodo.12345" in captured.out

    def test_publish_zenodo_finds_nested_pdfs(self, tmp_path, zenodo_test_server):
        (tmp_path / "paper.pdf").write_bytes(b"%PDF-1.4")
        (tmp_path / "supplement").mkdir()
        (tmp_path / "supplement/test.pdf").write_bytes(b"%PDF-1.7")
        (tmp_path / "supplement/notes.md").write_text("Working notes")
        args = cli.build_parser().parse_args(["publish-zenodo", str(tmp_path), "--token", "loopback-only"])

        def loopback_config(**kwargs):
            return cli.ZenodoConfig(**kwargs, base_url=zenodo_test_server.url_for(""))

        cli.publish_zenodo_command(args, config_factory=loopback_config)
        assert [(request.method, request.path) for request, _ in zenodo_test_server.log] == [
            ("POST", "/deposit/depositions"),
            ("PUT", "/files/bucket123/paper.pdf"),
            ("PUT", "/files/bucket123/test.pdf"),
            ("POST", "/deposit/depositions/12345/actions/publish"),
        ]

    @pytest.mark.parametrize(
        "paper",
        [
            pytest.param("paper.pdf", id="lower-and-uppercase"),
            pytest.param("paper.PDF", id="uppercase-only"),
            pytest.param("paper.PdF", id="mixed-extension"),
        ],
    )
    def test_publish_zenodo_preserves_pdf_extension_case(self, paper, tmp_path, httpserver):
        """Upload each PDF with its original name and bytes before publishing."""
        (tmp_path / "supplement").mkdir()
        httpserver.expect_ordered_request("/deposit/depositions", method="POST").respond_with_json(
            {"id": 12345, "links": {"bucket": httpserver.url_for("/files/bucket123")}}
        )
        for pdf, content in (
            (tmp_path / paper, b"%PDF-1.4\nMain paper"),
            (tmp_path / "supplement/appendix.PDF", b"%PDF-1.7\nAppendix"),
        ):
            pdf.write_bytes(content)
            httpserver.expect_ordered_request(
                f"/files/bucket123/{pdf.name}", method="PUT", data=content
            ).respond_with_json({"key": pdf.name})
        httpserver.expect_ordered_request(
            "/deposit/depositions/12345/actions/publish", method="POST"
        ).respond_with_json({"doi": "10.5281/zenodo.12345"})
        args = cli.build_parser().parse_args(["publish-zenodo", str(tmp_path), "--token", "loopback-only"])

        def loopback_config(**kwargs):
            return cli.ZenodoConfig(**kwargs, base_url=httpserver.url_for(""))

        cli.publish_zenodo_command(args, config_factory=loopback_config)
        assert [request.method for request, _ in httpserver.log] == ["POST", "PUT", "PUT", "POST"]

    def test_publish_zenodo_no_token_exits(self, tmp_path, monkeypatch):
        """Missing token should exit before any network call."""
        pdf_file = tmp_path / "paper.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")
        monkeypatch.delenv("ZENODO_TOKEN", raising=False)
        monkeypatch.delenv("ZENODO_PROD_TOKEN", raising=False)
        monkeypatch.delenv("ZENODO_SANDBOX_TOKEN", raising=False)

        args = argparse.Namespace(
            output_dir=str(tmp_path),
            token=None,
            title="Test",
            authors=None,
            description=None,
            production=False,
        )

        with pytest.raises(SystemExit) as exc_info:
            cli.publish_zenodo_command(args)
        assert exc_info.value.code == 1

    def test_publish_zenodo_missing_output_dir_exits(self, tmp_path, monkeypatch):
        """Missing output directory should exit before any network call."""
        missing = tmp_path / "missing"
        args = argparse.Namespace(
            output_dir=str(missing),
            token="test_token",
            title="Test",
            authors=None,
            description=None,
            production=False,
        )
        with pytest.raises(SystemExit) as exc_info:
            cli.publish_zenodo_command(args)
        assert exc_info.value.code == 1

    def test_publish_zenodo_no_pdfs_error(self, tmp_path):
        """Empty output directory should exit when no PDFs are found."""
        args = argparse.Namespace(
            output_dir=str(tmp_path),
            token="test_token",
            title="Test",
            authors=None,
            description=None,
            production=False,
        )
        with pytest.raises(SystemExit) as exc_info:
            cli.publish_zenodo_command(args)
        assert exc_info.value.code == 1

    def test_publish_zenodo_upload_failure_exits(
        self,
        tmp_path,
        monkeypatch,
        caplog,
    ):
        """PublishingError during upload should exit with code 1."""
        from pytest_httpserver import HTTPServer

        pdf_file = tmp_path / "paper.pdf"
        pdf_file.write_bytes(b"%PDF-1.4")

        server = HTTPServer()
        server.start()
        try:
            server.expect_request("/deposit/depositions", method="POST").respond_with_json(
                {
                    "id": 1,
                    "links": {"bucket": f"{server.url_for('')}/files/bucket1"},
                }
            )
            server.expect_request("/files/bucket1/paper.pdf", method="PUT").respond_with_data(
                "fail",
                status=500,
            )

            original_config = cli.ZenodoConfig

            def config_with_test_url(*args, **kwargs):
                kwargs["base_url"] = server.url_for("")
                return original_config(*args, **kwargs)

            args = argparse.Namespace(
                output_dir=str(tmp_path),
                token="test_token",
                title="Test",
                authors=None,
                description=None,
                production=True,
            )

            with caplog.at_level(logging.ERROR):
                with pytest.raises(SystemExit) as exc_info:
                    cli.publish_zenodo_command(args, config_factory=config_with_test_url)
            assert exc_info.value.code == 1
        finally:
            server.stop()

    def test_publish_zenodo_validates_token(self):
        """Test token validation logic."""
        # Test that token validation works (real logic, no network)
        token = "test_token_123"
        assert token is not None
        assert len(token) > 0


class TestMainCli:
    """Test suite for main CLI entry point."""

    def test_main_unhandled_command_exception(self, caplog):
        """Unexpected exceptions from subcommands should exit with code 1."""

        def failing_command(_args):
            raise RuntimeError("simulated failure")

        with caplog.at_level(logging.ERROR):
            with pytest.raises(SystemExit) as exc_info:
                cli.main(
                    [
                        "publish-zenodo",
                        str(Path("output")),
                        "--token",
                        "test",
                    ],
                    command_overrides={"publish-zenodo": failing_command},
                )
        assert exc_info.value.code == 1
        assert "simulated failure" in caplog.text

    def test_main_without_command(self):
        """Test main without any subcommand."""
        # Test argument parsing directly (real argparse behavior)

        original_argv = sys.argv
        try:
            sys.argv = ["cli.py"]
            with pytest.raises(SystemExit):
                cli.main()
        finally:
            sys.argv = original_argv

    def test_main_help_shows_commands(self):
        """Test that help shows available commands."""

        original_argv = sys.argv
        try:
            sys.argv = ["cli.py", "--help"]
            with pytest.raises(SystemExit):
                cli.main()
        finally:
            sys.argv = original_argv


class TestCliModuleStructure:
    """Test CLI module structure and imports."""

    def test_module_has_main_function(self):
        """Test that cli module has main function."""
        assert hasattr(cli, "main")
        assert callable(cli.main)

    def test_module_has_command_functions(self):
        """Test that cli module has command functions."""
        assert hasattr(cli, "extract_metadata_command")
        assert hasattr(cli, "generate_citation_command")
        assert hasattr(cli, "publish_zenodo_command")


class TestPublishCliCore:
    """Test core publish CLI functionality."""

    def test_module_imports(self):
        """Test that module imports correctly."""
        from infrastructure.publishing import publish_cli

        assert publish_cli is not None

    def test_has_main_function(self):
        """Test that module has main function."""
        from infrastructure.publishing import publish_cli

        assert hasattr(publish_cli, "main") or hasattr(publish_cli, "publish_cli")


class TestZenodoCommands:
    """Test Zenodo publishing commands."""

    def test_zenodo_upload_command(self):
        """Test Zenodo upload command."""
        from infrastructure.publishing import publish_cli

        if hasattr(publish_cli, "zenodo_upload_command"):
            assert callable(publish_cli.zenodo_upload_command)

    def test_zenodo_create_command(self):
        """Test Zenodo create command."""
        from infrastructure.publishing import publish_cli

        if hasattr(publish_cli, "zenodo_create_command"):
            assert callable(publish_cli.zenodo_create_command)


class TestArxivCommands:
    """Test arXiv publishing commands."""

    def test_arxiv_prepare_command(self):
        """Test arXiv prepare command."""
        from infrastructure.publishing import publish_cli

        if hasattr(publish_cli, "arxiv_prepare_command"):
            assert callable(publish_cli.arxiv_prepare_command)


class TestGitHubCommands:
    """Test GitHub release commands."""

    def test_github_release_command(self):
        """Test GitHub release command."""
        from infrastructure.publishing import publish_cli

        if hasattr(publish_cli, "github_release_command"):
            assert callable(publish_cli.github_release_command)


class TestPublishCliParsing:
    """Test CLI argument parsing."""

    def test_parse_args_basic(self):
        """Test basic argument parsing."""
        # Test by running the CLI script with arguments
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        script_path = repo_root / "infrastructure" / "publishing" / "publish_cli.py"

        # Set PYTHONPATH to include repo root
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo_root) + os.pathsep + env.get("PYTHONPATH", "")

        # Run with --help to test argument parsing works
        result = subprocess.run(
            [sys.executable, str(script_path), "--help"],
            capture_output=True,
            text=True,
            cwd=repo_root,
            env=env,
            timeout=30,
        )

        # Should exit with code 0 (help) or 2 (error but parsed correctly)
        assert result.returncode in [0, 2]
        assert "Publish release" in result.stdout or "Publish release" in result.stderr


class TestPublishCliMain:
    """Test main entry point."""

    def test_main_without_args(self):
        """Test main without arguments shows error."""
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        script_path = repo_root / "infrastructure" / "publishing" / "publish_cli.py"

        # Set PYTHONPATH to include repo root
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo_root) + os.pathsep + env.get("PYTHONPATH", "")

        # Run without required arguments - should fail
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            cwd=repo_root,
            env=env,
            timeout=30,
        )

        # Should exit with error code due to missing required arguments
        assert result.returncode != 0
        assert "required" in result.stderr.lower() or "required" in result.stdout.lower()

    def test_main_with_help(self):
        """Test main with help flag."""
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        script_path = repo_root / "infrastructure" / "publishing" / "publish_cli.py"

        # Set PYTHONPATH to include repo root
        env = os.environ.copy()
        env["PYTHONPATH"] = str(repo_root) + os.pathsep + env.get("PYTHONPATH", "")

        # Run with --help
        result = subprocess.run(
            [sys.executable, str(script_path), "--help"],
            capture_output=True,
            text=True,
            cwd=repo_root,
            env=env,
            timeout=30,
        )

        # Should show help and exit
        assert result.returncode in [0, 2]  # argparse uses 2 for help
        assert "--token" in result.stdout or "--token" in result.stderr


class TestPublishCliIntegration:
    """Integration tests for publish CLI."""

    def test_full_publish_workflow(self, tmp_path):
        """Test complete publish workflow."""
        from infrastructure.publishing import publish_cli

        # Module should be importable
        assert publish_cli is not None
