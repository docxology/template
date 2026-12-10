"""Figure modules for the experiment-tree exemplar: cover art and node overview.

Import public symbols from their defining modules for explicit source custody.
"""

from .cover_art import (
    CAPTION,
    COVER_SEED,
    MOTIF,
    PALETTE,
    SUBTITLE,
    SIZE,
    TITLE,
    build_cover_spec,
    render_cover_art,
)
from .experiment_tree_overview import (
    OVERVIEW_SEED,
    OVERVIEW_STEM,
    build_overview_spec,
    render_experiment_tree_overview,
)

__all__ = [
    "CAPTION",
    "COVER_SEED",
    "MOTIF",
    "OVERVIEW_SEED",
    "OVERVIEW_STEM",
    "PALETTE",
    "SUBTITLE",
    "SIZE",
    "TITLE",
    "build_cover_spec",
    "build_overview_spec",
    "render_cover_art",
    "render_experiment_tree_overview",
]
