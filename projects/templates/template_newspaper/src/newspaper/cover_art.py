"""Cover art: newsprint strata under the masthead rule.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
newsprint-black base with the newspaper-flag red accent, the ``strata``
motif (horizontal strata reading as the masthead rule over a multi-column
grid), and the manuscript's title/subtitle/caption — rendered into
``output/figures/``. Every drawn colour derives from
``CoverPalette(base, accent)`` and the composition is a pure function of
:data:`COVER_SEED`, so re-renders are byte-identical in one environment.

This module lives directly in the ``newspaper`` package rather than a
``newspaper.figures`` subpackage: ``newspaper.figures`` is an existing
module, and a same-named package would shadow it.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 313

#: Canvas size: the smallest portrait canvas whose upper text band fits the
#: wrapped title/subtitle line counts (5 title lines + 2 subtitle lines at the
#: default 1600px width); the canvas default (1600, 2133) refuses this text.
SIZE: tuple[int, int] = (1600, 2680)

#: Design-contract §B palette: newsprint ink as base — the edition's own
#: ``newspaper.typography.INK`` (``Color(0.08, 0.08, 0.09)`` -> ``#141417``,
#: "ink that is not quite pure black reads as newsprint") — and the classic
#: newspaper-flag red of ``newspaper.config``'s ``spot_hex`` as accent.
PALETTE = CoverPalette(base="#141417", accent="#9E1B32")

#: Design-contract §B motif: the masthead rule over a multi-column grid.
MOTIF = "strata"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
TITLE = "The Triplicate: A Data-Driven Large-Format Newspaper Layout Engine"
SUBTITLE = "Designed multi-column page layout as a reproducible-research exemplar"
CAPTION = "Wavy horizontal strata in newsprint ink and flag red: the masthead rule of a column-grid page."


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
