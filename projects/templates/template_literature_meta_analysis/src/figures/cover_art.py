"""Cover art: multi-engine retrieval streams deduplicating into one corpus.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
the design-contract violet/amber palette, the ``flow`` motif, and the
manuscript's title/subtitle/caption — rendered into ``output/figures/``.
Every drawn colour derives from ``CoverPalette(base, accent)`` and the
composition is a pure function of :data:`COVER_SEED`, so re-renders are
byte-identical in one environment.

This module lives in the ``src/figures`` tree, which pyproject maps to the
canonical ``template_literature_meta_analysis`` namespace (so it imports as
``template_literature_meta_analysis.figures.cover_art``).
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 137

#: Canvas size: the smallest portrait canvas whose upper text band fits the
#: wrapped title/subtitle line counts (4 title lines + 3 subtitle lines at the
#: default 1600px width); the canvas default (1600, 2133) refuses this text.
SIZE: tuple[int, int] = (1600, 2480)

#: Design-contract §B palette seed: violet base over amber accent.
PALETTE = CoverPalette(base="#6D28D9", accent="#F59E0B")

#: Design-contract §B motif: retrieval streams converging into one corpus.
MOTIF = "flow"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
TITLE = "A Living Meta-Analysis of the Modafinil Literature"
SUBTITLE = "Multi-Engine Retrieval, De-duplication, Embeddings, and Bibliometrics for a Single Search Term"
CAPTION = "Retrieval streams from ten engines converging into one de-duplicated corpus."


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
