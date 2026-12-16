# Results

## Multi-Project Pipeline Execution

The analysis counts test functions in three example projects. Each uses the same set of core stages. A parameterized function can supply several test cases, so a test runner may report a larger number. The final column gives the configured target.

| Project | Core stages | Test functions | Coverage floor |
|:-------------------|------------:|-----------------:|----------------:|
| Code | ${pipeline_stages_core_only} | ${project_template_code_project_test_count} | ${coverage_floor_project}% |
| Prose | ${pipeline_stages_core_only} | ${project_template_prose_project_test_count} | ${coverage_floor_project}% |
| AutoResearch | ${pipeline_stages_core_only} | ${project_template_autoresearch_project_test_count} | ${coverage_floor_project}% |

## Reading the inventory

The architecture diagram [@fig:template-architecture] connects the infrastructure inventory to the projects that use it. The letters A, R and S mark the presence of agent instructions, a README and a skill guide.

![Shared infrastructure and the projects that use it.](../output/figures/architecture_overview.png){#fig:template-architecture data-slide-manifest="../output/figures/architecture_overview.panels.json"}

The stage diagram [@fig:template-pipeline-flow] shows which tags a reader can use to select a subset of stages. The file counts in [@fig:template-module-inventory] help locate large packages for closer inspection.

![Pipeline stages in declaration order with their selection tags.](../output/figures/pipeline_stages.png){#fig:template-pipeline-flow data-slide-manifest="../output/figures/pipeline_stages.panels.json"}

![Infrastructure directories ranked by Python file count.](../output/figures/module_inventory.png){#fig:template-module-inventory data-slide-manifest="../output/figures/module_inventory.panels.json" height="210mm" style="height: auto !important;"}

## Comparative Feature Analysis

The heatmap [@fig:template-comparative-matrix] compares 14 capabilities across ten tools. Yellow marks partial support or a feature supplied by a plugin. For instance, workflow lineage can identify the job that produced a data file while leaving the connection to a published sentence unspecified. The [appendix tables](08f_appendix_matrix.md#appendix-matrix) give the ratings and explain these distinctions.

![Green indicates native support, yellow partial support and red an absent capability.](../output/figures/comparative_feature_matrix.png){#fig:template-comparative-matrix data-slide-manifest="../output/figures/comparative_feature_matrix.panels.json"}
