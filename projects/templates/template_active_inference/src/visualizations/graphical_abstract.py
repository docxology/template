"""Manuscript graphical abstract: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``orbit`` motif's inclined lanes of satellite nodes converging on one bright
core visualise the exemplar's four independent manuscript lanes -- analytical,
simulation, formalization, and composition -- binding into one reproducible
manuscript, as the caption states.

Palette provenance is shared with ``cover_art.py``: base ``#312E81`` deep
indigo, accent ``#0F766E`` the exemplar's ``figure_style`` accent token. The
distinct motif and seed keep the abstract visually separate from the title-page
cover while remaining one house visual identity.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import (
    CoverManifest,
    CoverPalette,
    CoverSpec,
    render_cover,
)

#: Fixed determinism anchor for the graphical abstract (shared-canvas contract).
GRAPHICAL_ABSTRACT_SEED = 1
GRAPHICAL_ABSTRACT_PALETTE = CoverPalette(base="#312E81", accent="#0F766E")
GRAPHICAL_ABSTRACT_MOTIF = "orbit"
GRAPHICAL_ABSTRACT_TITLE = "Active Inference"
GRAPHICAL_ABSTRACT_SUBTITLE = "Four lanes, one reproducible manuscript"
GRAPHICAL_ABSTRACT_CAPTION = (
    "Analytical, simulation, formalization, and composition lanes bind into one sheaf-composed manuscript."
)


def build_graphical_abstract_spec() -> CoverSpec:
    """Return the frozen graphical-abstract spec for this exemplar."""
    return CoverSpec(
        seed=GRAPHICAL_ABSTRACT_SEED,
        palette=GRAPHICAL_ABSTRACT_PALETTE,
        motif=GRAPHICAL_ABSTRACT_MOTIF,
        title=GRAPHICAL_ABSTRACT_TITLE,
        subtitle=GRAPHICAL_ABSTRACT_SUBTITLE,
        caption=GRAPHICAL_ABSTRACT_CAPTION,
    )


def render_graphical_abstract(output_dir: Path | str) -> CoverManifest:
    """Render this exemplar's graphical abstract into *output_dir*."""
    return render_cover(
        build_graphical_abstract_spec(),
        Path(output_dir),
        stem="graphical_abstract",
    )
