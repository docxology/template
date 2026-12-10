"""Cover art: frozen node tree over a projection plane.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
the design-contract forest palette, the ``tree`` motif, and the
manuscript's title/subtitle/caption — rendered into ``output/figures/``
(the directory is created by the renderer). Every drawn colour derives
from ``CoverPalette(base, accent)`` and the composition is a pure function
of :data:`COVER_SEED`, so re-renders are byte-identical in one environment.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 91

#: Canvas size: the smallest portrait canvas whose upper text band fits the
#: wrapped title/subtitle line counts (5 title lines + 2 subtitle lines at the
#: default 1600px width); the canvas default (1600, 2133) refuses this text.
SIZE: tuple[int, int] = (1600, 2680)

#: Design-contract §B palette seed: deep forest base, pale-green accent —
#: muted desaturated growth from dark root to light leaves.
PALETTE = CoverPalette(base="#1B4332", accent="#95D5B2")

#: Design-contract §B motif: the frozen hierarchical node tree.
MOTIF = "tree"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
TITLE = "A Living Research Record: Version-Controlled Experiment Trees with Frozen Nodes"
SUBTITLE = "Every experiment is a node; the paper is the projection"
CAPTION = "Frozen node tree over a projection plane: every experiment a node, the paper its projection."


def build_cover_spec() -> CoverSpec:
    """Return this exemplar's single deterministic cover request."""
    return CoverSpec(
        seed=COVER_SEED,
        size=SIZE,
        palette=PALETTE,
        motif=MOTIF,
        title=TITLE,
        subtitle=SUBTITLE,
        caption=CAPTION,
    )


def render_cover_art(output_dir: Path) -> CoverManifest:
    """Render the cover into *output_dir* (created if absent) and return the manifest."""
    return render_cover(build_cover_spec(), output_dir)


__all__ = [
    "CAPTION",
    "COVER_SEED",
    "MOTIF",
    "PALETTE",
    "SUBTITLE",
    "SIZE",
    "TITLE",
    "build_cover_spec",
    "render_cover_art",
]
