#!/usr/bin/env python3
"""Generate the cover art for the literature meta-analysis manuscript (thin stage wrapper).

Thin orchestrator: the spec and rendering live in
``src/figures/cover_art.py`` (canonical namespace
``template_literature_meta_analysis.figures``); this script only resolves the
figures directory, calls the renderer, and prints every written path.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _bootstrap import bootstrap_project  # noqa: E402

bootstrap_project()

from template_literature_meta_analysis.config import FIGURES_DIR  # noqa: E402
from template_literature_meta_analysis.figures.cover_art import render_cover_art  # noqa: E402


def main() -> None:
    """CLI entry point."""
    manifest = render_cover_art(FIGURES_DIR)
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        print(FIGURES_DIR / name)


if __name__ == "__main__":
    main()
