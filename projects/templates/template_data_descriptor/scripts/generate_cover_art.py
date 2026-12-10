#!/usr/bin/env python3
"""Thin entry point for the source-owned descriptor cover art."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROJECT_ROOT / "src"), str(PROJECT_ROOT.parents[2])]

from data_descriptor.cover_art import render_cover_art  # noqa: E402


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
