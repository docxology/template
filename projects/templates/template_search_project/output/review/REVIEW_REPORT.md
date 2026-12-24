# TEMPLATE SEARCH PROJECT — DEEP REVIEW REPORT
**Generated:** 2026-12-24T13:37:31+00:00
**Project root:** `projects/templates/template_search_project`
**Repository root:** `.` (portable report label)
**Review orchestrator:** `scripts/review`
**Purpose:** informational current-source findings; this report is not run or release acceptance.
**Operational completion:** run `scripts/review`; local receipts are separate from this report.
**Configured local summary:** `output/.pipeline/review/summary.json` (not public acceptance)
**Consumed own-source and presence snapshot SHA-256:** `a94d1ba81309cccb5a3f0ed41d894bd6521003dd3f86bc017bd97bdc603810cf`
---------------------------------------------------------------------------
## 1.  PROJECT INVENTORY
  ▸ AGENTS.md  (12795 bytes)
  ▸ CITATION.cff  (638 bytes)
  ▸ LICENSE  (1076 bytes)
  ▸ README.md  (23122 bytes)
  ▸ STANDALONE.md  (4813 bytes)
  ▸ TODO.md  (11783 bytes)
  ▸ codemeta.json  (854 bytes)
  ▸ data/  (4 entries)
  ▸ docs/  (15 entries)
  ▸ domain_profile.yaml  (1659 bytes)
  ▸ experiment_plan.yaml  (1514 bytes)
  ▸ export.toml  (63 bytes)
  ▸ manuscript/  (19 entries)
  ▸ pyproject.toml  (5022 bytes)
  ▸ review_config.yaml  (2366 bytes)
  ▸ scripts/  (12 entries)
  ▸ src/  (5 entries)
  ▸ tests/  (7 entries)
  ▸ uv.lock  (225664 bytes)

**src/ modules**  (5):  AGENTS.md, README.md, __init__.py, template_search_project, template_search_project.egg-info
**tests/ modules** (7):  AGENTS.md, README.md, analysis, conftest.py, pipeline, publish, search
**manuscript/ files** (19):  00_abstract.md, 01_introduction.md, 02_methodology.md, 03_results.md, 04_conclusion.md, 05_pipeline_internals.md, 06_reproducibility.md, 07_deep_search.md, 99_references.md, AGENTS.md, README.md, S01_literature_review.md, SYNTAX.md, config.yaml, config.yaml.example, layer_contract.yaml, preamble.md, references.bib, references_deep.bib
**scripts/ executables** (12):  AGENTS.md, README.md, _run_unpaid_acceptance.py, _search_sdk_bootstrap.py, review, run_deep_search.py, run_search_pipeline.py, s_compose_literature_review.py, y_generate_search_figures.py, z_generate_manuscript_variables.py, zz_generate_review_report.py, zzz_build_dashboard.py

## 2.  DOCUMENTATION COMPLETENESS
**AGENTS.md** sections:
  • Standard pipeline (`run_search_pipeline.py`)
  • Deep search (`run_deep_search.py`)
  • Available stages
  • Custom stages

**README.md** sections:
  • When to use this template
  • Publication and rendering
  • What it does
  • Quick start
  • Configuration
  • Architecture
  • Testing
  • Determinism
  • Review phase
  • Review configuration snapshot
  • Related Documentation
  • Optional hardening

**Internal-anchor validation**
  AGENTS.md anchors broken: 5  ['fff', '0f766e', '1e3a8a', '7c2d12', '0f172a']
  README.md  anchors broken: 7  ['fff', '0f766e', 'review-phase', '1e3a8a', '7c2d12', '0f172a', 'permanent-canonical-exemplars']

## 3.  BIBLIOGRAPHY AUDIT
**references.bib** entries: 6
**99_references.md** present (defers to .bib)
**Manuscript inline citations:** 16 unique keys
  [@anon2004convex]
  [@anon2004convexa]
  [@fig:papers_per_source]
  [@fig:score_distribution]
  [@fig:year_histogram]
  [@gwozdz2018stochastic]
  [@key]
  [@peng2011reproducible]
  [@sec:deep_search]
  [@sec:methodology]
  [@sec:pipeline_internals]
  [@sec:reproducibility]
  [@sec:results]
  [@sec:supplemental_s1]
  [@tbl:determinism]
  [@wang2018stochastic]

## 4.  INFRASTRUCTURE UTILISATION AUDIT
**Infrastructure modules imported (by importer count):**
  infrastructure.core.files.secure_write         ← bibliography.py, composition.py, deep_custody.py, deep_search.py, deep_search_cli.py, manuscript_variables.py, pipeline.py, report.py, report_inputs.py, review_execution.py, review_report.py, search_pipeline_cli.py
  infrastructure.search.literature               ← deep_search.py, figures.py, pipeline.py, report.py, synthesis.py
  infrastructure.core.logging.utils              ← composition.py, deep_search_cli.py, llm_runtime.py, search_pipeline_cli.py
  infrastructure.reference.citation              ← bibliography.py, composition.py, deep_search.py, pipeline.py
  infrastructure                                 ← analysis.py, deep_custody.py, provider_paths.py
  infrastructure.core.pipeline.fingerprint_files  ← report_inputs.py
  infrastructure.core.subprocess_policy          ← review_execution.py
  infrastructure.search.literature.live_artifacts  ← live_acceptance.py
  infrastructure.search.literature.live_contract  ← live_acceptance.py
  infrastructure.search.literature.live_providers  ← live_acceptance.py
  infrastructure.search.literature.live_transport  ← live_acceptance.py
  infrastructure.llm                             ← llm_runtime.py
  infrastructure.search.literature.configuration_sources  ← config.py
  infrastructure.reporting.interactive_dashboard  ← dashboard.py
  infrastructure.core.implementation_custody     ← deep_custody.py
  infrastructure.documentation.generated_figure_registry  ← figures.py

## 5.  REVIEW ORCHESTRATION SYSTEM (INSTALLED)

This project has a configurable, multi-stage review system for pre-flight
and post-run quality gates.  It leverages existing infrastructure.cli tools plus
bespoke checks implemented in template_search_project.analysis.

**Artifacts:**
  • review_config.yaml        stage enable/disable configuration
  • scripts/review            unified single-entrypoint orchestrator
  • scripts/zz_generate_review_report.py  informational source/domain reporter
  • src/template_search_project/analysis/           custom-stage functions

**Default enabled stages (when run via scripts/review):**
  1. bibtex_validation         infrastructure.reference.citation.cli validate
  2. bibliography_completeness custom — all [@key]s exist in references.bib
  3. infrastructure_usage      custom — audit src/ import paths
  4. determinism_check          custom — cache/seed + temperature=0

**Disabled by default** (require pipeline completion / dev deps):
  prerender_validation, markdown_links, variables_resolved,
  output_integrity, test_suite_health

**Run:**  uv run python scripts/review   (or add --list, --stage …)
**Operational outputs:** configured output/.pipeline/review/stage_*.json + summary.json (local only)
**Public report:** output/review/REVIEW_REPORT.md (recomputed source/domain findings)


## 6.  CURRENT SOURCE AND DOMAIN FINDINGS
**Bibliography completeness:** passed
**Missing bibliography keys:** 0
**Infrastructure import validity:** passed
**Infrastructure import issues:** 0
**Configured stages (execution results remain local):**
  DISABLED  prerender_validation
  DISABLED  markdown_links
  ENABLED  bibtex_validation
  ENABLED  bibliography_completeness
  DISABLED  variables_resolved
  DISABLED  output_integrity
  DISABLED  test_suite_health
  ENABLED  infrastructure_usage
  ENABLED  determinism_check

## 7.  GAPS & IMMEDIATE RECOMMENDATIONS

| # | Category   | Gap                                          | Recommended Action                    |
|---|------------|----------------------------------------------|---------------------------------------|
| 1 | Bibliography | 99_references.md defers to .bib; 16 inline citation(s) present in manuscript. | Citations present — confirm every key resolves in references.bib (see section 3). |
| 2 | Output artifacts | output/reading_report.md present; final PDF present. | Re-run the top-level PDF-rendering pipeline stage periodically to keep the PDF fresh. |
| 3 | Markdown links | `markdown_links` stage is disabled by default (avoids false positives on infra/external docs). | Enable `markdown_links` once an allowlist covers infra dirs + external docs. |
| 4 | Prerender  | `prerender_validation` stage is disabled by default. | Enable `prerender_validation` once pandoc-crossref labels are allowlisted. |
| 5 | Test suite | `test_suite_health` stage is disabled by default; pytest is available in this environment. | Enable `test_suite_health` to enforce the coverage gate as part of the review run. |


## 8.  NEXT STEPS — ANALYSIS / CODE / MANUSCRIPT
**A.  Bibliography Committee**
  1.  Populate `manuscript/99_references.md` with actual citations or rely on
      `references.bib` exclusively (remove deflective note if not needed).
  2.  Add inline `[@key]` citations in 01-05 sections where prior art is discussed.

**B.  Manuscript Sweep**
  3.  Run:  uv run python scripts/z_generate_manuscript_variables.py
      Substitutes all `{{...}}` placeholders (query, date, tokens, etc.).
  4.  Rerun review with `variables_resolved` enabled to confirm full pass.

**C.  Output Validation**
  5.  Re-enable `output_integrity` once final PDF artefacts exist.
  6.  Run pre-render; check LaTeX warnings / missing refs.

**D.  Analysis + Code Publication**
  7.  `output/reading_report.md` summarises search strategy, backend results, token counts.
  8.  Consider adding `docs/analysis/` linking findings to infrastructure methods.
  9.  Keep thin orchestration — src modules call infra methods; document in AGENTS.md.

**E.  Configuration Hygiene**
 10.  Exclude `.venv/` from link-validation in CI via allowlist, or keep `markdown_links` disabled.

## 9.  INTELLIGENCE AUGMENTATION — FACTS MEMORISED

  • Template_search_project: literature-search exemplar using infrastructure.search
    + infrastructure.reference, orchestrated by thin scripts pipeline.
  • Review system: scripts/review + review_config.yaml + src/template_search_project/analysis.
  • Infra usage (16 module(s)): infrastructure, infrastructure.core.files.secure_write, infrastructure.core.implementation_custody, infrastructure.core.logging.utils, infrastructure.core.pipeline.fingerprint_files, infrastructure.core.subprocess_policy, infrastructure.documentation.generated_figure_registry, infrastructure.llm, infrastructure.reference.citation, infrastructure.reporting.interactive_dashboard, infrastructure.search.literature, infrastructure.search.literature.configuration_sources, infrastructure.search.literature.live_artifacts, infrastructure.search.literature.live_contract, infrastructure.search.literature.live_providers, infrastructure.search.literature.live_transport.
  • Bibliography: 16 inline citation key(s) detected in manuscript (see section 3).
  • Next: run the top-level pipeline's PDF-rendering stage to refresh the combined PDF.
