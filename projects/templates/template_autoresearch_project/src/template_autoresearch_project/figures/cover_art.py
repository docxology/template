"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``orbit`` motif's inclined ellipses read as metric-loop orbits converging on
a bright central body -- the evidence ledger at the focus of the loop.

Palette provenance (two declared inputs, no forked colours): base ``#065F46``
is the emerald required by the visualization design contract, close to this
exemplar's ``figure_style`` ``ok_ink`` token family; accent ``#34D399`` is
this exemplar's own ``positive_light`` token.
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
COVER_PALETTE = CoverPalette(base="#065F46", accent="#34D399")
COVER_MOTIF = "orbit"
COVER_TITLE = "Bounded AutoResearch"
COVER_SUBTITLE = "Metric loops and evidence ledgers for a tiny reproducible machine-learning task"
COVER_CAPTION = "Metric-loop orbits converge on a single evidence ledger."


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
