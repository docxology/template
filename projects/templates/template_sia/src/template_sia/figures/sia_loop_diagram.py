"""Comprehensive SIA loop topology diagram — publication-quality variant.

Renders the three-agent Meta → Target → Feedback cycle as a polished
box-and-arrow diagram suitable for embedding in a manuscript PDF:

* rounded, shaded node boxes with bold labels and role subtitles,
* curved arrows with arrowheads styled from the PALETTE,
* a generation-counter annotation at the bottom,
* white background, Agg backend (headless).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from .figure_registry import FIGURE_SPECS, PALETTE, figure_path

# ── layout constants ───────────────────────────────────────────────────────────
_DPI = 160
_FIG_W, _FIG_H = 7.2, 3.4
_BOX_W, _BOX_H = 1.8, 0.9
_BOX_Y = 1.8
_BOX_PAD = 0.12
_NODES = [
    (1.0, _BOX_Y, "Meta", "proposes agent"),
    (4.0, _BOX_Y, "Target", "runs & records"),
    (7.0, _BOX_Y, "Feedback", "reads & improves"),
]
_ARROW_Y = _BOX_Y + _BOX_H / 2  # arrow passes through box midpoint
_INK = PALETTE["ink"]
_BOX_FACE = PALETTE["box_face"]
_BOX_EDGE = PALETTE["box_edge"]
_ARROW_COLOR = PALETTE["arrow"]
_ANNOT = PALETTE["annotation"]


def write_sia_loop_topology(project_root: Path) -> Path:
    """Render a publication-quality Meta → Target → Feedback loop diagram."""
    project_root = project_root.resolve()
    spec = FIGURE_SPECS[1]  # sia_loop_topology
    out = figure_path(project_root, spec)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig = _loop_figure()
    try:
        fig.savefig(
            out,
            dpi=_DPI,
            metadata={"Software": None, "Creation Time": None, "Date": None},
        )
    finally:
        plt.close(fig)
    return out


def _loop_figure() -> Figure:
    """Lay out the full cycle using the painted box edges as connection points."""
    fig, ax = plt.subplots(figsize=(_FIG_W, _FIG_H))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_xlim(0, 9.5)
    ax.set_ylim(0, 3.8)
    ax.axis("off")

    # ── draw node boxes ────────────────────────────────────────────────────────
    for x, y, label, subtitle in _NODES:
        patch = FancyBboxPatch(
            (x, y),
            _BOX_W,
            _BOX_H,
            boxstyle=f"round,pad={_BOX_PAD}",
            linewidth=1.6,
            edgecolor=_BOX_EDGE,
            facecolor=_BOX_FACE,
            zorder=3,
        )
        ax.add_patch(patch)
        ax.text(
            x + _BOX_W / 2,
            y + _BOX_H * 0.62,
            label,
            ha="center",
            va="center",
            fontsize=11,
            fontweight="bold",
            color=_INK,
            zorder=4,
        )
        ax.text(
            x + _BOX_W / 2,
            y + _BOX_H * 0.25,
            subtitle,
            ha="center",
            va="center",
            fontsize=7.5,
            color=_ANNOT,
            zorder=4,
        )

    # ── draw arrows ────────────────────────────────────────────────────────────
    # The rounded box style extends each side beyond the rectangle supplied to Matplotlib.
    for left, right, caption in zip(_NODES[:-1], _NODES[1:], ("gen n", "results.json"), strict=True):
        start = left[0] + _BOX_W + _BOX_PAD
        end = right[0] - _BOX_PAD
        ax.add_patch(
            FancyArrowPatch(
                (start, _ARROW_Y),
                (end, _ARROW_Y),
                arrowstyle="-|>",
                shrinkA=3,
                shrinkB=3,
                mutation_scale=14,
                linewidth=1.6,
                color=_ARROW_COLOR,
                zorder=2,
            )
        )
        ax.text((start + end) / 2, _ARROW_Y + 0.18, caption, ha="center", fontsize=7.5, color=_ANNOT)

    # Feedback → Meta runs between the bottom edges, with the arrow tip clear of the border.
    feedback = _NODES[-1][0] + _BOX_W / 2
    meta = _NODES[0][0] + _BOX_W / 2
    bottom = _BOX_Y - _BOX_PAD
    ax.add_patch(
        FancyArrowPatch(
            (feedback, bottom),
            (meta, bottom),
            arrowstyle="-|>",
            shrinkA=4,
            shrinkB=4,
            mutation_scale=14,
            linewidth=1.6,
            color=_ARROW_COLOR,
            connectionstyle="arc3,rad=-0.38",
            zorder=2,
        )
    )
    ax.text(
        (feedback + meta) / 2,
        bottom - 0.5,
        "improvement.md  →  gen n+1",
        ha="center",
        fontsize=7.5,
        color=_ANNOT,
    )

    # ── generation counter ────────────────────────────────────────────────────
    ax.text(
        4.75,
        0.22,
        "generation  n  →  n+1",
        ha="center",
        fontsize=9,
        color=_ANNOT,
        style="italic",
    )

    # ── title ─────────────────────────────────────────────────────────────────
    ax.set_title(
        "SIA loop topology",
        fontsize=11,
        color=_INK,
        pad=6,
        loc="center",
    )

    fig.tight_layout(pad=0.8)
    return fig


__all__ = ["write_sia_loop_topology"]
