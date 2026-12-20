# Prose Project API and pipeline interfaces

The `template_prose_project` package exposes prose checks, report writers, figure generators, and manuscript variables. The project scripts load and analyze source files through the Template SDK, then pass the resulting report into project code. See the [architecture](../architecture.md) and [declared package exports](../../src/template_prose_project/__init__.py).

## Python API

Import these names from `template_prose_project`.

| Interface | Inputs and result |
| --- | --- |
| `load_project_config(path)` | Read YAML into a `ProjectConfig`. Set `manuscript_dir`, `bibliography.references_path` and `report.output_path` relative to the project directory. `LLMReviewConfig` holds the optional transcript review settings. [Configuration implementation](../../src/template_prose_project/pipeline/config.py) |
| `run_prose_pipeline(config, *, project_root, manuscript_report, write_outputs=True)` | Apply the configured checks to an already analyzed manuscript. Return `ProseRunArtifacts` with the report, ordered checks and aggregate status. With `write_outputs=False` report paths are unset and no output files are written. A bibliography check can still read its configured input. [Pipeline implementation](../../src/template_prose_project/pipeline/__init__.py) |
| `generate_all_figures(report, output_dir)` | Write the word-count, readability, and citation-density PNGs and return their paths. `plot_section_word_counts`, `plot_readability_metrics`, and `plot_citation_density` each return the path to one PNG. [Figure implementation](../../src/template_prose_project/figures/figures.py) |
| `compute_variables(*, config_title, manuscript_report)`, `write_variables(variables, output_path)`, `substitute_in_text(text, variables)` | Compute `ManuscriptVariables` from a report mapping, write variable JSON, or substitute known tokens in a text string. [Variable implementation](../../src/template_prose_project/manuscript/manuscript_variables.py) |
| `write_review_report(output_path, *, title, manuscript_report, checks, …)` | Write the Markdown report. Keyword options control inclusion of the file metrics table, outline, and quality flags. [Report implementation](../../src/template_prose_project/manuscript/report.py) |
| `build_llm_review_receipt(config, *, project_root)`, `validate_transcript(payload)` | Return a skipped receipt when disabled. When enabled, require a project-relative transcript with the configured provider and model, and verify the prompt and reviewed source digests against current files. The standalone validator checks the transcript payload contract and raises `ValueError` on invalid data. These functions operate offline. [Transcript validation implementation](../../src/template_prose_project/pipeline/llm_review.py) |

The internal [report protocols](../../src/template_prose_project/pipeline/prose_facade.py) define the structural input accepted by project code. The [check registry](../../src/template_prose_project/pipeline/checks.py) selects enabled checks and produces their results. The [evidence summary schema](../../src/template_prose_project/pipeline/report_schema.py) validates the report-derived diagnostic record.

## Project scripts and Template stages

Use the project directory as the base for these script paths. The canonical checkout uses `manuscript/config.yaml`. The standalone export can place authored files under `docs/manuscript/`. For commands accepting `--config`, select the configuration file explicitly when the default path does not apply. Configuration values that name the manuscript or bibliography must match the active layout.

| Entry point | Inputs and outputs |
| --- | --- |
| [`scripts/00_preflight.py`](../../scripts/00_preflight.py) | Check rendering prerequisites for the canonical `manuscript/` directory. This wrapper uses that directory directly. |
| [`scripts/run_prose_pipeline.py`](../../scripts/run_prose_pipeline.py) | Analyze the configured Markdown and write `output/manuscript_report.json`, `checks.json`, `evidence_summary.json`, `llm_review_receipt.json`, `run_summary.json`, and the configured Markdown report. Accepts `--config` and `--project-root`. Use `--strict` to make failed configured checks return exit 1. |
| [`scripts/y_generate_prose_figures.py`](../../scripts/y_generate_prose_figures.py) | Accepts `--project-root`, reads `output/manuscript_report.json` and writes PNGs to `output/figures/`. Returns exit 2 if the report is absent. |
| [`scripts/z_generate_manuscript_variables.py`](../../scripts/z_generate_manuscript_variables.py) | Accepts `--project-root` and `--config`, reads the same report, and writes `output/data/manuscript_variables.json` plus hydrated Markdown under `output/manuscript/`. Returns exit 2 if the report is absent. |

From the Template monorepo root, select this project using `--project templates/template_prose_project`. [Stage 02](https://github.com/docxology/template/blob/1c1a16dc9b5c995f3cafb1d5ea0d0a9d80bb5f0e/scripts/pipeline/stage_02_analysis.py) runs the analysis stage, [Stage 03](https://github.com/docxology/template/blob/1c1a16dc9b5c995f3cafb1d5ea0d0a9d80bb5f0e/scripts/pipeline/stage_03_render.py) renders the configured formats, and [Stage 04](https://github.com/docxology/template/blob/1c1a16dc9b5c995f3cafb1d5ea0d0a9d80bb5f0e/scripts/pipeline/stage_04_validate.py) validates the output and seals rendered provenance on success. Only use Stage 03's `--skip-manuscript-hydration` when the resolved inputs already match the current authored manuscript. See [rendering details](../rendering_pipeline.md) and [artifact ownership](../output_conventions.md).

## Optional local review interface

[`scripts/_run_local_review.py`](../../scripts/_run_local_review.py) is an explicit supervised Ollama operation outside routine analysis. It requires `--mode live`, an installed local model selected with `--model`, and a running Ollama service. The `--endpoint` option accepts a literal loopback HTTP address with a port. It reads numbered Markdown from the project's canonical `manuscript/` directory. The canonical configuration disables transcript review by default. Enabling offline verification requires an existing matching transcript. See the [local endpoint contract](https://github.com/docxology/template/blob/1c1a16dc9b5c995f3cafb1d5ea0d0a9d80bb5f0e/infrastructure/llm/core/local_ollama.py#L28).
