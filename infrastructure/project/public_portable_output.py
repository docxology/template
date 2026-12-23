"""Distinguish hosted portable pipeline receipts from their project-owned output files."""

from __future__ import annotations

from pathlib import Path

from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

_AUXILIARY = Path("output/readiness/auxiliary-linux")


def _hosted_path(root: Path, path: Path) -> tuple[str, ...]:
    """Classify a canonical path already confined by the evidence reader."""
    base = root / _AUXILIARY
    if not path.is_relative_to(base):
        return ()
    parts = path.relative_to(base).parts
    if len(parts) < 3 or ".." in parts:
        return ()
    cell, index = parts[:2]
    if len(index) != 3 or not index.isascii() or not index.isdecimal():
        return ()
    return parts if f"templates/{cell}" in PUBLIC_PROJECT_NAMES else ()


def pipeline_scope(root: Path, owner: Path) -> str | None:
    """Identify the project bound to one Linux matrix pipeline manifest."""
    parts = _hosted_path(root, owner)
    if len(parts) == 3 and parts[2] == "portable-pipeline.json":
        return f"templates/{parts[0]}"
    return None


def is_pipeline_output(root: Path, path: Path) -> bool:
    """An authenticated output is a byte leaf, even when its content is JSON."""
    parts = _hosted_path(root, path)
    return len(parts) >= 4 and parts[2] == "pipeline-outputs"
