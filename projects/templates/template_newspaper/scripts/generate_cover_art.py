#!/usr/bin/env python3
"""Generate the cover art for the Triplicate manuscript (thin stage wrapper).

Thin orchestrator: the spec and rendering live in ``src/newspaper/cover_art.py``;
this script resolves the edition's figures directory, calls the renderer, and
prints every written path. Runs independently of the page render (it neither
feeds nor is fed by ``20_render_newspaper.py``).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bootstrap import get_logger, project_root, setup_paths  # noqa: E402

setup_paths()
logger = get_logger("newspaper.cover_art")


def main() -> int:
    """CLI entry point."""
    from newspaper.config import load_newspaper_config
    from newspaper.cover_art import render_cover_art

    root = project_root()
    config = load_newspaper_config(root / "content")
    out_dir = root / config.figures_dir
    manifest = render_cover_art(out_dir)
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        logger.info("wrote %s", out_dir / name)
        print(out_dir / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
