"""Cover art: strata of notebook-to-source extraction layers.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
the exemplar's terracotta-coral/dark-slate palette, the ``strata`` motif,
and the manuscript's title/subtitle/caption — rendered into
``output/figures/``. Every drawn colour derives from
``CoverPalette(base, accent)`` and the composition is a pure function of
:data:`COVER_SEED`, so re-renders are byte-identical in one environment.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 73

#: Canvas size: the smallest portrait canvas whose upper text band fits the
#: wrapped title/subtitle line counts (4 title lines + 2 subtitle lines at the
#: default 1600px width); the canvas default (1600, 2133) refuses this text.
SIZE: tuple[int, int] = (1600, 2240)

#: Design-contract §B palette seed: terracotta coral base over dark slate accent.
PALETTE = CoverPalette(base="#E2725B", accent="#2F4F4F")

#: Design-contract §B motif: notebook-to-source extraction layers as strata.
MOTIF = "strata"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
TITLE = "Exploratory Data Analysis: A Reproducible Notebook Template"
SUBTITLE = "Notebook-to-Tested-Source Extraction for Computational Research"
CAPTION = "Strata of notebook-to-source extraction: raw notebook cells settled into a tested library."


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
