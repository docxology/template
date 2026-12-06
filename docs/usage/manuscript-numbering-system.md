# Manuscript Section Numbering

Number file prefixes to set the order of a flat manuscript. Assign each section
a stable label such as `{#sec:methods}` and refer to it with `[@sec:methods]`.
The renderer assigns visible section numbers. See
[manuscript semantics](../guides/manuscript-semantics.md#5-sections).

## File order

| Prefix | Use |
| --- | --- |
| `00_`, `01_`, and subsequent digit prefixes | Main sections. Use consistent zero padding to put them in lexical order. |
| `S01_`, `S02_`, and subsequent `S` prefixes | Supplemental material after the main sections. |
| `98_` | Optional glossary, after the supplemental material. |
| `99_` | References, after the other authored Markdown sections. |

For example, the [Code exemplar manuscript](../../projects/templates/template_code_project/manuscript/)
runs from `00_abstract.md` through `07_scope_and_related_work.md`, then
`99_references.md`. If your manuscript needs extra sections, use names such
as `08_acknowledgments.md`, `09_appendix.md`, or
`S01_supplemental_methods.md`.

The [discovery function](../../infrastructure/rendering/manuscript_discovery.py)
also handles supporting files. Unprefixed content comes before references.
It skips `README.md`, `AGENTS.md`, `SYNTAX.md`, and `preamble.md` as
section inputs, and omits assembled `complete.md` when numbered
sections are present. Native LaTeX inputs retain their separate ordering.
When enabled, generated publication bookends surround the manuscript,
including the references.

For nested layouts, the [Textbook manuscript config](../../projects/templates/template_textbook/manuscript/config.yaml)
shows the declared front matter, unit, and appendix ordering.

## Inspect and validate

From a [prepared checkout](../guides/startup-and-setup.md), inspect the
renderer's actual discovery order for the Code exemplar:

```bash
uv run --no-sync --offline python - <<'PY'
from pathlib import Path

from infrastructure.rendering.manuscript_discovery import discover_manuscript_files

manuscript = Path("projects/templates/template_code_project/manuscript")
for section in discover_manuscript_files(manuscript):
    print(section.relative_to(manuscript))
PY
```

After reordering, rebuild the enabled [output formats](output-formats.md) and
check section links, captions, and citation targets in each output. Keep labels
stable when filenames move.

## Migrate an earlier layout

Older layouts used `07_references.md` and a separate `markdown/` glossary
staging directory. When moving current source into the numbered layout, put
references in `99_references.md`. A project that generates a glossary can
declare a destination such as `98_symbols_glossary.md`. See
[documentation generation](../modules/modules-guide.md#documentation-generation)
for the generator and arguments.
