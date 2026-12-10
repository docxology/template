#!/usr/bin/env python3
"""Publish ``output/figures/figure_registry.json`` for the pitch-deck exemplar.

Thin orchestrator: every declaration names a real tracked output figure and the
project or stage entry point that produced it. The shared writer refuses to
publish unless all declared files exist and every label/caption is complete.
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

FIGURE_REGISTRY_SCHEMA = "template-pitch-deck-figure-registry-v1"


@dataclass(frozen=True)
class FigureSpec:
    """One declared, already-generated deck figure."""

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


_CHART_RENDERING = "src/template_pitch_deck/chart_rendering.py"
_DIAGRAM_STAGE = "scripts/15_generate_diagrams.py::main"

FIGURE_SPECS: tuple[FigureSpec, ...] = (
    FigureSpec(
        label="fig:coverage_by_exemplar",
        filename="coverage_by_exemplar.png",
        caption="Per-exemplar measured coverage against the shared gate.",
        generated_by=f"{_CHART_RENDERING}::render_coverage_bar_chart",
        alt_text="Horizontal bars rank public exemplars by measured coverage with the aggregate gate marked.",
    ),
    FigureSpec(
        label="fig:test_count_vs_coverage",
        filename="test_count_vs_coverage.png",
        caption="Test volume and coverage are not a tradeoff across the public exemplars.",
        generated_by=f"{_CHART_RENDERING}::render_test_count_vs_coverage_scatter",
        alt_text="Scatter plot of test counts against measured coverage for each public exemplar.",
    ),
    FigureSpec(
        label="fig:infra_subpackage_sizes",
        filename="infra_subpackage_sizes.png",
        caption="Python line counts by infrastructure subpackage.",
        generated_by=f"{_CHART_RENDERING}::render_infra_subpackage_donut",
        alt_text="Donut chart partitioning infrastructure subpackages by Python line count.",
    ),
    FigureSpec(
        label="fig:two_layer_architecture",
        filename="two_layer_architecture.png",
        caption="Two-layer architecture linking infrastructure modules to project code through thin orchestrators.",
        generated_by=_DIAGRAM_STAGE,
        alt_text="Flowchart of infrastructure and project layers connected through share-stage scripts.",
    ),
    FigureSpec(
        label="fig:pipeline_stages",
        filename="pipeline_stages.png",
        caption="The core pipeline stages from environment setup through output copy.",
        generated_by=_DIAGRAM_STAGE,
        alt_text="Flowchart of the core pipeline stages arranged in two rows.",
    ),
    FigureSpec(
        label="fig:integrity_stack",
        filename="integrity_stack.png",
        caption="Integrity gates enforced by the deck, build correctness, and the repository.",
        generated_by=_DIAGRAM_STAGE,
        alt_text="Flowchart grouping the deck content gates, build-correctness gates, and repository-wide gates.",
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
