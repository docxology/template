#!/usr/bin/env python3
"""Publish ``output/figures/figure_registry.json`` for the prose exemplar.

Thin orchestrator: every declaration names a real tracked output figure and the
project function that produced it. The shared writer refuses to publish unless
all declared files exist and every label/caption is complete.

The two transmission pairing images are auxiliary release checks, not numbered
manuscript figures, so they deliberately stay outside this registry.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
for _path in (PROJECT_ROOT / "src", PROJECT_ROOT.parents[2]):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from infrastructure.documentation.generated_figure_registry import (  # noqa: E402
    write_generated_figure_registry,
)

FIGURE_REGISTRY_SCHEMA = "template-prose-project-figure-registry-v1"


@dataclass(frozen=True)
class FigureSpec:
    """One declared, already-generated prose diagnostic figure."""

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


FIGURE_SPECS: tuple[FigureSpec, ...] = (
    FigureSpec(
        label="fig:section_word_counts",
        filename="section_word_counts.png",
        caption="Per-file word counts across the reviewed manuscript.",
        generated_by="src/template_prose_project/figures/figures.py::plot_section_word_counts",
        alt_text="Horizontal bar chart ranking manuscript files by word count.",
    ),
    FigureSpec(
        label="fig:readability_metrics",
        filename="readability_metrics.png",
        caption="Flesch, Flesch-Kincaid, and Gunning Fog scores per manuscript file.",
        generated_by="src/template_prose_project/figures/figures.py::plot_readability_metrics",
        alt_text="Grouped bars compare the three readability scores side by side for each file.",
    ),
    FigureSpec(
        label="fig:citation_density",
        filename="citation_density.png",
        caption="Citations per 1,000 words for each manuscript file.",
        generated_by="src/template_prose_project/figures/figures.py::plot_citation_density",
        alt_text="Bar chart of citation density by manuscript file.",
    ),
)


def main() -> None:
    """Write the registry after every declared figure exists."""
    figures_dir = PROJECT_ROOT / "output" / "figures"
    written = [figures_dir / spec.filename for spec in FIGURE_SPECS]
    registry = write_generated_figure_registry(
        figures_dir / "figure_registry.json",
        FIGURE_SPECS,
        written,
        schema_version=FIGURE_REGISTRY_SCHEMA,
    )
    print(registry)


if __name__ == "__main__":
    main()
