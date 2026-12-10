#!/usr/bin/env python3
"""Thin orchestrator: render the exemplar cover art through the shared canvas.

All rendering lives in ``src/template_autoscientists/figures/cover_art.py``;
this script only resolves paths and prints the emitted artifact paths.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parents[2]
for path in (PROJECT_ROOT, PROJECT_ROOT / "src", REPO_ROOT):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from template_autoscientists.figures.cover_art import render_cover_art  # noqa: E402


def main() -> int:
    """Render the cover artifacts into output/figures and print their paths."""
    figures_dir = PROJECT_ROOT / "output" / "figures"
    manifest = render_cover_art(figures_dir)
    stem = Path(manifest.png_path).stem
    for name in (manifest.png_path, manifest.svg_path, f"{stem}_manifest.json"):
        print(figures_dir / name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
