# Methods

## Measuring the repository

The project keeps its analysis in `src/`, its tests in `tests/` and its narrative in `manuscript/`. The shared infrastructure runs the analysis and converts the manuscript into documents. To repeat a measurement, record the source revision and use its dependency lockfile. Keep the analysis output with the rendered copy so another reader can check which values the build used [@gentleman2007research].

The inventory first enumerates the immediate directories under `infrastructure/`, skipping names that start with a dot or underscore. It then checks each directory for `__init__.py`. Adding a configuration directory increases the first count. Adding the package marker increases the second. The [package list](06_infrastructure_modules.md#infrastructure-module-reference) makes the second count independently checkable.

## From analysis to a document

The pipeline declares ${pipeline_stages_declared} stages in `infrastructure/core/pipeline/pipeline.yaml`. The runner selects ${pipeline_stages_default_full} stages for a default full run and ${pipeline_stages_core_only} for core mode. Dependencies determine the execution order. Core mode skips stages tagged for language models.

The analysis writes the inventory to JSON and fills the manuscript's named fields in a separate output directory. Each of the four figures has a panel manifest that tells the slide renderer how to split a large image. The plotting code uses a ${figure_font_floor_pt} point reference size for primary labels and a resolution of ${figure_dpi} dots per inch.

## Checking the result

The configured coverage floors are ${coverage_floor_infrastructure}% for infrastructure and ${coverage_floor_project}% for this project. To establish actual coverage, run the tests on the recorded revision and inspect the coverage report. Then compare the JSON counts to the abstract and check the labels on the rendered figures. A passing test of the counting rule alone cannot detect a clipped label.
