#!/usr/bin/env python3
"""CLI surface tests for `scripts/runner/execute_pipeline.py` (fast, no heavy stages)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_execute_pipeline_help_includes_stage(repo_root: Path) -> None:
    script = repo_root / "scripts" / "runner" / "execute_pipeline.py"
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=str(repo_root),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--stage" in result.stdout
    assert "--mode" in result.stdout


def test_execute_pipeline_unknown_stage_is_error(repo_root: Path) -> None:
    script = repo_root / "scripts" / "runner" / "execute_pipeline.py"
    result = subprocess.run(
        [sys.executable, str(script), "--project", "project", "--stage", "not_a_stage"],
        cwd=str(repo_root),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    combined = (result.stdout or "") + (result.stderr or "")
    assert "Unknown stage" in combined


def test_execute_pipeline_missing_project_is_error(repo_root: Path) -> None:
    """Invoking without --project should fail through argparse's required flag."""
    script = repo_root / "scripts" / "runner" / "execute_pipeline.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(repo_root),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    combined = (result.stdout or "") + (result.stderr or "")
    assert result.returncode == 2
    assert "usage:" in combined.lower()
    assert "--project" in combined


def test_execute_pipeline_help_declares_modes(repo_root: Path) -> None:
    """Execution modes must be documented in help text."""
    script = repo_root / "scripts" / "runner" / "execute_pipeline.py"
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=str(repo_root),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--mode" in result.stdout


def test_execute_pipeline_script_is_importable(repo_root: Path) -> None:
    """The pipeline script must compile cleanly (no syntax errors)."""
    script = repo_root / "scripts" / "runner" / "execute_pipeline.py"
    result = subprocess.run(
        ["python3", "-m", "py_compile", str(script)],
        cwd=str(repo_root),
        env=os.environ.copy(),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Syntax error in execute_pipeline.py:\n{result.stderr}"
