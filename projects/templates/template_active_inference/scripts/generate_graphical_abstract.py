#!/usr/bin/env python3
"""Generate the manuscript graphical abstract (thin entry point)."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from visualizations.graphical_abstract import render_graphical_abstract  # noqa: E402


def main() -> int:
    """Render the graphical-abstract artifacts into output/figures and print paths."""
    figures_dir = PROJECT_ROOT / "output" / "figures"
    manifest = render_graphical_abstract(figures_dir)
    stem = Path(manifest.png_path).stem
    for name in (manifest.png_path, manifest.svg_path, f"{stem}_manifest.json"):
        print(figures_dir / name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
