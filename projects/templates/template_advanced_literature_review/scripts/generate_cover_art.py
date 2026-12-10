#!/usr/bin/env python3
"""Cover-art generator (thin wrapper)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from _bootstrap import bootstrap_project

project_root = bootstrap_project()

from deep_research.figures.cover_art import render_cover_art


def main() -> int:
    """Render the cover artifacts into output/figures and print their paths."""
    figures_dir = project_root / "output" / "figures"
    manifest = render_cover_art(figures_dir)
    stem = Path(manifest.png_path).stem
    for name in (manifest.png_path, manifest.svg_path, f"{stem}_manifest.json"):
        print(figures_dir / name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
