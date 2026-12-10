#!/usr/bin/env python3
"""Publish ``output/figures/figure_registry.json`` for the storybook exemplar.

Thin orchestrator: page labels and captions come from the live
``content/story.yaml`` story spec, so the registry follows the story rather
than a copied page list. The shared writer refuses to publish unless every
declared page image and the contact sheet exist.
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
from storybook.rendering import image_output_path  # noqa: E402
from storybook.story import load_storybook  # noqa: E402

FIGURE_REGISTRY_SCHEMA = "template-storybook-figure-registry-v1"
_RENDERING = "src/storybook/rendering.py"


@dataclass(frozen=True)
class FigureSpec:
    """One declared, already-generated storybook image."""

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


def build_figure_specs() -> tuple[FigureSpec, ...]:
    """Return one spec per story page plus the inspection contact sheet."""
    spec = load_storybook(PROJECT_ROOT)
    figures: list[FigureSpec] = []
    for page in spec.pages:
        figures.append(
            FigureSpec(
                label=f"fig:storybook_page_{page.number:02d}_{page.slug}",
                filename=page.filename,
                caption=f"Storybook page {page.number:02d}: {page.title}.",
                generated_by=f"{_RENDERING}::render_story_page",
                alt_text=f"Full-page illustration for {page.title}.",
            )
        )
    figures.append(
        FigureSpec(
            label="fig:storybook_contact_sheet",
            filename="storybook_contact_sheet.png",
            caption="Contact sheet of every storybook page in reading order.",
            generated_by=f"{_RENDERING}::build_contact_sheet",
            alt_text="Grid of page thumbnails labeled by page number and story slug.",
        )
    )
    return tuple(figures)


def main() -> None:
    """Write the registry after every declared image exists."""
    spec = load_storybook(PROJECT_ROOT)
    figures_dir = PROJECT_ROOT / "output" / "figures"
    image_paths = [image_output_path(PROJECT_ROOT, page) for page in spec.pages]
    written = [*image_paths, figures_dir / "storybook_contact_sheet.png"]
    registry = write_generated_figure_registry(
        figures_dir / "figure_registry.json",
        build_figure_specs(),
        written,
        schema_version=FIGURE_REGISTRY_SCHEMA,
    )
    print(registry)


if __name__ == "__main__":
    main()
