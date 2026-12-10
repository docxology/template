#!/usr/bin/env python3
"""Thin orchestrator for the exemplar cover art."""

from __future__ import annotations

from pathlib import Path

from _bootstrap import ensure_project_paths  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ensure_project_paths(PROJECT_ROOT)

from template_autoresearch_project.figures.cover_art import render_cover_art  # noqa: E402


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
