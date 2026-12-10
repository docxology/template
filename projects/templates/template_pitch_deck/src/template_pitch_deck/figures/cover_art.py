"""Cover art: budget-tier slide matrix in the deck's own theme.

Thin spec over the shared deterministic cover canvas
(``infrastructure/rendering/cover_canvas.py``): one :class:`CoverSpec` —
the ``grid`` motif (a slide-matrix reading with rows as budget tiers) and
a palette derived at render time from the declared ``project_config.deck``
theme, keeping DeckTheme discipline: the cover's base is the theme black
and its accent the theme's first highlight. Every drawn colour derives
from ``CoverPalette(base, accent)`` and the composition is a pure function
of :data:`COVER_SEED`, so re-renders are byte-identical in one environment.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover
from infrastructure.rendering.slide_deck import DeckTheme

#: Deterministic composition seed (fixed literal, pinned for byte-identical re-renders).
COVER_SEED = 419

#: Canvas size: the smallest portrait canvas whose upper text band fits the
#: wrapped title/subtitle line counts (4 title lines + 2 subtitle lines at the
#: default 1600px width); the canvas default (1600, 2133) refuses this text.
SIZE: tuple[int, int] = (1600, 2240)

#: Design-contract §B motif: the budget-tier slide matrix (plain grid cells;
#: the §D QR-accent flourish is not part of the shared canvas composer).
MOTIF = "grid"

#: Manuscript text blocks, grounded in the ``paper:`` block of ``manuscript/config.yaml``.
#: The config title's ``template_pitch_deck:`` prefix is elided on the cover:
#: that 20-character word exceeds the canvas's single-word band at title size
#: at *any* canvas size (the refusal is scale-invariant), so the cover carries
#: the paper's descriptive title.
TITLE = "Reproducible, Validated Pitch-Deck Generation"
SUBTITLE = "Short/Medium/Long PDF+PPTX decks from one token-resolved content source"
CAPTION = "A budget-tier slide matrix in deck black, filled cells picking up the red highlight."


def resolve_palette(project_root: Path) -> CoverPalette:
    """Derive the cover palette from the declared DeckTheme.

    Reads ``project_config.deck.theme`` from ``manuscript/config.yaml`` and
    falls back to :class:`DeckTheme` defaults when no theme is declared, so
    the cover always traces back to the deck's own black/highlight hexes.
    """
    config_path = project_root / "manuscript" / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    project_config = config.get("project_config") or {}
    deck = project_config.get("deck") or {}
    theme = DeckTheme(**(deck.get("theme") or {}))
    return CoverPalette(base=theme.black, accent=theme.highlight_1)


def build_cover_spec(project_root: Path) -> CoverSpec:
    """Return this exemplar's single deterministic cover request."""
    return CoverSpec(
        seed=COVER_SEED,
        size=SIZE,
        palette=resolve_palette(project_root),
        motif=MOTIF,
        title=TITLE,
        subtitle=SUBTITLE,
        caption=CAPTION,
    )


def render_cover_art(project_root: Path, output_dir: Path) -> CoverManifest:
    """Render the cover into *output_dir* (created if absent) and return the manifest."""
    return render_cover(build_cover_spec(project_root), output_dir)


__all__ = [
    "CAPTION",
    "COVER_SEED",
    "MOTIF",
    "SIZE",
    "SUBTITLE",
    "TITLE",
    "build_cover_spec",
    "render_cover_art",
    "resolve_palette",
]
