"""Cover art: staged validation gates compiling a method spec.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
the design-contract steel-blue/gold palette, the ``lattice`` motif, and
the manuscript's title/subtitle/caption — rendered into ``output/figures/``.
Every drawn colour derives from ``CoverPalette(base, accent)`` and the
composition is a pure function of :data:`COVER_SEED`, so re-renders are
byte-identical in one environment.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 211

#: Canvas size: the canvas default fits this text (3 title lines + 3 subtitle
#: lines at 1600px width); declared explicitly so the spec is self-documenting.
SIZE: tuple[int, int] = (1600, 2133)

#: Design-contract §B palette seed: steel blue base over gold accent.
PALETTE = CoverPalette(base="#4682B4", accent="#D9A441")

#: Design-contract §B motif: staged validation gates as a compiled lattice.
MOTIF = "lattice"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
TITLE = "A Domain Language for Specifying Controlled Methods"
SUBTITLE = "Staged Validation and Deterministic Compilation for Method Specification, Informed by BPL"
CAPTION = "Staged validation gates lattice-work into a deterministically compiled method plan."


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
