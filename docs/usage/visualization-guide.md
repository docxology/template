# Visualization Guide

## Overview

This guide covers the supported pattern for producing source-bound,
publication figures. Plotting code is project-owned; there is no generic
`VisualizationEngine` or `plot_line` API in the canonical exemplar.

## Canonical pattern

1. Compute values in tested `projects/<qualified-name>/src/` functions.
2. Use a thin analysis script to draw and save the figure under the project's
   `output/figures/` directory.
3. Declare the label, filename, visible caption, generator, and concise alt
   text in a project-owned figure specification.
4. Publish a fail-closed `figure_registry.json` with
   `publish_generated_figures()` or `write_generated_figure_registry()`.
5. Reference the figure in manuscript source with Pandoc image syntax and
   `[@fig:label]`.

```python
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from infrastructure.documentation import write_generated_figure_registry


@dataclass(frozen=True)
class FigureSpec:
    label: str
    filename: str
    caption: str
    generated_by: str
    alt_text: str


output_dir = Path("projects/templates/template_code_project/output/figures")
output_dir.mkdir(parents=True, exist_ok=True)
figure_path = output_dir / "convergence.png"

# `iterations` and `objective_values` must come from tested project analysis.
fig, ax = plt.subplots()
ax.plot(iterations, objective_values, marker="o", label="Objective")
ax.set(xlabel="Iteration", ylabel="Objective value")
ax.legend()
fig.savefig(figure_path, dpi=300, bbox_inches="tight")
plt.close(fig)

spec = FigureSpec(
    label="fig:convergence",
    filename=figure_path.name,
    caption="Objective value by optimization iteration.",
    generated_by="scripts.optimization_analysis:main",
    alt_text="Line plot in which the objective decreases across iterations.",
)
write_generated_figure_registry(
    output_dir / "figure_registry.json",
    [spec],
    [figure_path],
    schema_version="1.0",
)
```

Use the same analysis outputs to inject any changing statistics into the
caption or nearby prose. Do not copy numbers from a plot into manuscript text.

## Figure metadata registration

`FigureManager` stores label-indexed metadata and registry identifiers for
interactive or project-owned registration. Its supported operations are
`register_figure`, `get_figure`, `get_all_figures`, and `generate_figure_list`;
constructing a manager reloads its persisted JSON registry.

Pipeline publication uses the generated-registry APIs in the canonical example
above so a missing output cannot acquire a complete publication registry.
Manuscript images use Pandoc syntax and bracket-cite references:

```markdown
![Objective value by optimization iteration.](../output/figures/convergence.png){#fig:convergence width=80%}

[@fig:convergence] shows the optimization trajectory.
```

See [Image Management](image-management.md) for metadata registration,
cover artwork, and manuscript preflight.

## Scientific and accessibility checks

- State the population, denominator, units, uncertainty definition, and
  statistical comparison represented by the plot.
- Bind plotted values, annotations, captions, and manuscript statistics to the
  same canonical analysis output.
- Use colorblind-considerate palettes and redundant encodings such as marker
  shape, line style, or direct labels; verify grayscale and contrast.
- Keep the visible caption and concise alt text distinct. For a complex figure,
  add a nearby prose or appendix description of relationships that concise alt
  text cannot convey.
- Inspect fonts, clipping, panel labels, legends, and uncertainty displays at
  final render size in every enabled output format.
- Record the generating function and publish the figure registry only after all
  declared files exist.

See [Manuscript Semantics](../guides/manuscript-semantics.md) for the canonical
authoring and accessibility contract.

## House standards for generated visuals

Generated covers, graphical abstracts, diagrams, and inspection sheets follow
the same standards as manuscript figures. The modules cited below are the live
reference implementations; keep new generators consistent with them rather
than introducing a second visual convention.

### Dual PNG and SVG emission

Emit a raster and an editable vector from the same render call. The shared
cover canvas (`infrastructure/rendering/cover_canvas.py::render_cover`) writes
`<stem>.png` and `<stem>.svg` together, pins `svg.hashsalt`, sets fixed PNG
`Software` metadata, and omits timestamps from the SVG so repeated renders are
byte-identical within one environment. Cover determinism is locked by
`projects/templates/template_formal/tests/colony/test_cover_art.py`, which
asserts same-seed byte identity and different-seed divergence. Do not ship a
PNG without its SVG source, and do not claim cross-version byte identity that
fonts and anti-aliasing cannot guarantee.

### Manifests carry `generated_by`

Every generated visual set writes a machine-readable sidecar manifest with the
schema, output paths, `generated_by`, and measured render evidence. The cover
canvas records `CoverManifest` (`schema: template-cover-canvas-v1`) with
dimensions, non-white fraction, colour variance, and byte sizes; the gold
exemplar's `projects/templates/template_gold_refinement/src/template_gold_refinement/cover_visualization.py`
writes `template-gold-refinement-cover-v1` with the same measured fields and a
qualified `generated_by` entry point. A manifest records what was produced; it
is provenance evidence, not a publication acceptance receipt.

### Typography floor

Declare type sizes by role and refuse output below the floor instead of
silently shrinking text. `projects/templates/template_active_inference/src/roadmap_tracks/visualization_contract.py`
defines `MIN_TYPOGRAPHY_POINTS` for titles, headers, axis labels, ticks,
legends, annotations, table cells, and dense matrix labels. The cover canvas
enforces `CoverSpec.typography_floor_pt` (default 9pt) against every derived
title/subtitle/caption size and raises before writing a raster that would
violate it. Check the final render at its delivered size in every enabled
format.

### Palette derivation discipline

Limit declared palette inputs and derive the rest by pure transforms. A
`CoverPalette` in `infrastructure/rendering/cover_canvas.py` takes only `base`
and `accent`; `deep`, `light`, and `highlight` are deterministic HSL steps, and
every drawn cover colour traces back to those two inputs. `DeckTheme` in
`infrastructure/rendering/slide_deck.py` is the slide counterpart: one black and
white base with configurable highlight colours shared by PDF and PPTX
renderers. Do not fork per-project palettes or hard-code an untraceable colour;
keep the contrast gate (the cover canvas enforces a 3:1 large-text floor) and
verify grayscale and colour-blind readability.

### Cover and graphical-abstract alt text

Every `paper.cover` or `book.cover` declaration must carry non-empty `alt`
text that describes the visible composition and its meaning, not the filename.
The hero contact sheet generator fails closed when a declared cover lacks alt
text or its image path does not resolve. Graphical abstracts are registered as
auxiliary publication assets (see the `KNOWN_AUXILIARY_VISUALIZATIONS`
classification in the Active Inference visualization contract) rather than
numbered manuscript figures, and they carry their own descriptive alt text.
Keep concise alt text distinct from the visible caption and add nearby prose
when relationships exceed what alt text can convey.
