#!/usr/bin/env python3
"""Render the deterministic cover artwork for template_registered_report.

Thin orchestrator: the spec lives in ``registered_report.figures.cover_art``
and every rendering gate in ``infrastructure.rendering.cover_canvas``. This
script never touches the admitted manuscript PNGs or their registry. Writes
``output/figures/cover_art.png``, ``cover_art.svg`` and ``cover_art_manifest.json``.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT.parents[2]))

from registered_report.figures.cover_art import render_cover_art  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Write the cover rasters and manifest, then print each output path."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help="Project root; the cover is written to <project-root>/output/figures/.",
    )
    args = parser.parse_args(argv)
    manifest = render_cover_art(args.project_root)
    figures_dir = Path(args.project_root) / "output" / "figures"
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        print(figures_dir / name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
