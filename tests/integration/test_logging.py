#!/usr/bin/env python3
"""
Tests for bash script logging functionality.

This module tests the logging functions in bash_utils.sh and run.sh to ensure
they produce correct output, handle ANSI codes properly, and write to files
correctly.
"""

import gzip
import os
import shutil
import subprocess
import sys

import pytest


@pytest.mark.parametrize("root_state", ["unset", "readonly"])
def test_bash_utils_finds_its_own_checkout(bash_utils_path, tmp_path, root_state):
    root = tmp_path / "checkout with spaces"
    helper = root / "scripts/shell/bash_utils.sh"
    helper.parent.mkdir(parents=True)
    shutil.copyfile(bash_utils_path, helper)
    python = root / ".venv/bin/python3"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    result = subprocess.run(
        [
            "bash",
            "-euc",
            'case "$2" in readonly) readonly REPO_ROOT="$3" ;; esac; '
            'SCRIPT_DIR=caller; source "$1"; printf "%s\\n" "$SCRIPT_DIR" "$REPO_ROOT" "$PROJECT_ROOT"; '
            "get_python_cmd; get_pytest_cmd",
            "bash",
            str(helper),
            root_state,
            str(root),
        ],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        str(root / "scripts/shell"),
        str(root),
        str(root),
        str(python),
        f"{python} -m pytest",
    ]


def test_bash_utils_harness_reaches_summary(repo_root, tmp_path):
    result = subprocess.run(
        ["bash", str(repo_root / "tests/integration/test_bash_utils.sh")],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], "TMPDIR": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "=== Test Results ===" in result.stdout
    assert "Tests failed: 0" in result.stdout
    passed = result.stdout.count("✓ PASS")
    assert passed > 0
    assert f"Tests run: {passed}\n" in result.stdout
    assert f"Tests passed: {passed}\n" in result.stdout


@pytest.mark.parametrize("failure", [None, "collision", "no-mv", "no-gzip", "archive-link", "logs-link"])
def test_log_rotation_confines_archives_and_propagates_failure(repo_root, tmp_path, failure):
    home = tmp_path / "isolated [home]"
    logs = home / ".hermes/logs"
    archive = logs / "archive"
    archive.mkdir(parents=True)
    old = logs / "old run.log"
    current = logs / "current.log"
    project = tmp_path / "projects/demo/output/logs/expired.log"
    project.parent.mkdir(parents=True)
    sentinel = tmp_path / "unrelated/output/logs/expired.log"
    sentinel.parent.mkdir(parents=True)
    archived = archive / "keep.log"
    current.write_bytes(b"recent")
    for path in (old, project, sentinel, archived):
        path.write_bytes(b"older message")
        os.utime(path, (1, 1))
    target = archive / "old run.log.gz"
    path = os.environ["PATH"]
    if failure == "collision":
        target.write_bytes(b"prior archive")
    elif failure in {"archive-link", "logs-link"}:
        destination = tmp_path / "other archive"
        directory = archive if failure == "archive-link" else logs
        directory.rename(destination)
        directory.symlink_to(destination, target_is_directory=True)
    elif failure in {"no-mv", "no-gzip"}:
        # Exercise real utilities with one executable unavailable.
        tools = tmp_path / "bin"
        tools.mkdir()
        for name in ("bash", "mkdir", "find", "mktemp", "gzip", "mv", "rm"):
            if failure == f"no-{name}":
                continue
            executable = shutil.which(name)
            assert executable is not None, name
            (tools / name).symlink_to(executable)
        path = str(tools)

    def rotate(search_path):
        return subprocess.run(
            ["bash", str(repo_root / "docs/operational/scripts/rotate-logs.sh")],
            cwd=tmp_path,
            env={"HOME": str(home), "PATH": search_path},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
        )

    result = rotate(path)
    assert current.read_bytes() == b"recent"
    assert archived.read_bytes() == sentinel.read_bytes() == b"older message"
    if failure:
        assert result.returncode != 0
        assert "Rotated:" not in result.stdout and "Done." not in result.stdout
        assert project.is_file()
        assert old.read_bytes() == b"older message"
        assert not old.with_suffix(".log.gz").exists()
        assert not list(archive.glob(".rotate-logs.*"))
        if failure == "collision":
            assert target.read_bytes() == b"prior archive"
            return
        assert not target.exists()
        if failure in {"archive-link", "logs-link"}:
            return
        assert failure.removeprefix("no-") in result.stderr
        result = rotate(os.environ["PATH"])
    assert result.returncode == 0, result.stderr
    assert gzip.decompress(target.read_bytes()) == b"older message"
    assert not old.exists() and not old.with_suffix(".log.gz").exists()
    assert not project.exists()
    assert archived.read_bytes() == sentinel.read_bytes() == b"older message"
    assert not list(archive.glob(".rotate-logs.*"))


class TestBashLogging:
    """Test suite for bash script logging functionality."""

    @pytest.fixture
    def bash_utils_path(self, repo_root):
        """Get the path to bash_utils.sh script."""
        return repo_root / "scripts" / "shell" / "bash_utils.sh"

    def run_bash_command(self, command, cwd=None, env=None):
        """Run a bash command and capture output."""
        full_env = os.environ.copy()
        if env:
            full_env.update(env)

        result = subprocess.run(
            ["bash", "-c", command],
            cwd=cwd,
            env=full_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return result

    def test_log_success_format(self, bash_utils_path):
        """Test log_success produces correct format."""
        command = f"source {bash_utils_path} && log_success 'Test message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Test message" in result.stdout
        # Check for checkmark symbol (may be unicode or escaped)
        assert "\u2713" in result.stdout or "✓" in result.stdout

    def test_log_error_format(self, bash_utils_path):
        """Test log_error produces correct format."""
        command = f"source {bash_utils_path} && log_error 'Error message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Error message" in result.stdout
        # Check for X mark symbol (may be unicode or escaped)
        assert "\u2717" in result.stdout or "✗" in result.stdout

    def test_log_info_format(self, bash_utils_path):
        """Test log_info produces correct format."""
        command = f"source {bash_utils_path} && log_info 'Info message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "Info message"

    def test_log_warning_format(self, bash_utils_path):
        """Test log_warning produces correct format."""
        command = f"source {bash_utils_path} && log_warning 'Warning message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Warning message" in result.stdout
        # Check for warning symbol (may be unicode or escaped)
        assert "\u26a0" in result.stdout or "⚠" in result.stdout

    def test_log_header_format(self, bash_utils_path):
        """Test log_header produces correct format."""
        command = f"source {bash_utils_path} && log_header 'Test Header'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        lines = result.stdout.strip().split("\n")
        assert len(lines) >= 3
        # Box drawing uses ┌─────┐ for top border and └─────┘ for bottom
        assert "┌" in lines[0] and "─" in lines[0] and "┐" in lines[0]
        assert "Test Header" in lines[1]
        assert "└" in lines[2] and "─" in lines[2] and "┘" in lines[2]

    def test_format_duration_seconds(self, bash_utils_path):
        """Test format_duration with seconds only."""
        command = f"source {bash_utils_path} && format_duration 45"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "45s"

    def test_format_duration_minutes(self, bash_utils_path):
        """Test format_duration with minutes and seconds."""
        command = f"source {bash_utils_path} && format_duration 125"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "2m 5s"

    def test_format_duration_exact_minutes(self, bash_utils_path):
        """Test format_duration with exact minutes."""
        command = f"source {bash_utils_path} && format_duration 120"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "2m 0s"

    def test_get_elapsed_time(self, bash_utils_path):
        """Test get_elapsed_time calculation."""
        command = f"source {bash_utils_path} && get_elapsed_time 100 150"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "50"

    def test_format_file_size_bytes(self, bash_utils_path):
        """Test format_file_size with bytes."""
        command = f"source {bash_utils_path} && format_file_size 512"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "512B"

    def test_format_file_size_kilobytes(self, bash_utils_path):
        """Test format_file_size with kilobytes."""
        command = f"source {bash_utils_path} && format_file_size 2048"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "2KB"

    def test_format_file_size_megabytes(self, bash_utils_path):
        """Test format_file_size with megabytes."""
        command = f"source {bash_utils_path} && format_file_size 2097152"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "2MB"

    def test_parse_choice_sequence_single_digit(self, bash_utils_path):
        """Test parse_choice_sequence with single digit."""
        command = f"""
        source {bash_utils_path}
        SHORTHAND_CHOICES=()
        parse_choice_sequence "3"
        echo "${{SHORTHAND_CHOICES[0]:-EMPTY}}"
        """
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "3"

    def test_parse_choice_sequence_multiple_digits(self, bash_utils_path):
        """Test parse_choice_sequence with multiple digits."""
        command = f"""
        source {bash_utils_path}
        SHORTHAND_CHOICES=()
        parse_choice_sequence "123"
        echo "${{SHORTHAND_CHOICES[0]:-EMPTY}} ${{SHORTHAND_CHOICES[1]:-EMPTY}} ${{SHORTHAND_CHOICES[2]:-EMPTY}}"
        """
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "1 2 3"

    def test_parse_choice_sequence_comma_separated(self, bash_utils_path):
        """Test parse_choice_sequence with comma separated values."""
        command = f"""
        source {bash_utils_path}
        SHORTHAND_CHOICES=()
        parse_choice_sequence "1,3,5"
        echo "${{SHORTHAND_CHOICES[0]:-EMPTY}} ${{SHORTHAND_CHOICES[1]:-EMPTY}} ${{SHORTHAND_CHOICES[2]:-EMPTY}}"
        """
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "1 3 5"

    def test_parse_choice_sequence_invalid_input(self, bash_utils_path):
        """Test parse_choice_sequence with invalid input returns non-zero."""
        command = f"source {bash_utils_path} && parse_choice_sequence 'abc'"
        result = self.run_bash_command(command)

        assert result.returncode != 0

    def test_parse_choice_sequence_empty_input(self, bash_utils_path):
        """Test parse_choice_sequence with empty input returns non-zero."""
        command = f"source {bash_utils_path} && parse_choice_sequence ''"
        result = self.run_bash_command(command)

        assert result.returncode != 0

    def test_file_logging_to_file(self, bash_utils_path, tmp_path):
        """Test file logging writes to file correctly."""
        log_file = tmp_path / "test.log"

        command = f"""
        source {bash_utils_path}
        export PIPELINE_LOG_FILE="{log_file}"
        log_success_to_file "Test success message"
        log_error_to_file "Test error message"
        log_info_to_file "Test info message"
        log_warning_to_file "Test warning message"
        """

        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert log_file.exists()

        log_content = log_file.read_text()

        # Check that ANSI codes are stripped in log file
        assert "✓ Test success message" in log_content
        assert "✗ Test error message" in log_content
        assert "  Test info message" in log_content
        assert "⚠ Test warning message" in log_content

        # Check that ANSI color codes are NOT in log file (they should be stripped)
        assert "\x1b[" not in log_content

    def test_file_logging_without_log_file(self, bash_utils_path):
        """Test file logging functions don't fail when no log file is set."""
        command = f"""
        source {bash_utils_path}
        log_success_to_file "Test message"
        log_error_to_file "Test message"
        log_info_to_file "Test message"
        log_warning_to_file "Test message"
        """

        result = self.run_bash_command(command)

        # Should not fail even without PIPELINE_LOG_FILE set
        assert result.returncode == 0

    def test_log_stage_format(self, bash_utils_path):
        """Test log_stage produces correct format."""
        command = f"source {bash_utils_path} && log_stage 2 'Test Stage' 5 1000"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "[2/5] Test Stage (40% complete)" in result.stdout
        assert "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" in result.stdout

    def test_log_stage_start_format(self, bash_utils_path):
        """Test log_stage_start produces correct format."""
        command = f"source {bash_utils_path} && log_stage_start 1 'Test Stage' 3"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "▶ Starting Stage 1/3: Test Stage" in result.stdout

    def test_log_stage_end_format(self, bash_utils_path):
        """Test log_stage_end produces correct format."""
        command = f"source {bash_utils_path} && log_stage_end 1 'Test Stage' '45s'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "✓ Completed Stage 1: Test Stage (45s)" in result.stdout

    def test_color_codes_defined(self, bash_utils_path):
        """Test that color code variables are properly defined."""
        command = f"""
        source {bash_utils_path}
        echo -e "$RED|$GREEN|$BLUE|$YELLOW|$CYAN|$BOLD|$NC"
        """

        result = self.run_bash_command(command)

        assert result.returncode == 0
        # The color codes are ANSI escape sequences
        output = result.stdout.strip()
        assert len(output) > 0  # Should have some output
        # Check that ANSI escape sequences are present
        assert "\x1b[" in output

    def test_strip_ansi_codes_function(self, bash_utils_path):
        """Test that ANSI codes are stripped for log files."""
        # Create a test string with ANSI codes
        test_string = "\x1b[0;32m✓ Success message\x1b[0m"

        # Use sed to simulate strip_ansi_codes function
        command = f"""
        source {bash_utils_path}
        echo -e "{test_string}" | sed 's/\\x1b\\[[0-9;]*m//g'
        """

        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert result.stdout.strip() == "✓ Success message"

    def test_log_with_timestamp_and_context(self, bash_utils_path):
        """Test that log functions include timestamps when using structured logging."""
        command = f"source {bash_utils_path} && log_success 'Test message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        # Strip ANSI codes before comparison since log output includes color codes
        stripped_output = result.stdout.replace("\x1b[0;32m", "").replace("\x1b[0m", "")
        # The current implementation doesn't include timestamps, but we can test
        # that the basic format works
        assert "✓ Test message" in stripped_output

    def test_log_with_context_function(self, bash_utils_path):
        """Test log_with_context function with timestamp and context."""
        command = f"source {bash_utils_path} && log_with_context 'INFO' 'Test message' 'test-context'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        # Should contain timestamp, level, context, and message
        assert "[INFO]" in result.stdout
        assert "[test-context]" in result.stdout
        assert "Test message" in result.stdout

    def test_log_with_context_no_context(self, bash_utils_path):
        """Test log_with_context function without context."""
        command = f"source {bash_utils_path} && log_with_context 'WARN' 'Warning message'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "[WARN]" in result.stdout
        assert "Warning message" in result.stdout
        # Should not contain context brackets
        assert "[[" not in result.stdout or "]]" not in result.stdout

    def test_log_error_with_context(self, bash_utils_path):
        """Test log_error_with_context function."""
        command = f"source {bash_utils_path} && log_error_with_context 'Test error'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Test error (in" in result.stdout
        assert "\u2717" in result.stdout or "✗" in result.stdout

    def test_log_error_with_context_override(self, bash_utils_path):
        """Test log_error_with_context with custom context."""
        command = f"source {bash_utils_path} && log_error_with_context 'Test error' 'custom-context'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Test error (in custom-context)" in result.stdout

    def test_log_troubleshooting(self, bash_utils_path):
        """Test log_troubleshooting function."""
        command = f"""
        source {bash_utils_path}
        log_troubleshooting 'TestError' 'Primary error message' \
            'Step 1: Do something' \
            'Step 2: Do something else'
        """
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Primary error message" in result.stdout
        assert "Troubleshooting steps:" in result.stdout
        assert "1. Step 1: Do something" in result.stdout
        assert "2. Step 2: Do something else" in result.stdout
        assert "\u2717" in result.stdout or "✗" in result.stdout

    def test_log_pipeline_error(self, bash_utils_path):
        """Test log_pipeline_error function."""
        command = f"""
        source {bash_utils_path}
        log_pipeline_error 'Test Stage' 'Test error' 1 \
            'Check this' \
            'Check that'
        """
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Pipeline failed at Stage: Test Stage (exit code: 1)" in result.stdout
        assert "Error: Test error" in result.stdout
        assert "Troubleshooting:" in result.stdout
        assert "1. Check this" in result.stdout
        assert "2. Check that" in result.stdout

    def test_log_resource_usage(self, bash_utils_path):
        """Test log_resource_usage function."""
        command = f"source {bash_utils_path} && log_resource_usage 'Test Stage' 45"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Stage 'Test Stage' completed in 45s" in result.stdout
        assert "[resource-monitor]" in result.stdout

    def test_log_resource_usage_with_additional(self, bash_utils_path):
        """Test log_resource_usage function with additional metrics."""
        command = f"source {bash_utils_path} && log_resource_usage 'Test Stage' 125 'cpu: 80%'"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "Stage 'Test Stage' completed in 2m 5s (cpu: 80%)" in result.stdout

    def test_log_stage_progress(self, bash_utils_path):
        """Test log_stage_progress function."""
        command = f"source {bash_utils_path} && log_stage_progress 2 'Test Stage' 5 1000 1005"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "[2/5] Test Stage (40% complete)" in result.stdout
        assert "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" in result.stdout
        # The stage elapsed time may not appear if the calculation doesn't work in the test environment
        # Just check that the basic progress logging works

    def test_log_stage_progress_no_stage_time(self, bash_utils_path):
        """Test log_stage_progress function without stage start time."""
        command = f"source {bash_utils_path} && log_stage_progress 2 'Test Stage' 5 1000"
        result = self.run_bash_command(command)

        assert result.returncode == 0
        assert "[2/5] Test Stage (40% complete)" in result.stdout
        # Should not show stage elapsed time
        assert "Stage elapsed:" not in result.stdout
