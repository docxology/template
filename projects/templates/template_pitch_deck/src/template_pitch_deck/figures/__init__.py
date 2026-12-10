"""Figure modules for the pitch-deck exemplar: the deterministic cover art.

Import public symbols from their defining modules for explicit source custody.
"""

from .cover_art import (
    CAPTION,
    COVER_SEED,
    MOTIF,
    SUBTITLE,
    SIZE,
    TITLE,
    build_cover_spec,
    render_cover_art,
    resolve_palette,
)

__all__ = [
    "CAPTION",
    "COVER_SEED",
    "MOTIF",
    "SUBTITLE",
    "SIZE",
    "TITLE",
    "build_cover_spec",
    "render_cover_art",
    "resolve_palette",
]
