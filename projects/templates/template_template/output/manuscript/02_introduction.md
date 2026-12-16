# Introduction

Suppose a team adds a directory of configuration files to a research repository. The directory count rises while the number of Python packages stays the same. A plot that counts directories and a sentence that calls them all packages now disagree, even if the software runs successfully.

## The Gap

This distinction between successful execution and agreement with a recorded result matters in practice. Pimentel et al. [@pimentel2019jupyter] studied a corpus of 1.4 million Jupyter notebooks. Among the valid notebooks in their execution study, 24.11% ran without errors and 4.03% reproduced the recorded results.

The research compendium brings code, data and narrative together [@gentleman2007research]. We ask how a reader can trace a statement in such a compendium back to a specific source revision. We examine six concerns in `template/`.

- Order the analysis steps and require tests to pass.
- Render the same manuscript in several formats.
- Record the origin of an artifact and use a cryptographic hash to check its contents.
- Keep each project's inputs and outputs separate in a shared repository.
- Document identifiers, metadata and licenses for reuse under the FAIR principles for research software [@barker2022fair4rs].
- Give software agents explicit instructions about the files and commands each project uses.

## Reproducing a count

From the root of a prepared `docxology/template` checkout, run the analysis for this paper.

```sh
uv run python scripts/pipeline/stage_02_analysis.py \
  --project templates/template_template
```

Open `output/data/metrics.json` under `projects/templates/template_template`. Compare `module_count` and `importable_package_count` with the two counts in `output/manuscript/00_abstract.md`. To check the distinction independently, inspect `infrastructure/config` and `infrastructure/core`. Both contribute to the directory count. Only the latter contains the package marker `__init__.py`.

The [methods](03a_architecture.md#methods) describe the build. The [results](04_results.md#results) show the inventory, and the [module reference](06_infrastructure_modules.md#infrastructure-module-reference) explains what each package does.

## Scope

The project measurements cover the following public exemplars. The analysis reads their published directory names from the repository's public project registry.

`templates/template_active_inference`, `templates/template_advanced_literature_review`, `templates/template_autopoiesis`, `templates/template_autoresearch_project`, `templates/template_autoscientists`, `templates/template_code_project`, `templates/template_data_descriptor`, `templates/template_eda_notebook`, `templates/template_experiment_tree`, `templates/template_formal`, `templates/template_gold_refinement`, `templates/template_literature_meta_analysis`, `templates/template_madlib`, `templates/template_methods_paper`, `templates/template_newspaper`, `templates/template_pitch_deck`, `templates/template_pools_rules_tools`, `templates/template_prose_project`, `templates/template_redacted_report`, `templates/template_registered_report`, `templates/template_search_project`, `templates/template_sia`, `templates/template_storybook`, `templates/template_template`, `templates/template_textbook`
