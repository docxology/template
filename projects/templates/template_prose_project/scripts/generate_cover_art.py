#!/usr/bin/env python3
"""Render the deterministic cover artwork for template_prose_project.

Thin orchestrator: the spec lives in ``template_prose_project.figures.cover_art``
and every rendering gate in ``infrastructure.rendering.cover_canvas``. Writes
``output/figures/cover_art.png``, ``cover_art.svg`` and ``cover_art_manifest.json``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_DEFAULT_PROJECT_ROOT = _SCRIPT_DIR.parent
# Project lives at projects/templates/<name>/; repo root is three levels up.
_REPO_ROOT = _DEFAULT_PROJECT_ROOT.parents[2]

for _path in (
    _DEFAULT_PROJECT_ROOT,
    _DEFAULT_PROJECT_ROOT / "src",
    _DEFAULT_PROJECT_ROOT / "src" / "template_prose_project",
    _REPO_ROOT,
):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from infrastructure.core.logging.utils import get_logger  # noqa: E402

from template_prose_project.figures.cover_art import render_cover_art  # noqa: E402

logger = get_logger(__name__)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--project-root",
        type=Path,
        default=_DEFAULT_PROJECT_ROOT,
        help="Project root; the cover is written to <project-root>/output/figures/.",
    )
    args = parser.parse_args(argv)
    manifest = render_cover_art(args.project_root)
    figures_dir = Path(args.project_root) / "output" / "figures"
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        print(figures_dir / name)
    logger.info("cover art rendered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
