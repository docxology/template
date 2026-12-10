"""Experiment-tree overview: the frozen node graph as a minimal figure.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` — the
exemplar's forest palette, the ``tree`` motif, and a short title/subtitle/
caption — rendered under the distinct ``experiment_tree_overview`` stem. The
cover art module owns the title-page asset; this module owns the navigational
node-graph figure that appears in the registry. Every colour derives from
:class:`CoverPalette`, and the composition is a pure function of
:data:`OVERVIEW_SEED`, so re-renders are byte-identical in one environment.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Distinct output stem; the cover art keeps ``cover_art``.
OVERVIEW_STEM = "experiment_tree_overview"

#: Deterministic composition seed, pinned for byte-identical re-renders and
#: deliberately different from the cover seed so the two figures differ.
OVERVIEW_SEED = 29

#: Landscape canvas wide enough for a one-line title and two-line caption band.
SIZE: tuple[int, int] = (2400, 1780)

#: Same design-contract forest palette as the cover, derived through CoverPalette.
PALETTE = CoverPalette(base="#1B4332", accent="#95D5B2")

MOTIF = "tree"

TITLE = "Experiment tree overview"
SUBTITLE = "Every experiment a node"
CAPTION = "Frozen nodes stay immutable; the manuscript regenerates from the tree."


def build_overview_spec() -> CoverSpec:
    """Return the experiment-tree node-graph request."""
    return CoverSpec(
        seed=OVERVIEW_SEED,
        size=SIZE,
        palette=PALETTE,
        motif=MOTIF,
        title=TITLE,
        subtitle=SUBTITLE,
        caption=CAPTION,
    )


def render_experiment_tree_overview(output_dir: Path) -> CoverManifest:
    """Render the overview into *output_dir* (created if absent) and return the manifest."""
    return render_cover(build_overview_spec(), output_dir, stem=OVERVIEW_STEM)


__all__ = [
    "CAPTION",
    "MOTIF",
    "OVERVIEW_SEED",
    "OVERVIEW_STEM",
    "PALETTE",
    "SIZE",
    "SUBTITLE",
    "TITLE",
    "build_overview_spec",
    "render_experiment_tree_overview",
]
