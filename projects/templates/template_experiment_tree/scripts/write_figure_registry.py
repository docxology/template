#!/usr/bin/env python3
"""Publish ``output/figures/figure_registry.json`` for the experiment-tree exemplar.

Thin orchestrator: the registry declares the generated node-graph overview and
the function that produced it. Cover art stays a title-page asset rather than a
numbered manuscript figure, so it is deliberately absent here. The shared
writer refuses to publish unless the declared file exists.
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

FIGURE_REGISTRY_SCHEMA = "template-experiment-tree-figure-registry-v1"


@dataclass(frozen=True)
class FigureSpec:
    """One declared, already-generated experiment-tree figure."""

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


FIGURE_SPECS: tuple[FigureSpec, ...] = (
    FigureSpec(
        label="fig:experiment_tree_overview",
        filename="experiment_tree_overview.png",
        caption=(
            "Deterministic node-graph overview of the experiment tree: one root, "
            "recorded branch experiments, and frozen leaf results."
        ),
        generated_by=(
            "src/template_experiment_tree/figures/experiment_tree_overview.py::render_experiment_tree_overview"
        ),
        alt_text=("A node tree grows downward from a single root through branch nodes to bright frozen leaf results."),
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
