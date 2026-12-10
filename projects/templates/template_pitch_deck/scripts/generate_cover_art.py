#!/usr/bin/env python3
"""Generate cover art for the pitch-deck paper."""

from __future__ import annotations

import importlib.util
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
_BOOTSTRAP = importlib.util.spec_from_file_location(
    "pitch_deck_script_bootstrap", PROJECT_ROOT / "scripts/_bootstrap.py"
)
if _BOOTSTRAP is None or _BOOTSTRAP.loader is None:
    raise ImportError("actual project bootstrap is unavailable")
_bootstrap = importlib.util.module_from_spec(_BOOTSTRAP)
_BOOTSTRAP.loader.exec_module(_bootstrap)
_bootstrap.bootstrap_project(PROJECT_ROOT)

from template_pitch_deck.figures.cover_art import render_cover_art  # noqa: E402 - actual provider selection precedes own imports


def main():
    """CLI entry point."""
    out_dir = PROJECT_ROOT / "output" / "figures"
    manifest = render_cover_art(PROJECT_ROOT, out_dir)
    for name in (manifest.png_path, manifest.svg_path, "cover_art_manifest.json"):
        print(out_dir / name)


if __name__ == "__main__":
    main()
