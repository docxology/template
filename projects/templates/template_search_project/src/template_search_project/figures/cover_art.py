"""Deterministic cover-art spec for template_search_project.

This module owns only the exemplar's declared cover identity — palette,
motif, seed, caption and display text. The display title/subtitle are
condensed from the ``manuscript/config.yaml`` paper metadata to fit the
shared canvas's typography budget. Every pixel, colour derivation and
fail-closed gate lives in ``infrastructure.rendering.cover_canvas``; a
successful render is geometry evidence, not publication acceptance.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

PROJECT_SLUG = "template_search_project"

#: Stable render seed: first four bytes of the project slug's SHA-256 digest.
#: Derived, never randomised, so identical specs render byte-identical covers.
SEED = int.from_bytes(hashlib.sha256(PROJECT_SLUG.encode("utf-8")).digest()[:4], "big")

#: Dark retrieval-teal with a brighter aqua accent; the lattice nodes cycle
#: through accent-family fills while citation edges stay in the base tone.
PALETTE = CoverPalette("#12545C", "#57B8A6")
MOTIF = "lattice"

TITLE = "Reproducible Literature Synthesis"
SUBTITLE = "Query → references.bib → reading report"
CAPTION = "retrieved records bound by citation edges in a seeded lattice"


def build_spec() -> CoverSpec:
    """Return this exemplar's declared cover spec."""
    return CoverSpec(
        seed=SEED,
        palette=PALETTE,
        motif=MOTIF,
        title=TITLE,
        subtitle=SUBTITLE,
        caption=CAPTION,
    )


def render_cover_art(project_root: str | Path) -> CoverManifest:
    """Render into ``<project_root>/output/figures`` and return the measured manifest."""
    root = Path(project_root)
    return render_cover(build_spec(), root / "output" / "figures", stem="cover_art")
