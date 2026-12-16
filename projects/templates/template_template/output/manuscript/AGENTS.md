# Template manuscript

This paper uses its own repository as a case study. Edit the numbered Markdown files in `manuscript/`. The analysis script `scripts/generate_manuscript_metrics.py` writes `output/data/metrics.json` and fills the numbered chapters in `output/manuscript/`. Regenerate those files after changing the source. For repository totals that change between releases, link to the [generated counts](https://github.com/docxology/template/blob/main/docs/_generated/COUNTS.md).

## Chapters

| File | Section | Check when editing |
|------|---------|--------------------|
| `00_abstract.md` | Abstract | Distinguish directories from packages. |
| `02_introduction.md` | Introduction | Keep the reproducible example, the six concerns and the public roster. |
| `03a_architecture.md` | Methods | Derive stage selection, coverage floors and figure settings from their sources. |
| `04_results.md` | Results | Keep the four figure labels and panel manifests with their images. |
| `05c_comparison.md` | Discussion | Keep the links to the matrix and the evidence behind numerical claims. |
| `06_infrastructure_modules.md` | Infrastructure Module Reference | Give every importable package its own subsection. |
| `08f_appendix_matrix.md` | Comparative Tool Matrix | Check both tables, the order of the ratings and all attributed notes against the figure. |

Keep `references.bib`, `config.yaml` and `preamble.md` with the chapters. Check citations against the bibliography and numerical claims against `data/claim_ledger.yaml`. Preserve heading anchors when moving text between files.

## Token catalog (selected)

| Token | Meaning |
|-------|---------|
| `${module_count}` | Immediate infrastructure subdirectories included by discovery |
| `${importable_package_count}` | Discovered directories with an `__init__.py` marker |
| `${total_infra_python_files}` | Python files counted across the discovered directories |
| `${module_core_python_file_count}` | Python files in `infrastructure/core/` and its subdirectories |
| `${pipeline_stages_declared}` | Stages declared in `pipeline.yaml` |
| `${pipeline_stages_default_full}` | Stages selected by the default full run |
| `${pipeline_stages_core_only}` | Stages selected by core mode |
| `${coverage_floor_infrastructure}` | Coverage threshold from `ResolvedTestingConfig` |
| `${coverage_floor_project}` | This project's coverage threshold in `pyproject.toml` |
| `${figure_font_floor_pt}` | Reference size for primary labels in points |
| `${figure_dpi}` | Figure resolution in dots per inch |
| `${stage_count}` | Numbered scripts discovered separately from the pipeline declarations |
| `${public_exemplar_list}` | Public project names from `public_scope` |
| `${project_template_code_project_test_count}` | Test functions in the Code project |
| `${project_template_prose_project_test_count}` | Test functions in the Prose project |
| `${project_template_autoresearch_project_test_count}` | Test functions in the AutoResearch project |
| `${project_template_template_test_count}` | Test functions in this project |
| `${project_template_search_project_test_count}` | Test functions in the Search project |
