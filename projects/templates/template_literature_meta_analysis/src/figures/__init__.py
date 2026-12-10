"""Figure modules for the literature meta-analysis exemplar: the deterministic cover art.

This ``src/figures`` tree maps to the canonical ``template_literature_meta_analysis``
namespace (see ``pyproject.toml``'s ``[tool.setuptools.package-dir]``), so the module
imports as ``template_literature_meta_analysis.figures.cover_art``.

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
