"""Deterministic cover-art spec for template_storybook.

This module owns only the exemplar's declared cover identity — palette,
motif, seed, caption and display text. The display title/subtitle are
condensed from the ``manuscript/config.yaml`` paper metadata to fit the
shared canvas's typography budget. Every pixel, colour derivation and
fail-closed gate lives in ``infrastructure.rendering.cover_canvas``; a
successful render is geometry evidence, not publication acceptance. This is
the manuscript cover art only — the book's own illustrated pages stay in
``storybook.rendering``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

PROJECT_SLUG = "template_storybook"

#: Stable render seed: first four bytes of the project slug's SHA-256 digest.
#: Derived, never randomised, so identical specs render byte-identical covers.
SEED = int.from_bytes(hashlib.sha256(PROJECT_SLUG.encode("utf-8")).digest()[:4], "big")

#: Warm terracotta field with an ochre accent; the inclined elliptical orbits
#: and their bodies carry the geometric fable shapes on a dark earth ground.
PALETTE = CoverPalette("#AF5230", "#E2A54E")
MOTIF = "orbit"

TITLE = "The Shape Between"
SUBTITLE = "A geometric fable of belonging and reciprocal form"
CAPTION = "three inclined orbits hold their bodies in reciprocal form"


def build_spec() -> CoverSpec:
    """Return this exemplar's declared cover spec."""
    return CoverSpec(
        seed=SEED,
        palette=PALETTE,
        motif=MOTIF,
        title=TITLE,
        subtitle=SUBTITLE,
        caption=CAPTION,
    )


def render_cover_art(project_root: str | Path) -> CoverManifest:
    """Render into ``<project_root>/output/figures`` and return the measured manifest."""
    root = Path(project_root)
    return render_cover(build_spec(), root / "output" / "figures", stem="cover_art")
