# Reproducing a repository measurement

Seven chapters follow one measurement from the source tree to a published figure. Start with the [introduction](02_introduction.md) for a runnable example. The [guide](../docs/manuscript_guide.md) describes the metrics, figures and chapter order.

Keep the source templates here. The analysis fills the numbered files in `output/manuscript/` and copies `preamble.md`, `config.yaml` and `references.bib` alongside them.

## Regenerate placeholders + outputs

From repo root:

```bash
uv run python projects/templates/template_template/scripts/generate_manuscript_metrics.py
```

Location note: this tree is git-tracked at **`projects/templates/template_template`**, so standard `./run.sh` discovery applies; canonical exemplars authoritative list → `docs/_generated/active_projects.md`.
