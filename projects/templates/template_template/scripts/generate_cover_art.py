#!/usr/bin/env python3
"""Cover art generator — Thin Orchestrator."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")


PROJECT_DIR = Path(os.environ.get("PROJECT_DIR", Path(__file__).resolve().parent.parent))
_BOOTSTRAP_SPEC = importlib.util.spec_from_file_location(
    "template_script_bootstrap", Path(__file__).resolve().parent / "_bootstrap.py"
)
if _BOOTSTRAP_SPEC is None or _BOOTSTRAP_SPEC.loader is None:
    raise ImportError("actual own project bootstrap is unavailable")
_bootstrap = importlib.util.module_from_spec(_BOOTSTRAP_SPEC)
_BOOTSTRAP_SPEC.loader.exec_module(_bootstrap)
_bootstrap.bootstrap_project(PROJECT_DIR)

from template_template.figures.cover_art import render_cover_art  # noqa: E402 - selected SDK and own namespace precede imports
from infrastructure.core.logging.utils import get_logger  # noqa: E402

logger = get_logger(__name__)


def main() -> None:
    """Render the manuscript cover via src/template_template module logic."""
    logger.info("Starting cover art generation...")
    manifest = render_cover_art(PROJECT_DIR)
    logger.info("Cover art generation complete")
    logger.info(
        "  • %s / %s / cover_art_manifest.json (ink %.4f)",
        manifest.png_path,
        manifest.svg_path,
        manifest.nonwhite_fraction,
    )


if __name__ == "__main__":
    main()
