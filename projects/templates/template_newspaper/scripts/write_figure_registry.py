#!/usr/bin/env python3
"""Publish ``output/figures/figure_registry.json`` for the newspaper exemplar.

Thin orchestrator: every declaration names a real tracked output figure and the
function in ``src/newspaper/figures.py`` that produced it. The shared writer
refuses to publish unless all declared files exist and every label/caption is
complete.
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

FIGURE_REGISTRY_SCHEMA = "template-newspaper-figure-registry-v1"
_FIGURES = "src/newspaper/figures.py"


@dataclass(frozen=True)
class FigureSpec:
    """One declared, already-generated newspaper figure or advertisement graphic."""

    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


def _scene(label: str, filename: str, caption: str, alt_text: str, function: str) -> FigureSpec:
    """Build one scene or chart declaration with its producer function."""
    return FigureSpec(
        label=label,
        filename=filename,
        caption=caption,
        generated_by=f"{_FIGURES}::{function}",
        alt_text=alt_text,
    )


FIGURE_SPECS: tuple[FigureSpec, ...] = (
    _scene(
        "fig:newspaper_harbor",
        "harbor.png",
        "Pilings for the inner-boat-basin float system near Citizens Dock, with the Battery Point light beyond the breakwater.",
        "Halftone harbor scene with boats and pilings in the inner basin and the lighthouse on the breakwater.",
        "harbor_scene",
    ),
    _scene(
        "fig:newspaper_lighthouse",
        "lighthouse.png",
        "The 1856 Battery Point Lighthouse, reachable on foot only at low tide.",
        "Halftone illustration of the Battery Point Lighthouse above the tideline.",
        "lighthouse_scene",
    ),
    _scene(
        "fig:newspaper_lily_fields",
        "lily_fields.png",
        "Furrowed Easter-lily bulb fields running toward the morning fog north of Smith River.",
        "Rows of bulb fields recede into coastal fog.",
        "lily_fields_scene",
    ),
    _scene(
        "fig:newspaper_redwoods",
        "redwoods.png",
        "Old growth along unpaved Howland Hill Road in Jedediah Smith Redwoods State Park.",
        "Tall redwood trunks line a narrow forest road.",
        "redwoods_scene",
    ),
    _scene(
        "fig:newspaper_baseball",
        "baseball.png",
        "Del Norte players celebrate a walk-off ninth-inning single at Bob Maready Field.",
        "Baseball players mob home plate after a walk-off hit.",
        "baseball_scene",
    ),
    _scene(
        "fig:newspaper_crab_boat",
        "crab_boat.png",
        "The F/V Marie Elise runs for the inner basin stacked with crab pots at the close of the Dungeness season.",
        "Fishing boat stacked with crab pots approaching the harbor.",
        "crab_boat_scene",
    ),
    _scene(
        "fig:newspaper_crab_landings",
        "crab_landings.png",
        "Monthly Dungeness landings at Crescent City Harbor, in thousands of pounds.",
        "Line chart of monthly Dungeness crab landings across the season.",
        "crab_landings_chart",
    ),
    _scene(
        "fig:newspaper_weather_7day",
        "weather_7day.png",
        "Seven-day forecast highs and lows for Crescent City.",
        "Seven-day temperature chart with high and low series.",
        "weather_chart",
    ),
    _scene(
        "fig:newspaper_tides",
        "tides.png",
        "A representative 24-hour tide curve for the harbor's mixed semidiurnal pattern.",
        "Line chart of two unequal high tides and two unequal low tides over 24 hours.",
        "tide_chart",
    ),
    _scene(
        "fig:newspaper_ad_bakery",
        "ad_bakery.png",
        "Foglight Bakery advertisement graphic.",
        "Bakery advertisement logo with bread and fog motifs.",
        "ad_bakery_logo",
    ),
    _scene(
        "fig:newspaper_ad_realty",
        "ad_realty.png",
        "Harbor View Realty advertisement graphic.",
        "Realty advertisement logo with a house and shoreline motif.",
        "ad_realty_logo",
    ),
    _scene(
        "fig:newspaper_ad_grocery",
        "ad_grocery.png",
        "Citizens Dock Market advertisement graphic.",
        "Grocery advertisement logo with produce and fish motifs.",
        "ad_grocery_logo",
    ),
    _scene(
        "fig:newspaper_ad_festival",
        "ad_festival.png",
        "Sea & Redwoods Festival advertisement banner.",
        "Festival advertisement banner with sea and redwood motifs.",
        "ad_festival_banner",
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
