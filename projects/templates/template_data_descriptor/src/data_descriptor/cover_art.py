"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``grid`` motif's schema-cell matrix with a deterministic filled subset joined
by chain links reads as the FAIR schema grid wired into provenance chains.

This module lives at the package top level because ``data_descriptor.figures``
is already taken by the matplotlib-free figure-data preparers (a ``figures/``
subpackage would shadow it).

Palette provenance (two declared inputs, no forked colours): base ``#0E7490``
is the cyan required by the visualization design contract; accent ``#B45309``
is this exemplar's own ``AMBER`` token from ``figure_pipeline.py`` (the
checksum/verification tone), giving the provenance-chain links their warmth.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import (
    CoverManifest,
    CoverPalette,
    CoverSpec,
    render_cover,
)

#: Fixed determinism anchor for this cover (shared-canvas contract).
COVER_SEED = 0
COVER_PALETTE = CoverPalette(base="#0E7490", accent="#B45309")
COVER_MOTIF = "grid"
COVER_TITLE = "Schema, Provenance, and Release Readiness"
COVER_SUBTITLE = "A FAIR-style exemplar for dataset papers"
COVER_CAPTION = "Schema cells link into verified provenance chains."


def build_cover_spec() -> CoverSpec:
    """Return the frozen cover spec for this exemplar."""
    return CoverSpec(
        seed=COVER_SEED,
        palette=COVER_PALETTE,
        motif=COVER_MOTIF,
        title=COVER_TITLE,
        subtitle=COVER_SUBTITLE,
        caption=COVER_CAPTION,
    )


def render_cover_art(output_dir: Path | str) -> CoverManifest:
    """Render this exemplar's cover into *output_dir*; return the manifest."""
    return render_cover(build_cover_spec(), Path(output_dir))
