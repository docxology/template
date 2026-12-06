# Project Development Workflow

The template connects tested source, analysis artifacts, manuscript source, and
rendered outputs through a declared pipeline. Use the [architecture overview](architecture.md)
to locate code and the [run guide](../RUN_GUIDE.md) to choose targets and stages.

## Workflow diagram

```mermaid
flowchart LR
    SOURCE["Project src/"] --> TESTS["Project tests"]
    SOURCE --> ANALYSIS["Analysis scripts"]
    TESTS --> ANALYSIS
    ANALYSIS --> ARTIFACTS["Figures, data, and manuscript variables"]
    ARTIFACTS --> HYDRATE["Hydrated render tree"]
    MANUSCRIPT["Authored manuscript"] --> HYDRATE
    HYDRATE --> RENDER["Enabled formats"]
    RENDER --> VALIDATE["Artifact and output validation"]
    VALIDATE --> COPY["Copied deliverables"]
```

## Step-by-step workflow

1. Write tests for the behavior you intend to change. Implement project logic
   in `projects/<qualified-name>/src/` and reusable infrastructure in
   `infrastructure/`. Keep scripts focused on coordinating calls and I/O. See
   the [thin orchestrator guide](../architecture/thin-orchestrator-summary.md).
2. Use the selected project's declared environment and run its tests in one
   pytest process. Run separate processes for separate projects because they
   can share the same `tests.conftest` import name. Stage 01 checks the exact
   runner stack of the selected interpreter. The [test runner contract](../../infrastructure/core/testing/README.md)
   describes the project-lock and workspace requirements.
3. Regenerate affected analysis outputs with their producer. Confirm that figures
   and manuscript variables reflect the updated code and inputs. Use the
   [manuscript semantics guide](../guides/manuscript-semantics.md) to write and
   cross-reference the manuscript.
4. Run and inspect the selected pipeline after [preparing the environment](../guides/startup-and-setup.md).
   For the public Code exemplar:

   ```bash
   ./run.sh pipeline --project templates/template_code_project --mode core
   ```

From the prepared repository root, use focused commands when you need to
diagnose a specific stage:

```bash
uv run --no-sync --offline python scripts/pipeline/stage_01_test.py \
  --project templates/template_code_project --project-only
uv run --no-sync --offline python scripts/pipeline/stage_02_analysis.py \
  --project templates/template_code_project
uv run --no-sync --offline python -m infrastructure.validation.cli markdown \
  projects/templates/template_code_project/manuscript
```

Use `--infra-only --infra-scope full` on Stage 01 for the full Root
infrastructure coverage gate. Core's infrastructure stage uses `pipeline-smoke`.
The [current measurements](../_generated/COUNTS.md) record the tested scopes.

## Pipeline behavior

The selected DAG stages run in dependency order. Analysis produces the
configured outputs, and rendering uses the hydrated manuscript tree when the
project supplies generated manuscript variables. Projects can declare extra
analysis producers, including glossary or API documentation.

Enabled-format, enabled-PDF bookend, and artifact or provenance failures
block successful output validation. Markdown, general output structure, and
prose-quality diagnostics remain advisory in the pipeline's output validation.
Review the diagnostics and follow the [publication runbook](../guides/publication-runbook.md)
when you need publication checks.

### Canonical stage table (generated)

<!-- BEGIN:STAGE_SUMMARY -->
The default [`pipeline.yaml`](../../infrastructure/core/pipeline/pipeline.yaml) declares **17 named stages** (indices 0–16). Default `--mode core` runs execute **8** stages; explicit `--mode live` executes **10** selected core and live stages. Opt-in tags (`archival`, `bundle`, `docxplus`, `ebook`, `metadata`, `provenance`, `science`) stay out of these selections unless a stage is invoked directly. YAML stage indices do not match `stage_NN_*.py` prefixes.
<!-- END:STAGE_SUMMARY -->

<!-- BEGIN:STAGE_TABLE -->
<!-- This block is generated from [`infrastructure/core/pipeline/pipeline.yaml`](../../infrastructure/core/pipeline/pipeline.yaml) by `scripts/docgen/stage_table.py`. Do not hand-edit. Stage indices are **0-based positions in the YAML** and intentionally do **not** match the `scripts/pipeline/stage_NN_*.py` numeric prefixes (for example, stage 11, "Copy Outputs", runs `scripts/pipeline/stage_05_copy.py`). -->

| Stage | Script | Tags | Failure mode |
| ----- | ------ | ---- | ------------ |
| **0** Clean Output Directories | built-in `_run_clean_outputs` | `core`, `clean` | failure prevents completion |
| **1** Environment Setup | `scripts/pipeline/stage_00_setup.py` | `core` | hard fail |
| **2** Infrastructure Tests | `scripts/pipeline/stage_01_test.py --infra-only --verbose --infra-scope pipeline-smoke` | `core`, `tests` | required tests and coverage must pass |
| **3** Project Tests | `scripts/pipeline/stage_01_test.py --project-only --verbose` | `core`, `tests` | required nonempty tests, project-local coverage, verifier evidence, and runner success must pass |
| **4** Project Analysis | `scripts/pipeline/stage_02_analysis.py` | `core` | hard fail |
| **5** Connector Search | `scripts/pipeline/stage_08_connector_search.py` | `science`, `live` | absent configuration requires a fresh policy-bound skip receipt |
| **6** Provenance Record | `scripts/pipeline/stage_09_provenance_record.py --stage Connector Search` | `provenance` | absent configuration requires a fresh policy-bound skip receipt |
| **7** PDF Rendering | `scripts/pipeline/stage_03_render.py` | `core` | hard fail |
| **8** Output Validation | `scripts/pipeline/stage_04_validate.py` | `core` | enabled-format, enabled-PDF bookend, and artifact/provenance failures block; markdown, general output structure, and prose-quality checks remain advisory |
| **9** LLM Manuscript Review | `scripts/pipeline/stage_06_llm_review.py --reviews-only` | `llm`, `live` | fresh policy-bound skip; unavailable required live acceptance is blocked |
| **10** LLM Translations | `scripts/pipeline/stage_06_llm_review.py --translations-only` | `llm`, `live` | fresh policy-bound skip; unavailable required live acceptance is blocked |
| **11** Copy Outputs | `scripts/pipeline/stage_05_copy.py` | `core` | failure prevents completion |
| **12** Ebook Generation | `scripts/pipeline/stage_11_ebook.py` | `core`, `ebook` | failure prevents completion |
| **13** docxplus Export | `scripts/pipeline/stage_13_docxplus.py` | `core`, `docxplus` | failure prevents completion |
| **14** Metadata Package | `scripts/pipeline/stage_12_metadata.py` | `core`, `metadata` | failure prevents completion |
| **15** Executable Bundle | `scripts/runner/bundle_executable.py` | `bundle` | failure prevents completion |
| **16** Archival Publication | `scripts/runner/archive_publication.py` | `archival`, `live` | failure prevents completion |
<!-- END:STAGE_TABLE -->

<a id="project-working-output"></a>

## Project working output

Project analysis and rendering write under `projects/<qualified-name>/output/`.
Common working directories include `figures/`, `data/`, `manuscript/`,
`pdf/`, `web/`, and `logs/`. The exact layout depends on the project and
its enabled [output formats](../usage/output-formats.md).

The copy stage mirrors deliverables to `output/<qualified-name>/`. For example,
the public Code exemplar copies to `output/templates/template_code_project/`.
Read project working logs and reports to diagnose a stage.

Cleaning follows each stage and project's output policy. Check tracked files,
checkpoint policy, and provenance before deleting a working output. Canonical
exemplars can track deterministic publication evidence, while runtime
checkpoints and logs remain local.

## Troubleshooting

| Problem | Where to start |
| --- | --- |
| Project test runtime unavailable | Check the declared project environment and the [exact runner contract](../../infrastructure/core/testing/README.md). |
| Analysis artifacts are stale or missing | Read the analysis log and re-run the producing script or the selected analysis stage. Compare the expected inputs and outputs. |
| An equation, figure, or citation fails validation | Check [manuscript semantics](../guides/manuscript-semantics.md) and the manuscript validator's diagnostic. |
| PDF or other enabled render fails | Check the [tool prerequisites](../guides/startup-and-setup.md#phase-0-prerequisites), format configuration, and render log. |

See [common workflows](../reference/common-workflows.md) and the
[troubleshooting index](../operational/troubleshooting/README.md) for detailed
repairs.
