"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``ring`` motif's concentric arcs read as sheaf-composed tracks around a bright
core node -- the free-energy funnel -- matching the sheaf/transmission assets
already published in ``output/figures/``.

Palette provenance (two declared inputs, no forked colours): base ``#312E81``
is the deep indigo required by the visualization design contract; accent
``#0F766E`` is this exemplar's own ``figure_style`` accent token.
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
COVER_PALETTE = CoverPalette(base="#312E81", accent="#0F766E")
COVER_MOTIF = "ring"
COVER_TITLE = "Active Inference Multi-Track Exemplar"
COVER_SUBTITLE = "Sheaf-Composed Manuscript with pymdp Sophisticated Inference"
COVER_CAPTION = "Sheaf-composed track rings orbit a bright free-energy funnel core."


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
