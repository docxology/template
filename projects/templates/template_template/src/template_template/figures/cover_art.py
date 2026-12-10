"""Cover art: the two-layer architecture as a schema-grid cross-section.

Thin spec over the shared deterministic canvas
(:mod:`infrastructure.rendering.cover_canvas`): the house palette seeds in
:mod:`.viz_palette` supply the two architecture-layer hexes (Layer 1
infrastructure blue, Layer 2 project orange), the ``grid`` motif composes the
cross-section, and every drawn colour, position and text block derives from
the single :class:`CoverSpec` built here. Determinism follows the shared
canvas contract: the seeded rng plus the pinned palette render byte-identical
rasters within one environment.
"""

from __future__ import annotations

from pathlib import Path

from infrastructure.rendering.cover_canvas import CoverManifest, CoverPalette, CoverSpec, render_cover

from .viz_palette import ARCH_VIZ_COLORS

#: Fixed determinism seed: the manuscript date ``2026-06-27`` from
#: ``manuscript/config.yaml``; the motif rng must never drift between runs.
COVER_SEED = 20260627

#: Canvas in pixels at the shared COVER_DPI; the default portrait ratio.
COVER_SIZE = (1600, 2133)

#: Text blocks: the title verbatim from ``manuscript/config.yaml``; the
#: subtitle condensed (autopoiesis precedent) because the full line overflows
#: the canvas upper text band; the caption grounds the rendered composition.
COVER_TITLE = "A template/ approach to Reproducible Generative Research"
COVER_SUBTITLE = "From configuration through publication"
COVER_CAPTION = (
    "The two-layer architecture in cross-section: infrastructure and project cells chained across a schema grid."
)


def build_cover_spec() -> CoverSpec:
    """Build the one deterministic cover request for this exemplar."""
    return CoverSpec(
        seed=COVER_SEED,
        size=COVER_SIZE,
        palette=CoverPalette(base=ARCH_VIZ_COLORS["infra"], accent=ARCH_VIZ_COLORS["project"]),
        motif="grid",
        title=COVER_TITLE,
        subtitle=COVER_SUBTITLE,
        caption=COVER_CAPTION,
    )


def render_cover_art(project_dir: Path) -> CoverManifest:
    """Render :func:`build_cover_spec` into ``<project_dir>/output/figures``."""
    output_dir = project_dir / "output" / "figures"
    return render_cover(build_cover_spec(), output_dir)
