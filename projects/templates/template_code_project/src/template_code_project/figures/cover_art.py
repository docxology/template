"""Manuscript cover art: thin deterministic spec over the shared cover canvas.

Every pixel decision belongs to ``infrastructure/rendering/cover_canvas.py``;
this module only pins the exemplar's palette, motif, and text blocks. The
``flow`` motif's streams converging from a wide edge into a narrow outlined
basin echo this exemplar's convergence and benchmark figures: gradient-descent
trajectories falling into the quadratic-minimization basin.

Palette provenance (two declared inputs, no forked colours): base ``#00796B``
is the teal required by the visualization design contract, sitting in hue
space between this exemplar's ``VIZ_CONFIG`` primaries ``#009E73`` (tertiary)
and ``#0072B2`` (primary); accent ``#0072B2`` is that same VIZ_CONFIG primary
used across the convergence/benchmark figures.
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
COVER_PALETTE = CoverPalette(base="#00796B", accent="#0072B2")
COVER_MOTIF = "flow"
COVER_TITLE = "Gradient Descent Convergence Analysis"
COVER_SUBTITLE = "Theoretical bounds and empirical performance in quadratic minimization"
COVER_CAPTION = "Descent streams converge into the quadratic minimization basin."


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
