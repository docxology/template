#!/usr/bin/env python3
"""CLI for rendering the exemplar cover art through the shared canvas."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _template_repo_root(project_root: Path) -> Path | None:
    """Return the template repository root when this project is inside one."""
    for parent in project_root.parents:
        if (parent / "infrastructure").is_dir() and (parent / "pyproject.toml").is_file():
            return parent
    return None


for _path in (PROJECT_ROOT, PROJECT_ROOT / "src", *[_p for _p in [_template_repo_root(PROJECT_ROOT)] if _p]):
    path_text = str(_path)
    if path_text not in sys.path:
        sys.path.insert(0, path_text)

from template_code_project.figures.cover_art import render_cover_art  # noqa: E402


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
