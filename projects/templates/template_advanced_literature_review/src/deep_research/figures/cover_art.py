"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``strata`` motif's layered wave bands read as retrieval, screening, and
synthesis settling into evidence strata for the exoplanet-atmosphere review.

The generator lives under ``deep_research`` because that is the exemplar's
only package free of eager re-exports from sibling exemplar sources; the
cover is itself a deterministic offline asset, matching this package's role.

Palette provenance (two declared inputs, no forked colours): base ``#4A5D82``
is the slate blue required by the visualization design contract; accent
``#E3A857`` is the warm exoplanet-atmosphere gold chosen for the paper's
transit-light subject matter.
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
COVER_PALETTE = CoverPalette(base="#4A5D82", accent="#E3A857")
COVER_MOTIF = "strata"
COVER_TITLE = "Reproducible Multi-Phase Literature Review"
COVER_SUBTITLE = "Source-Aware Retrieval over a Synthetic Exoplanet Corpus"
COVER_CAPTION = "Retrieval, screening, and synthesis settle into stacked evidence strata."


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
