#!/usr/bin/env python3
"""Generate the experiment-tree overview figure (thin stage wrapper).

Thin orchestrator: the spec and rendering live in
``src/template_experiment_tree/figures/experiment_tree_overview.py``; this
script only resolves the output directory (``render_cover`` creates it), calls
the renderer, and prints every written path for manifest collection.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
for _path in (PROJECT_ROOT, PROJECT_ROOT / "src", PROJECT_ROOT.parents[2]):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

os.environ.setdefault("MPLBACKEND", "Agg")

from template_experiment_tree.figures.experiment_tree_overview import (  # noqa: E402
    OVERVIEW_STEM,
    render_experiment_tree_overview,
)


def main() -> None:
    """CLI entry point."""
    figures = PROJECT_ROOT / "output" / "figures"
    manifest = render_experiment_tree_overview(figures)
    for name in (manifest.png_path, manifest.svg_path, f"{OVERVIEW_STEM}_manifest.json"):
        print(figures / name)


if __name__ == "__main__":
    main()
