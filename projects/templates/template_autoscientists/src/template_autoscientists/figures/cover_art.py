"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``lattice`` motif's jittered node grid with deterministic connecting edges
reads as the agent-team coordination lattice; alternating node fills read as
noise bands across the team.

Palette provenance (two declared inputs, no forked colours): base ``#B45309``
is the amber required by the visualization design contract and appears in
this exemplar's own figures (``figures.py`` "Experiments used" bars); accent
``#1E3A8A`` is the reported-metric navy from the same figure module.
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
COVER_PALETTE = CoverPalette(base="#B45309", accent="#1E3A8A")
COVER_MOTIF = "lattice"
COVER_TITLE = "Self-Organizing Agent-Team Coordination"
COVER_SUBTITLE = "Ablatable mechanisms and measurable noise robustness under a matched budget"
COVER_CAPTION = "Coordinating agent nodes bind into a noise-tolerant lattice."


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
