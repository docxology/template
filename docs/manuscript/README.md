# Research Project Template infrastructure manuscript

This methods manuscript describes the shared stage runner, how it resolves
manuscript source, and what its output verification records. It is the
root repository's manuscript source. Each exemplar under
[`projects/templates/`](../../projects/templates/) owns its own manuscript.
The earlier infrastructure publication is identified in
[`CITATION.cff`](../../CITATION.cff).

The renderer assembles the numbered Markdown sections in filename order.
The [manuscript configuration](config.yaml) sets publication metadata and
enables PDF in `render.formats`. The [preamble](preamble.md) supplies PDF
typesetting, and the [bibliography](references.bib) supplies citations.

The diagram's editable Graphviz source, PNG, figure registry, and regeneration
command are in the [figure guide](figures/README.md).

For current project layouts, edition settings, covers, numbered equations,
and source-bound verification, see the
[standalone manuscript contract](../guides/manuscript-semantics.md#standalone-manuscript-contract).

## Render and validate

Use a clean checkout of this manuscript source and a separate checkout of
the [Template revision cited in the manuscript](https://github.com/docxology/template/tree/87704feae0a4490ef7dad9c931d268e8c30273c2).
Install Git, uv, Pandoc, XeLaTeX, and the TeX packages in the
[setup guide](../guides/startup-and-setup.md). The locked runner uses
Python 3.14 by default.

Run from the root of the clean source checkout.

```bash
source_checkout="$(pwd -P)"
project_name="${source_checkout##*/}"
project="working/$project_name"
renderer_checkout="$(mktemp -d)/template"
mkdir -p output/figures
cp docs/manuscript/figures/pipeline-evidence.png docs/manuscript/figures/figure_registry.json output/figures/

git clone https://github.com/docxology/template.git "$renderer_checkout"
git -C "$renderer_checkout" checkout --detach 87704feae0a4490ef7dad9c931d268e8c30273c2
cd "$renderer_checkout"
uv sync --locked
mkdir -p projects/working
ln -s "$source_checkout" "projects/$project"
uv run --no-sync python scripts/pipeline/stage_03_render.py --project "$project"
uv run --no-sync python scripts/pipeline/stage_04_validate.py --project "$project"
```

The registration uses the physical source checkout name so the renderer and
validator agree on the PDF filename. The build resolves `docs/manuscript/`
and writes to `output/` in the source checkout. In a checkout named
`template`, open `output/pdf/template_combined.pdf` and check the ordered
sections, pipeline diagram, and bibliography. Check the verdict in
`output/reports/validation_report.md` and the source bindings in
`output/reports/rendered_provenance.json`.

To build HTML alongside the PDF, set `ENABLE_HTML=1` on both stage commands
and open `output/web/index.html` in the source checkout.
