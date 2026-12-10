#!/usr/bin/env python3
"""Write ``docs/figures/hero_contact_sheet.{png,svg}`` from live exemplar covers.

Thin orchestrator — all logic lives in
:mod:`infrastructure.documentation.hero_contact_sheet`. The sheet resolves
each public exemplar's committed ``book.cover``/``paper.cover`` image from its
``manuscript/config.yaml``, composes the 25 covers in roster order, and writes
a deterministic PNG + SVG pair plus a provenance manifest.

Run from repository root::

    uv run python scripts/docgen/hero_contact_sheet.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from infrastructure.core.logging.utils import get_logger, log_header, log_success
from infrastructure.documentation.hero_contact_sheet import render_hero_contact_sheet

logger = get_logger(__name__)


def main() -> None:
    log_header("Compose Hero Contact Sheet", logger)
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "docs" / "figures"
    manifest = render_hero_contact_sheet(repo_root, out_dir)
    print(repo_root / manifest.png_path)
    print(repo_root / manifest.svg_path)
    print(out_dir / "hero_contact_sheet_manifest.json")
    log_success(f"Wrote {manifest.png_path} and {manifest.svg_path}", logger)


if __name__ == "__main__":
    main()
