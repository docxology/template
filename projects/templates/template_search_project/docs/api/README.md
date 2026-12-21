# Search Project interfaces

The `template_search_project` package exposes the literature pipeline,
synthesis through a supplied callable, and manuscript artifact producers. Its
configured core uses the bundled local corpus. Live retrieval, model use, and
deep composition have separate entry points and evidence requirements. See
the [architecture](../architecture.md) and [render sequence](../rendering_pipeline.md).

## Python entry points

| Interface | Inputs and results |
| --- | --- |
| `load_project_config(path, *, source_bytes=None)` | Return a `ProjectConfig` from a YAML path or supplied YAML bytes. Search, enrichment and deep-search settings live under `project_config`, with model and report settings in their shared configuration sections. [Configuration](../../src/template_search_project/publish/config.py) |
| `run_literature_pipeline(config, *, project_root, corpus_path=None, extra_backends=(), use_cache=True, write_outputs=True)` | Search and optionally enrich through the configured backends. Return `LiteratureRunArtifacts` with the result, paper-to-citation-key map, enrichment diagnostics, and generated corpus and BibTeX paths when written. `write_outputs=False` skips the corpus and BibTeX files. Cache behavior is separate and `use_cache=False` bypasses reads while configured caches may still receive writes. [Pipeline](../../src/template_search_project/pipeline/pipeline.py) |
| `build_paper_block`, `build_corpus_block`, `synthesise_per_paper`, `synthesise_corpus` | Prepare citation-keyed Markdown for a prompt or produce a `SynthesisResult` using the caller's `llm` callable. `build_llm_callable` constructs the optional Ollama adapter and returns `None` if setup fails. Actual model acceptance uses the [separate acceptance workflow](../unpaid-acceptance.md). [Synthesis](../../src/template_search_project/pipeline/synthesis.py) · [Adapter](../../src/template_search_project/pipeline/llm_runtime.py) |
| `run_deep_search(config, *, project_root, llm=None, corpus_path=None, extra_backends=(), use_cache=True, write_outputs=True)` | Require an enabled deep configuration with keywords. Return a `DeepSearchArtifacts` aggregate with a `KeywordResult` for each keyword. The output-enabled path produces notes, reports and an admission receipt. Search and enrichment cache I/O follows its own settings. [Deep search](../../src/template_search_project/search/deep_search.py) |
| `load_search_result(path)`, `generate_all_figures(result, output_dir)`, `write_reading_report(output_path, ...)` | Load the diagnostic result, write its registered figures, or assemble a Markdown report from the result, citation keys and optional synthesis. [Figures](../../src/template_search_project/publish/figures.py) · [Report](../../src/template_search_project/analysis/report.py) |
| `compute_variables`, `write_variables`, `substitute_in_text` | Compute `ManuscriptVariables` from configuration and result mappings, persist the variables as JSON, or replace markers in one text value. The internal `write_resolved_manuscript_tree` stages the hydrated manuscript and projects additional BibTeX entries for rendering. [Variables and hydration](../../src/template_search_project/publish/manuscript_variables.py) |
| `validate_bibliography_completeness`, `validate_variables_resolved`, `audit_infrastructure_imports`, `check_determinism_artifacts`, `run_project_tests` | Return a `StageResult` for the selected check. `run_project_tests` starts a test process with the configured coverage threshold and timeout. [Review stages](../../src/template_search_project/analysis/analysis.py) |

## Package export index

| Owning module | Names importable from `template_search_project` |
| --- | --- |
| [`analysis.analysis`](../../src/template_search_project/analysis/analysis.py) | `StageResult`, `audit_infrastructure_imports`, `check_determinism_artifacts`, `run_project_tests`, `validate_bibliography_completeness`, `validate_variables_resolved` |
| [`analysis.report`](../../src/template_search_project/analysis/report.py) | `write_reading_report` |
| [`pipeline.llm_runtime`](../../src/template_search_project/pipeline/llm_runtime.py) | `build_llm_callable` |
| [`pipeline.pipeline`](../../src/template_search_project/pipeline/pipeline.py) | `LiteratureRunArtifacts`, `run_literature_pipeline` |
| [`pipeline.synthesis`](../../src/template_search_project/pipeline/synthesis.py) | `SynthesisResult`, `build_corpus_block`, `build_paper_block`, `synthesise_corpus`, `synthesise_per_paper` |
| [`publish.config`](../../src/template_search_project/publish/config.py) | `ProjectConfig`, `load_project_config` |
| [`publish.figures`](../../src/template_search_project/publish/figures.py) | `generate_all_figures`, `load_search_result`, `plot_papers_per_source`, `plot_score_distribution`, `plot_year_histogram` |
| [`publish.manuscript_variables`](../../src/template_search_project/publish/manuscript_variables.py) | `ManuscriptVariables`, `compute_variables`, `substitute_in_text`, `write_variables` |
| [`search.deep_search`](../../src/template_search_project/search/deep_search.py) | `DeepSearchArtifacts`, `KeywordResult`, `build_rich_paper_block`, `deep_safe_id`, `deep_slugify`, `run_deep_search`, `write_aggregate_report`, `write_keyword_report`, `write_per_paper_note` |

## Command entry points and artifact contracts

Paths in this table are relative to the project root. The canonical default
configuration is `manuscript/config.yaml`. The standalone export can place
the authored inputs under `docs/manuscript/`. For commands accepting
`--config`, select the applicable file for configuration loading. The
hydrator separately reads Markdown and curated bibliography from
`<project-root>/manuscript/`, even with a configuration override. Use the
canonical source checkout for the hydration and render sequence below.

| Entry point | Inputs and results |
| --- | --- |
| [`scripts/run_search_pipeline.py`](../../scripts/run_search_pipeline.py) | Accepts `--config`, `--project-root`, and an optional `--corpus` override. `--no-llm` suppresses synthesis and `--no-cache` bypasses search-cache reads. Writes the search diagnostics, generated corpus and bibliography, reading report, and run summary. |
| [`scripts/run_deep_search.py`](../../scripts/run_deep_search.py) | Optional multi-keyword producer. Accepts explicit `--enable`, `--keyword`, `--corpus`, `--no-llm`, and `--no-cache` settings. The default configuration leaves deep search disabled. |
| [`scripts/s_compose_literature_review.py`](../../scripts/s_compose_literature_review.py) | Consume a current deep-search producer receipt and its bound artifacts. Use the same `--config` and match the producer's `--enable`, repeatable `--keyword`, and `--no-llm` overrides when used. The default writes the reserved generated S02 and a composition summary. Direct `--output` chooses an authoring destination. Exit 2 records absent deep output and exit 1 records an invalid available input. |
| [`scripts/y_generate_search_figures.py`](../../scripts/y_generate_search_figures.py) | Read `--results` (default `output/search/results.json`) and write the registered figures to `--figures-dir` or the default figure directory. |
| [`scripts/z_generate_manuscript_variables.py`](../../scripts/z_generate_manuscript_variables.py) | Read configuration and search diagnostics. Write `output/data/manuscript_variables.json` by default or use `--variables-output` to choose its path. Write hydrated inputs and the projected generated bibliography under `output/manuscript/`. |
| [`scripts/zz_generate_review_report.py`](../../scripts/zz_generate_review_report.py) and [`scripts/zzz_build_dashboard.py`](../../scripts/zzz_build_dashboard.py) | Aggregate local review diagnostics and build a coverage dashboard from the generated corpus. The dashboard accepts `--aggregate` for explicit deep results. See the [artifact conventions](../output_conventions.md). |

Run [manuscript rendering](https://github.com/docxology/template/blob/03f496acac8e12855fb5c5cc675428ff66f8f51a/scripts/pipeline/stage_03_render.py)
and [output validation](https://github.com/docxology/template/blob/03f496acac8e12855fb5c5cc675428ff66f8f51a/scripts/pipeline/stage_04_validate.py)
from the Template root with `--project templates/template_search_project`.
Use the [render sequence](../rendering_pipeline.md) to prepare current resolved
inputs, verify the admitted bibliography union, and locate the output reports.
