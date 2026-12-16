# Manuscript guide

The paper follows a measurement from the repository tree into the published document. The [earlier long-form manuscript](https://github.com/docxology/template/tree/3eb31fe774097a36a3cef9d9e3ad386e1509669f/projects/templates/template_template/manuscript) preserves the full pipeline walkthrough, security chapter and reference appendices.

## Reading the paper

| Chapter | What to look for |
|---------|------------------|
| [Abstract](../manuscript/00_abstract.md) | Compare the number of infrastructure directories with the number of packages. |
| [Introduction](../manuscript/02_introduction.md) | Run the example and inspect the public projects included in the study. |
| [Methods](../manuscript/03a_architecture.md) | Follow the counting rule, pipeline selection and checks on the result. |
| [Results](../manuscript/04_results.md) | Read the test counts and the four figures on architecture, pipeline stages, file counts and tool capabilities. |
| [Discussion](../manuscript/05c_comparison.md) | Assess the limits of the tests and the evidence supplied by a file digest. |
| [Infrastructure module reference](../manuscript/06_infrastructure_modules.md) | Find a package by purpose and check the number of Python files under it. |
| [Comparative tool matrix](../manuscript/08f_appendix_matrix.md) | Look up a rating from the heatmap and read the notes on partial support. |

## Reproducing a measurement

Run the analysis and rendering stages from the root of a prepared `docxology/template` checkout.

```sh
uv run python scripts/pipeline/stage_02_analysis.py \
  --project templates/template_template
uv run python scripts/pipeline/stage_03_render.py \
  --project templates/template_template
```

Inspect the following files under `projects/templates/template_template/`.

1. In `manuscript/00_abstract.md`, locate `${module_count}` and `${importable_package_count}`.
2. In `output/data/metrics.json`, compare the values of those fields. An infrastructure directory with `__init__.py` contributes to both counts.
3. In `output/manuscript/00_abstract.md`, verify that the numbers match the JSON. The analysis substitutes tokens in numbered chapters and copies supporting files such as `references.bib` unchanged.
4. Open `output/web/index.html` and `output/pdf/template_template_combined.pdf`. Check that the counts agree across formats and that the figures and their labels are legible.

## Maintaining the source

Use the [chapter and token catalog](../manuscript/AGENTS.md) when adding a measurement. Define how to compute it in `src/template_template/core/introspection.py` or `src/template_template/metrics/metrics.py`. Expose the key through `build_manuscript_metrics_dict()` and test it against a real input in `tests/metrics/test_metrics.py`. Insert the token in a numbered chapter and regenerate the manuscript.

Use Pandoc citations such as `[@pimentel2019jupyter]` with entries in [references.bib](../manuscript/references.bib). Keep numerical evidence in the [claim ledger](../data/claim_ledger.yaml) aligned with the source and its bibliography. When moving a claim, update its source path and any regression reference that names the old section.

The figures in Results use stable labels and panel manifests for slide rendering. Keep each label and its `data-slide-manifest` attribute on the image. Check the comparison figure against both appendix tables and their notes. Keep the section labels on the [comparative analysis](../manuscript/04_results.md) and the [appendix](../manuscript/08f_appendix_matrix.md). Use `[@sec:comparison]` and `[@sec:matrix]` in the manuscript so the combined PDF can link to its own sections.
