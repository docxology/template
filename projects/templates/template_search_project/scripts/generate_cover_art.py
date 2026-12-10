#!/usr/bin/env python3
"""Render the deterministic cover artwork for template_search_project.

Thin orchestrator: the spec lives in
``template_search_project.figures.cover_art`` and every rendering gate in
``infrastructure.rendering.cover_canvas``. Writes ``output/figures/cover_art.png``,
``cover_art.svg`` and ``cover_art_manifest.json``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_project_root = Path(__file__).resolve().parent.parent
# Select the declared SDK before exposing domain source; no ancestor imports.
_original_import_paths = sys.path[:]
try:
    sys.path.insert(0, str(_project_root / "scripts"))
    from _search_sdk_bootstrap import select_platform_sdk

    select_platform_sdk(_project_root)
finally:
    sys.path[:] = _original_import_paths
sys.path.insert(0, str(_project_root / "src"))

from infrastructure.core.logging.utils import get_logger  # noqa: E402

from template_search_project.figures.cover_art import render_cover_art  # noqa: E402

logger = get_logger(__name__)


def main(argv: list[str] | None = None) -> int:
    """Write the cover rasters and manifest, then print each output path."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--project-root",
        type=Path,
        default=_project_root,
        help="Project root; the cover is written to <project-root>/output/figures/.",
    )
    args = parser.parse_args(argv)
    manifest = render_cover_art(args.project_root)
    figures_dir = Path(args.project_root) / "output" / "figures"
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        print(figures_dir / name)
    logger.info("cover art rendered (lattice motif)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
