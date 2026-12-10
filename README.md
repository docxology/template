# 🚀 Research Project Template

**Publication:** 🚀 Research Project Template — Daniel Ari Friedman. Archived on Zenodo: [10.5281/zenodo.19139090](https://doi.org/10.5281/zenodo.19139090) · [Cite this work](CITATION.cff)

**Release line: 5.3.0.** See the [release notes](docs/releases/v5.3.0.md)
and [acceptance/publication boundary](docs/maintenance/release-boundary.md).
This SDK update preserves each exemplar's version and all historical tags.
The `sdk-v1` profile requires final publication outputs, measured coverage and
authenticated package and runtime checks on the exact `main` commit. Full
scientific fidelity and Root stress qualification remain separate. Review the
[known limitations](docs/releases/v5.3.0.md#scope-and-known-limitations)
before relying on a rendered document.

The 5.3.0 SDK release was published on 2026-12-20 as the
[v5.3.0 GitHub release](https://github.com/docxology/template/releases/tag/v5.3.0)
and archived as [Zenodo version DOI 10.5281/zenodo.25434716](https://doi.org/10.5281/zenodo.25434716)
under the [software series DOI 10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351).
Full scientific and Root stress qualification remain open in issues
[#530](https://github.com/docxology/template/issues/530) and
[#531](https://github.com/docxology/template/issues/531).

<!-- Badges are qualitative; measured coverage and test counts drift — use `uv run pytest` and CI for ground truth. See docs/RUN_GUIDE.md. -->
[![Build](https://img.shields.io/badge/build-docs%20%26%20CI-blue)](docs/RUN_GUIDE.md)
[![Coverage](https://img.shields.io/badge/coverage-see%20RUN__GUIDE%20%26%20CI-blue)](docs/RUN_GUIDE.md)
[![Tests](https://img.shields.io/badge/tests-pytest%20%28infra%20%2B%20project%29-blue)](docs/RUN_GUIDE.md)
[![Documentation](https://img.shields.io/badge/docs-documentation--index-lightgrey)](docs/documentation-index.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.19139090.svg)](https://doi.org/10.5281/zenodo.19139090)

> **📄 Publication reference**: [*A template/ approach to Reproducible Generative Research: Architecture and Ergonomics from Configuration through Publication*](https://zenodo.org/records/19139090) — declared DOI: [10.5281/zenodo.19139090](https://doi.org/10.5281/zenodo.19139090). This paper DOI is distinct from the software release DOIs: v5.3.0 is archived as version DOI [10.5281/zenodo.25434716](https://doi.org/10.5281/zenodo.25434716) under the software series DOI [10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351).
>
> **Template Repository** - Click "Use this template" to create a research project with this structure

```mermaid
graph TB
    subgraph "Two-Layer Architecture (Infrastructure → Project)"
        INFRA["Infrastructure<br/>infrastructure/"] --> |"provides tools"| PROJECT["Project Code<br/>projects/&lt;qualified-name&gt;/src/"]
        PROJECT --> |"imported by"| SCRIPTS["Scripts<br/>projects/&lt;qualified-name&gt;/scripts/"]
        SCRIPTS --> |"generate"| WORKING["Working outputs<br/>projects/&lt;qualified-name&gt;/output/"]
        WORKING --> |"copy stage"| OUTPUTS["Final deliverables<br/>output/&lt;qualified-name&gt;/"]
        TESTS["Tests<br/>tests/ and per-project tests/"] --> |"validate"| PROJECT
        MANUSCRIPT["Manuscript<br/>projects/&lt;qualified-name&gt;/manuscript/"] --> |"references"| WORKING
    end

    subgraph "Core Pipeline (--mode core)"
        direction LR
        P_SETUP["Setup<br/>stage_00_setup.py"] --> P_TESTS["Tests<br/>stage_01_test.py"]
        P_TESTS --> P_ANALYSIS["Analysis<br/>stage_02_analysis.py"]
        P_ANALYSIS --> P_RENDER["Render<br/>stage_03_render.py"]
        P_RENDER --> P_VALIDATE["Validate<br/>stage_04_validate.py"]
        P_VALIDATE --> P_COPY["Copy<br/>stage_05_copy.py"]
    end

    SCRIPTS -.-> |"orchestrated by"| P_ANALYSIS
    P_COPY -.-> |"publishes"| OUTPUTS

    classDef core fill:#e1f5fe,stroke:#01579b,stroke-width:2px,color:#0f172a
    classDef pipeline fill:#e8f5e9,stroke:#1b5e20,stroke-width:2px,color:#0f172a
    classDef output fill:#fff3e0,stroke:#e65100,stroke-width:2px,color:#0f172a
    class INFRA,PROJECT,SCRIPTS,TESTS,MANUSCRIPT core
    class P_SETUP,P_TESTS,P_ANALYSIS,P_RENDER,P_VALIDATE,P_COPY pipeline
    class WORKING,OUTPUTS output
```

Every public exemplar ships a deterministic, config-declared cover; the contact
sheet below composes all 25 in roster order, one cell per exemplar, from the
covers committed with each template.

![Contact sheet of the 25 canonical exemplar covers arranged five by five in roster order, each cell labeled with its exemplar short name](docs/figures/hero_contact_sheet.png)

## Quickstart

Install Git and [uv](https://docs.astral.sh/uv/) before starting. The root lock uses Python 3.14 by default. For the PDF example, prepare Pandoc, pandoc-crossref and XeLaTeX using the [system prerequisites](docs/guides/startup-and-setup.md).

1. `git clone https://github.com/docxology/template && cd template`
2. `uv sync --locked` (installs the declared root environment; independent project runtimes retain their own locks)
3. `./run.sh` (interactive menu) **or** `./run.sh --pipeline --project templates/template_code_project --mode core` (non-interactive, no LLM)
4. PDFs land in `output/templates/<project>/pdf/`. Logs in `output/templates/<project>/logs/`.
5. Run `./run.sh --help` for all flags. The always-present roster is generated from `PUBLIC_PROJECT_NAMES` in [`infrastructure/project/public_scope.py`](infrastructure/project/public_scope.py) and published in [`docs/_generated/active_projects.md`](docs/_generated/active_projects.md).

Prepare the selected project's declared runtime and system rendering tools before
dispatch; use the [startup and setup guide](docs/guides/startup-and-setup.md)
and [prepared-dispatch guide](docs/RUN_GUIDE.md). Ordinary `run.sh` dispatch uses
an already prepared Root interpreter; it never installs uv or syncs dependencies
as a fallback.

**Repurposing for your research?** See [`docs/repurposing-architectures.md`](docs/repurposing-architectures.md) — maps every reusable architecture (DAG pipeline, two-layer separation, evidence registry, multi-format rendering, MCP server, publishing stack) to its module and adoption path.

For deeper guidance see [`docs/guides/getting-started.md`](docs/guides/getting-started.md) and [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md).

**Thin-orchestrator gates:** after locked preparation, use `.venv/bin/python scripts/audit/check_template_drift.py --strict`, `.venv/bin/python scripts/gates/module_line_count_check.py`, and `.venv/bin/python -m infrastructure.core.health` — details in [`docs/architecture/thin-orchestrator-summary.md`](docs/architecture/thin-orchestrator-summary.md).

**Fast local test loop:** after locked preparation, run the high-signal subset (`.venv/bin/python -m pytest tests/infra_tests/git_hook_smoke tests/infra_tests/core/test_pytest_orchestration.py tests/infra_tests/core/test_pipeline.py -q`) — see [`docs/operational/config/performance-optimization.md`](docs/operational/config/performance-optimization.md). The required `CI Gate` governs pull requests. SDK publication and full Root/native qualification each require separate hosted evidence.

**Assistants and editors** start with [`AGENTS.md`](AGENTS.md) for the repository contract and [`.agents/AGENTS.md`](.agents/AGENTS.md) for shared catalogs, workflows and local memory. The [workflow router](docs/prompts/SKILL.md) and [generated skill index](docs/_generated/skills_index.md) point to task-specific workflows.

**Contributors and CI:** GitHub Actions, Dependabot, and PR/issue templates live under [`.github/GITHUB.md`](.github/GITHUB.md) ([agent entry point](.github/GITHUB.md#agent--automation-entry-point), doc map, CI inventory) and [`.github/AGENTS.md`](.github/AGENTS.md) (job names, thresholds, troubleshooting).

For ordinary CI's shared exact-Source preparation DATA and independent project
feedback, see [Fast functional CI](.github/workflows/README.md#fast-functional-ci).
Preparation reuse does not supply hosted test results, complete Root/native
acceptance, or release authorization.

**Local hooks:** After `uv sync`, run `pre-commit install` and `pre-commit install --hook-type pre-push` to mirror Ruff, mypy, Bandit, and smoke tests locally (see [`.pre-commit-config.yaml`](.pre-commit-config.yaml)).

**Strict Mermaid/PDF checks:** Use Node 24 and the exact npm version declared by
`packageManager` in `package.json`, then run `npm ci` at the repository root. The Python
documentation and rendering gates automatically resolve the pinned
`node_modules/.bin/mmdc`; add that directory to `PATH` only when invoking
`mmdc` directly. The existing Chrome resolver supplies the browser executable.

A system for research and development projects. This template provides a test-driven structure with automated PDF generation, professional documentation, and validated build pipelines.

## 🧭 Positioning (honest framing)

> This is primarily **Daniel Ari Friedman's research operating system**, made public and Apache 2.0-licensed so other researchers can fork it if helpful. It is not a one-size-fits-all template — it is opinionated, Python+pytest+LaTeX-flavored, and tuned to the kind of work Daniel does (Active Inference, computational biology, cognitive security). Honest framing ages better than wishful adoption metrics.
>
> If your workflow looks similar (TDD-on-research-code, Markdown→PDF, multi-project monorepo, optional local-LLM draft assistance, deterministic + watermarked outputs, Zenodo DOI publishing), the template will probably save you time. If it doesn't look similar, a lighter alternative (Quarto, MyST, Cookiecutter-data-science) may serve you better. See [`MAINTAINERS.md`](MAINTAINERS.md) for ownership and [`STATUS.md`](STATUS.md) for per-subsystem freshness so you can judge what's actively maintained vs dormant.
>
> Long-horizon viability guides — toolchain migration, regression testing, archival redundancy, local CI, and the design for a future executable-bundle stage — live in [`docs/maintenance/`](docs/maintenance/).

## 🎯 What This Template Provides

This is a **GitHub Template Repository** that gives you:

- ✅ **Multi-project support** - Run multiple projects in one repository
- ✅ **Project structure** with clear separation of concerns
- ✅ **Test-driven development** setup with coverage requirements
- ✅ **Automated PDF generation** from markdown sources
- ✅ **Opt-in accessible presentation composition** with transactional
  Beamer/Reveal pairs, projection-scale typography, semantic splitting, and
  fail-closed density diagnostics
- ✅ **Thin orchestrator pattern** for maintainable code
- ✅ **Methods orchestration** linking pipeline contracts, methods prose, artifacts, and evidence
- ✅ **Executable methods contracts** with DAG, script, artifact, and verification validation
- ✅ **Bounded parallel quick testing** with isolated project processes and serial oracles
- ✅ **Public exemplar capability inventory** covering structure and declared skip reasons
- ✅ **Ready-to-use utilities** for any research project
- ✅ **Professional documentation** structure (full inventory: [`docs/documentation-index.md`](docs/documentation-index.md))
- ✅ **Advanced quality analysis** and document metrics
- ✅ **Reproducibility tools** for scientific workflows
- ✅ **Integrity verification** and validation
- ✅ **Publishing tools** for academic dissemination
- ✅ **Scientific development** best practices
- ✅ **Reporting** with error aggregation and performance metrics
- ✅ **Local Ollama workflow** documented in `infrastructure/llm/README.md` and `docs/operational/troubleshooting/llm-review.md`

## 🗺️ Choose Your Path

Pick the entry point that matches your goal:
- **Installed SDK users** (use the Python package or console entry point):
  [Installed SDK](#installed-sdk). The wheel is not an exemplar
  checkout; manuscript authoring follows the checkout path below.

- **Cold start, human or agent** (install prerequisites, run the canonical
  exemplar once): [`START_HERE.md`](START_HERE.md).
- **New users** (write docs, generate PDFs): start with [Quickstart](#quickstart),
  then [`docs/guides/getting-started.md`](docs/guides/getting-started.md) and
  [`docs/reference/quick-start-cheatsheet.md`](docs/reference/quick-start-cheatsheet.md).
- **Developers** (figures, data analysis, automation):
  [`docs/core/architecture.md`](docs/core/architecture.md),
  [`docs/architecture/thin-orchestrator-summary.md`](docs/architecture/thin-orchestrator-summary.md),
  [`docs/guides/methods-orchestration.md`](docs/guides/methods-orchestration.md),
  [`docs/core/workflow.md`](docs/core/workflow.md),
  [`docs/guides/figures-and-analysis.md`](docs/guides/figures-and-analysis.md).
- **Contributors** (improve the template):
  [`docs/development/contributing.md`](docs/development/contributing.md),
  [`docs/development/code-of-conduct.md`](docs/development/code-of-conduct.md),
  [`docs/development/roadmap.md`](docs/development/roadmap.md),
  [`docs/development/security.md`](docs/development/security.md).
- **Advanced** (system internals, modules, deep technical dive):
  [`AGENTS.md`](AGENTS.md), [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md),
  [`docs/modules/modules-guide.md`](docs/modules/modules-guide.md),
  [`docs/documentation-index.md`](docs/documentation-index.md).

## 🧭 Documentation Hub

**📚 [Documentation Index](docs/documentation-index.md)** | **📖 [Documentation Guide](docs/AGENTS.md)** | **🔍 [Quick Reference](docs/README.md)**

The [infrastructure manuscript](docs/manuscript/README.md) describes the root
repository’s architecture, render pipeline, and verification evidence. It
includes a local render walkthrough.

The template ships with a large documentation corpus under `docs/`. The
hierarchical map (with mermaid diagram) lives in [`docs/AGENTS.md`](docs/AGENTS.md);
the curated long-lived documentation map lives in
[`docs/documentation-index.md`](docs/documentation-index.md). Generated rosters
and measured facts remain authoritative for their own scopes; do not rely on a
hard-coded file count, which drifts. Top-level layout:

- `docs/core/` — essential reading: how-to-use, architecture, workflow
- `docs/guides/` — progressive walkthroughs by skill level (1–12)
- `docs/operational/` — build, configuration, troubleshooting, performance
- `docs/reference/` — FAQ, cheatsheet, common workflows, API reference
- `docs/architecture/` — two-layer architecture, thin orchestrator, decision tree
- `docs/usage/` — examples, showcase, markdown writing guide
- `docs/modules/` — module-by-module guides
- `docs/development/` — contributing, testing, roadmap

## 🤖 Agentic operation and SKILLS

Agents should load the smallest applicable workflow before editing. The routing
surface is first-class and available via two skill discovery channels:

### Hermes / agentskills.io project-local skills

Every canonical exemplar under `projects/templates/` now ships its own
`.agents/skills/<name>/SKILL.md` with YAML frontmatter discoverable by
Hermes and agentskills.io runtimes. Each skill captures **when to use**,
**quick reference** (pytest / analysis / render commands), **pitfalls**,
and **cross-refs** for that template. Load the skill by its name
(e.g. `template-code-project`, `template-active-inference`) when working
inside that exemplar.

<!-- BEGIN:PUBLIC_EXEMPLAR_SKILLS -->
| Skill | Template | When to load |
| --- | --- | --- |
| `template-active-inference` | `template_active_inference` | Use this template when **several independent research tracks must compose into one manuscript whose claims stay consistent where the tracks overlap** — here: a closed-form analytical oracle, a pymdp simulation harness, a Lean formalization boundary, and shared GNN/ontology notation. |
| `template-advanced-literature-review` | `template_advanced_literature_review` | Use this template when one review question needs distinct retrieval phases, phase-specific filters, and explicit cross-phase provenance. |
| `template-autoresearch-project` | `template_autoresearch_project` | Use this template when you need a **bounded, offline AutoResearch loop**: deterministic ML candidate evaluation over a fixed local dataset, with evidence-linked claims, machine-readable ledgers, artifact-integrity manifests, and deferred human-review gates. |
| `template-autopoiesis` | `template_autopoiesis` | Use this template when you need to **generate runnable project trees deterministically**: a child project with `analysis.py`, `primitives/`, `tests/`, and `manuscript/`, selected by a seed and explicit grammar filters. |
| `template-code-project` | `template_code_project` | Use this template for **code-driven computational research**: algorithms in `src/`, numerical experiments with deterministic seeds, automated publication-quality figures, and a manuscript that reports the computed results. |
| `template-data-descriptor` | `template_data_descriptor` | Use this template when the contribution is a **published dataset or data paper**: a schema contract, file inventory, data dictionary, provenance chain, license boundary, quality checks, and machine-readable descriptor must all stay consistent before publication. |
| `template-eda-notebook` | `template_eda_notebook` | Use this template for **exploratory data analysis on tabular data**: load a dataset, surface missingness, compute descriptive statistics and per-group means, rank features by correlation, and produce a few diagnostic figures. |
| `template-experiment-tree` | `template_experiment_tree` | Use `template_experiment_tree` when the deliverable is a research log that stays honest over months: you want planned, preregistered, and answered experiments in one durable tree, negative results registered (not buried), and a manuscript that regenerates from the tree instead of drifting from it. |
| `template-formal` | `template_formal` | Use this template when the research subject *is* the type architecture itself: illegal-state-unrepresentable design, session-typed protocols, affine/linear resource-handle discipline, or a decentralized (no-shared-global-state) multiagent simulation that needs its own local storage and local networking per agent. |
| `template-literature-meta-analysis` | `template_literature_meta_analysis` | Use it whenever the research object is *a body of literature about a topic* and you want every reported number to trace to committed, regenerable artifacts. |
| `template-madlib` | `template_madlib` | Use this template when you need **configuration-driven manuscript generation with auditable token provenance, conditional section structure, explicit/default field visibility, failure-boundary reporting, and a reviewer-visible authoring contract**: lexicon categories, section titles, narrative moves, method steps, design principles, pipeline phases, evaluation criteria, QA probes, failure modes, authoring obligations, visualization controls, audit rules, and slots are declared in YAML; `src/` deterministically expands those declarations; and the manuscript receives large-grain `{{TOKEN}}` bodies only after the source code has generated the supporting artifacts. |
| `template-newspaper` | `template_newspaper` | Use this template when you need **data-driven, large-format print layout**: multi-page broadsheets/tabloids with precise column geometry, typography-first constraints, and strict content/engine separation (YAML editions in `content/`, pure-Python ReportLab engine in `src/`). |
| `template-pools-rules-tools` | `template_pools_rules_tools` | Use this project when you need to: - **Demonstrate** how a research project integrates multiple resource directories (fonds, tools, rules) in a single pipeline - **Validate** that your fonds, tools, and rule infrastructure modules are correctly wired and discoverable - **Onboard** new teams to the three-resource architecture with a concrete, runnable example - **Test** cross-cutting concern integration where fonds supply data, rules govern validation, and tools execute transforms - **Extend** the architecture by adding new resource types; copy this project as a starting point for integration testing This template is ideal for platform teams, CI engineers, and infrastructure maintainers who need a self-validating meta-project that exercises all three resource layers without coupling to a specific domain science. |
| `template-prose-project` | `template_prose_project` | Use this template for **manuscript-focused editorial pipelines**: readability gates (Flesch-Kincaid bands), structural checking, citation/BibTeX validation, and prose-quality review workflows where the document itself is the artifact under test. |
| `template-autoscientists` | `template_autoscientists` | Use this template when you need to **isolate and measure agent-coordination mechanisms**: coordinated teams vs single-thread baselines under matched budgets, deterministic ablation studies, and honest per-mechanism effect reporting (including nulls). |
| `template-gold-refinement` | `template_gold_refinement` | Use this template for **analogical manuscript composition research**: projects that map a scientific domain onto a refinement pipeline and generate the manuscript through deterministic mega-madlib token injection. |
| `template-methods-paper` | `template_methods_paper` | Use this template when the paper you are writing **describes a methodology** rather than reports results: a procedure, protocol, or specification language, where the contribution is the controlled vocabulary and its guarantees (dimensional safety, staged validation, deterministic compilation) rather than a numeric outcome. |
| `template-redacted-report` | `template_redacted_report` | Use this template when a report needs **formal redaction before release**: classification ceilings, source-control markings, redaction decisions, authority review, reviewer approvals, source-safe hash ledgers, residual-risk checks, mosaic-risk checks, and a public audit packet must be validated before any sanitized narrative is published. |
| `template-registered-report` | `template_registered_report` | Use this template when the core method is a **registered report or preregistered replication**: hypotheses, outcomes, exclusion rules, analysis plan, power or sensitivity rationale, deviation ledger, and confirmatory-versus-exploratory claim boundaries must be locked before results are interpreted. |
| `template-search-project` | `template_search_project` | Use this template for **literature-review and evidence-synthesis pipelines**: multi-backend search (arXiv, Crossref, local corpora, optional Paperclip), deduplication, BibTeX generation, and LLM-assisted per-paper and corpus-level synthesis. |
| `template-sia` | `template_sia` | Use this template when you need a **self-improvement-agent evaluation harness**: Meta → Target → Feedback generation loops, public/private task splits to detect overfitting, deterministic fixture replay for testability, and fail-closed loop validation. |
| `template-storybook` | `template_storybook` | Use this template when you need **full-page illustrated PDF storytelling**: picture-book pages, symbolic scenes, character-generation methods, page-level orchestrators, and deterministic raster art assembled into a print-ready PDF. |
| `template-template` | `template_template` | Use this template when your research subject is **the repository itself** — programmatic introspection of architecture, pipeline DAGs, module inventories, and security layers, rendered as a manuscript whose every metric is computed live (autopoietic: the paper regenerates itself from the code it describes). |
| `template-textbook` | `template_textbook` | Use this template for **book-length manuscripts**: units → chapters → labs → question banks declared in a single `config.yaml`, with auto-numbering, deterministic figure/diagram generation, and structural-contract tests that keep hundreds of pages from drifting. |
| `template-pitch-deck` | `template_pitch_deck` | Use this template when you need a pitch, grant report, or recurring stakeholder update treated as a build artifact — bound to live repository facts, validated for unresolved tokens and pitch-deck cliché, and regenerable byte-for-byte from source rather than hand-maintained in a proprietary slide tool. |
<!-- END:PUBLIC_EXEMPLAR_SKILLS -->

### Generated infrastructure skills

In addition to the project-local skills, the repo generates infrastructure-level
SKILL.md files from live discovery:

- **Shared context-engineering skills:** [`.agents/skills/`](.agents/skills/)
  carries a pinned, provenance-checked Agent Skills collection discoverable by
  Codex/OpenAI and Hermes-compatible runtimes. Use
  `uv run python -m infrastructure.skills runtime-status` to audit Codex,
  Claude Code, and Hermes parity, or `... runtime-install` to create reversible
  user-level links from the pinned shared store.
- **Workflow router:** [`docs/prompts/SKILL.md`](docs/prompts/SKILL.md)
  (`template-workflows`) routes broad requests such as full audits, pipeline
  debugging, code changes, tests, validation, manuscript work, and release
  checks to exactly one child workflow.
- **Agentic-use hardening:**
  [`docs/prompts/agentic-use/SKILL.md`](docs/prompts/agentic-use/SKILL.md)
  covers skill inventory, routing checks, `.agents/skill_manifest.json`, and
  generated skill-index maintenance.
- **Infrastructure module skills:** [`infrastructure/SKILL.md`](infrastructure/SKILL.md)
  is the Layer-1 hub; pair the relevant `infrastructure/<module>/SKILL.md`
  with that module's `AGENTS.md` before editing code.
- **Script and resource-pool skills:** `scripts/*/SKILL.md` files and
  public `fonds/templates/`, `rules/templates/`, and `tools/templates/`
  skills are included when present, without scanning private lifecycle roots.
- **Human skill index:** [`docs/_generated/skills_index.md`](docs/_generated/skills_index.md)
  lists all discovered skills. Regenerate after skill changes with
  `uv run python -m infrastructure.skills write-index`; refresh the editor
  manifest with `uv run python -m infrastructure.skills write`; verify both
  with `uv run python -m infrastructure.skills check` and
  `uv run python -m infrastructure.skills check-contracts`. The same inventory
  is returned by the opt-in stdio MCP server's `list_skills` tool via
  `uv run python -m infrastructure.mcp_server`.

## 🔀 Multi-Project Support

The repo can host multiple research projects in parallel. Each project owns its
own `src/`, `tests/`, `manuscript/`, `scripts/`, and `output/` directory under
`projects/<name>/`. Layer-1 infrastructure is shared.

**Permanent canonical exemplars — always present and tracked in git:**

<!-- BEGIN:PUBLIC_EXEMPLAR_ROSTER -->
| Exemplar | When to use |
| --- | --- |
| [`template_active_inference`](projects/templates/template_active_inference/) | Use this template when **several independent research tracks must compose into one manuscript whose claims stay consistent where the tracks overlap** — here: a closed-form analytical oracle, a pymdp simulation harness, a Lean formalization boundary, and shared GNN/ontology notation. |
| [`template_advanced_literature_review`](projects/templates/template_advanced_literature_review/) | Use this template when one review question needs distinct retrieval phases, phase-specific filters, and explicit cross-phase provenance. |
| [`template_autoresearch_project`](projects/templates/template_autoresearch_project/) | Use this template when you need a **bounded, offline AutoResearch loop**: deterministic ML candidate evaluation over a fixed local dataset, with evidence-linked claims, machine-readable ledgers, artifact-integrity manifests, and deferred human-review gates. |
| [`template_autopoiesis`](projects/templates/template_autopoiesis/) | Use this template when you need to **generate runnable project trees deterministically**: a child project with `analysis.py`, `primitives/`, `tests/`, and `manuscript/`, selected by a seed and explicit grammar filters. |
| [`template_code_project`](projects/templates/template_code_project/) | Use this template for **code-driven computational research**: algorithms in `src/`, numerical experiments with deterministic seeds, automated publication-quality figures, and a manuscript that reports the computed results. |
| [`template_data_descriptor`](projects/templates/template_data_descriptor/) | Use this template when the contribution is a **published dataset or data paper**: a schema contract, file inventory, data dictionary, provenance chain, license boundary, quality checks, and machine-readable descriptor must all stay consistent before publication. |
| [`template_eda_notebook`](projects/templates/template_eda_notebook/) | Use this template for **exploratory data analysis on tabular data**: load a dataset, surface missingness, compute descriptive statistics and per-group means, rank features by correlation, and produce a few diagnostic figures. |
| [`template_experiment_tree`](projects/templates/template_experiment_tree/) | Use `template_experiment_tree` when the deliverable is a research log that stays honest over months: you want planned, preregistered, and answered experiments in one durable tree, negative results registered (not buried), and a manuscript that regenerates from the tree instead of drifting from it. |
| [`template_formal`](projects/templates/template_formal/) | Use this template when the research subject *is* the type architecture itself: illegal-state-unrepresentable design, session-typed protocols, affine/linear resource-handle discipline, or a decentralized (no-shared-global-state) multiagent simulation that needs its own local storage and local networking per agent. |
| [`template_literature_meta_analysis`](projects/templates/template_literature_meta_analysis/) | Use it whenever the research object is *a body of literature about a topic* and you want every reported number to trace to committed, regenerable artifacts. |
| [`template_madlib`](projects/templates/template_madlib/) | Use this template when you need **configuration-driven manuscript generation with auditable token provenance, conditional section structure, explicit/default field visibility, failure-boundary reporting, and a reviewer-visible authoring contract**: lexicon categories, section titles, narrative moves, method steps, design principles, pipeline phases, evaluation criteria, QA probes, failure modes, authoring obligations, visualization controls, audit rules, and slots are declared in YAML; `src/` deterministically expands those declarations; and the manuscript receives large-grain `{{TOKEN}}` bodies only after the source code has generated the supporting artifacts. |
| [`template_newspaper`](projects/templates/template_newspaper/) | Use this template when you need **data-driven, large-format print layout**: multi-page broadsheets/tabloids with precise column geometry, typography-first constraints, and strict content/engine separation (YAML editions in `content/`, pure-Python ReportLab engine in `src/`). |
| [`template_pools_rules_tools`](projects/templates/template_pools_rules_tools/) | Use this project when you need to: - **Demonstrate** how a research project integrates multiple resource directories (fonds, tools, rules) in a single pipeline - **Validate** that your fonds, tools, and rule infrastructure modules are correctly wired and discoverable - **Onboard** new teams to the three-resource architecture with a concrete, runnable example - **Test** cross-cutting concern integration where fonds supply data, rules govern validation, and tools execute transforms - **Extend** the architecture by adding new resource types; copy this project as a starting point for integration testing This template is ideal for platform teams, CI engineers, and infrastructure maintainers who need a self-validating meta-project that exercises all three resource layers without coupling to a specific domain science. |
| [`template_prose_project`](projects/templates/template_prose_project/) | Use this template for **manuscript-focused editorial pipelines**: readability gates (Flesch-Kincaid bands), structural checking, citation/BibTeX validation, and prose-quality review workflows where the document itself is the artifact under test. |
| [`template_autoscientists`](projects/templates/template_autoscientists/) | Use this template when you need to **isolate and measure agent-coordination mechanisms**: coordinated teams vs single-thread baselines under matched budgets, deterministic ablation studies, and honest per-mechanism effect reporting (including nulls). |
| [`template_gold_refinement`](projects/templates/template_gold_refinement/) | Use this template for **analogical manuscript composition research**: projects that map a scientific domain onto a refinement pipeline and generate the manuscript through deterministic mega-madlib token injection. |
| [`template_methods_paper`](projects/templates/template_methods_paper/) | Use this template when the paper you are writing **describes a methodology** rather than reports results: a procedure, protocol, or specification language, where the contribution is the controlled vocabulary and its guarantees (dimensional safety, staged validation, deterministic compilation) rather than a numeric outcome. |
| [`template_redacted_report`](projects/templates/template_redacted_report/) | Use this template when a report needs **formal redaction before release**: classification ceilings, source-control markings, redaction decisions, authority review, reviewer approvals, source-safe hash ledgers, residual-risk checks, mosaic-risk checks, and a public audit packet must be validated before any sanitized narrative is published. |
| [`template_registered_report`](projects/templates/template_registered_report/) | Use this template when the core method is a **registered report or preregistered replication**: hypotheses, outcomes, exclusion rules, analysis plan, power or sensitivity rationale, deviation ledger, and confirmatory-versus-exploratory claim boundaries must be locked before results are interpreted. |
| [`template_search_project`](projects/templates/template_search_project/) | Use this template for **literature-review and evidence-synthesis pipelines**: multi-backend search (arXiv, Crossref, local corpora, optional Paperclip), deduplication, BibTeX generation, and LLM-assisted per-paper and corpus-level synthesis. |
| [`template_sia`](projects/templates/template_sia/) | Use this template when you need a **self-improvement-agent evaluation harness**: Meta → Target → Feedback generation loops, public/private task splits to detect overfitting, deterministic fixture replay for testability, and fail-closed loop validation. |
| [`template_storybook`](projects/templates/template_storybook/) | Use this template when you need **full-page illustrated PDF storytelling**: picture-book pages, symbolic scenes, character-generation methods, page-level orchestrators, and deterministic raster art assembled into a print-ready PDF. |
| [`template_template`](projects/templates/template_template/) | Use this template when your research subject is **the repository itself** — programmatic introspection of architecture, pipeline DAGs, module inventories, and security layers, rendered as a manuscript whose every metric is computed live (autopoietic: the paper regenerates itself from the code it describes). |
| [`template_textbook`](projects/templates/template_textbook/) | Use this template for **book-length manuscripts**: units → chapters → labs → question banks declared in a single `config.yaml`, with auto-numbering, deterministic figure/diagram generation, and structural-contract tests that keep hundreds of pages from drifting. |
| [`template_pitch_deck`](projects/templates/template_pitch_deck/) | Use this template when you need a pitch, grant report, or recurring stakeholder update treated as a build artifact — bound to live repository facts, validated for unresolved tokens and pitch-deck cliché, and regenerable byte-for-byte from source rather than hand-maintained in a proprietary slide tool. |
<!-- END:PUBLIC_EXEMPLAR_ROSTER -->

*Test and coverage figures are representative; confirm against [`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md) after substantive changes.*

**Choosing an exemplar:** every exemplar README opens with a `## When to use this template` section, and the generated differentiation map in [`docs/_generated/exemplar_roster.md`](docs/_generated/exemplar_roster.md) collects them into one "copy THIS when…" table (regenerate with `uv run python scripts/docgen/exemplar_roster.py`; sync is test-enforced).

The permanent exemplars share the same core layout and verification checklist. The code/prose exemplars also carry the 12-file project `docs/` hub (`agent_instructions.md`, `style_guide.md`, `syntax_guide.md`, `testing_philosophy.md`, `rendering_pipeline.md`, `faq.md`, `quickstart.md`, `output_conventions.md`, `troubleshooting.md`, `architecture.md`, `AGENTS.md`, `README.md`). New projects copy whichever exemplar is closest in shape and adjust from there. See [`projects/AGENTS.md`](projects/AGENTS.md#permanent-canonical-exemplars) for the full comparison.

Publication metadata for every public exemplar is generated from project config and sidecars into [`docs/_generated/publication_records.md`](docs/_generated/publication_records.md), and the GitHub-facing table in [`.github/GITHUB.md`](.github/GITHUB.md#published-exemplars--pipeline-productivity-advanced-provenance-and-autopoiesis) is auto-injected from that same source. To publish a project modularly, start with the [Publication runbook](docs/guides/publication-runbook.md): it covers the standalone public GitHub mirror, first real Zenodo DOI, new-version releases, optional mirrors, status blocks, and archival handoff.

### Public Exemplar Outputs And Mirrors

Every canonical exemplar under `projects/templates/` is tracked in this
monorepo, including its project-local `output/` tree. The copied release
artifacts under `output/templates/<name>/` are tracked as well, so a clone of
[`docxology/template`](https://github.com/docxology/template) contains both the
source and the latest rendered public artifacts. Public output files above
50 MB remain excluded by the generated-artifact guard; private or rotating
project outputs remain blocked.

Where declared, an exemplar has a standalone `docxology/template_*` GitHub
repository and Zenodo concept/version records. The current declaration and
verification state is the generated matrix in
[`docs/_generated/publication_records.md`](docs/_generated/publication_records.md);
unverified or `n/a` fields are not publication evidence.
The standalone repository must exist before
`scripts/publish/publish_project_release.py` can create a release there; the
release script publishes the GitHub release asset and Zenodo deposit, but it
does not create the repository itself.
To regenerate any exemplar from the monorepo:

```bash
git clone https://github.com/docxology/template
cd template
uv sync --locked
./run.sh --project templates/template_code_project --pipeline --mode core
```

Replace `template_code_project` with any public exemplar name from the table
above. The standalone repositories are publication mirrors; use this monorepo
when you need the shared infrastructure, full render pipeline, or
cross-template validation.

The canonical exemplars also ship project-local composability overlays:
`domain_profile.yaml` declares review gates, source policy, artifact
expectations, and benchmark rubric preferences; `experiment_plan.yaml`
declares design-validation conditions, primary metric direction, expected
figures/tables, baselines, and ablations. These files are declarative inputs
for validation and benchmark tooling; they do not generate experiments or run
autonomous agents.

> **🔒 Confidentiality.** This is a **public** template repo. Only the
> canonical exemplars above (under `projects/templates/`) are git-tracked/pushed
> — `.gitignore` ignores `projects/*` and negates only `projects/templates/`. Any
> other project you add under `projects/` (research, client, or confidential work)
> stays **local-only and is never committed**; `scripts/audit/check_tracked_all.py`
> blocks any accidental commit in the pre-push hook and CI.

**Private lifecycle projects.** In Daniel's working checkout, confidential
projects live outside this public repo at `$TEMPLATE_PRIVATE_PROJECTS_ROOT`.
The simplified sidecar uses `working/` and `archive/`; optional `ongoing/`
(long-lived projects with no publication target) and optional
`active/` hot-seat folders support explicit work and default rendering.
`run.sh` and `python -m infrastructure.orchestration` auto-sync existing folders
into matching typed subfolders under `projects/`: `working/*` into
`projects/working/*`, `ongoing/*` into `projects/ongoing/*`, `archive/*` into
`projects/archive/*`, and optional
`active/*` into `projects/active/*`. `templates/` and optional `active/` links
behave like native rendered entries; `working/`, `ongoing/`, and `archive/` links are visible
for explicit targeted work but are not default-rendered. Inspect without changing
the tree: `uv run python -m infrastructure.orchestration link-projects --dry-run`.
Override the sibling path with `TEMPLATE_PRIVATE_PROJECTS_ROOT` or
`.private_projects_root`; disable auto-sync with `TEMPLATE_SKIP_LINK_SYNC=1`.
The symlinked project keeps working outputs at `projects/<subfolder>/<name>/output/`
(the private target), while final deliverables still copy to
`output/<subfolder>/<name>/` in this template checkout.

Other entries rotate between `projects/working/` and `projects/archive/` as work
progresses. Never hard-code their paths in long-lived docs — consult
[`docs/_generated/active_projects.md`](docs/_generated/active_projects.md)
(authoritative public scope, regenerated from `infrastructure.project.public_scope`) and
[`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md)
instead.

**Common commands:**

```bash
./run.sh                                     # Interactive project selection
./run.sh --project templates/template_code_project --pipeline --mode core
./run.sh --all-projects --pipeline           # All discovered projects sequentially
./secure_run.sh --steganography-only --project templates/template_code_project  # Re-watermark PDFs
# Create a runnable fork with the clean-copy helper; see "Forking an exemplar" below.
```

**Lifecycle:** rendered = `projects/templates/` plus optional `projects/active/`
(discovered, executed). The simplified private sidecar normally uses
`working/` and `archive/` (plus optional `ongoing/` for long-lived work with no
publication target); render sidecar projects explicitly with a qualified
name such as `working/{name}` or `ongoing/{name}`. See [`projects/PROJECTS_PARADIGM.md`](projects/PROJECTS_PARADIGM.md)
for lifecycle, slug rules, and discovery semantics.

## Checkout preparation and dispatch

Use the [Quickstart](#quickstart) for the clone-to-PDF flow and the
[startup and setup guide](docs/guides/startup-and-setup.md) for explicit locked
runtime and system-tool preparation. Ordinary `./run.sh --pipeline` does not
install uv, reconcile dependencies, or fall back from a broken selected runtime;
[RUN_GUIDE](docs/RUN_GUIDE.md) owns prepared dispatch and runtime selection.
For headless deployment, see [`docs/CLOUD_DEPLOY.md`](docs/CLOUD_DEPLOY.md).
Beginner walkthrough: [`docs/guides/getting-started.md`](docs/guides/getting-started.md).
One-page command reference: [`docs/reference/quick-start-cheatsheet.md`](docs/reference/quick-start-cheatsheet.md).
Twelve-level usage guide: [`docs/core/how-to-use.md`](docs/core/how-to-use.md).

## System Status

Current state is captured in `docs/_generated/COUNTS.md` (updated from discovery, test runs, and CI configuration).

Key elements:
- Active projects listed via `discover_projects()`
- Coverage enforced at 60% (infrastructure) and 90% (projects)
- Tests run with real data and computations
- Commands standardized to `uv run`
- Outputs organized per project under `output/{name}/`

See `docs/_generated/COUNTS.md` and `docs/development/testing/testing-guide.md` for details.

## 🎓 Skill-Based Learning Paths

Twelve progressive levels — Document Creation (1–3), Figures & Automation (4–6),
Test-Driven Development (7–9), System Architecture (10–12) — are documented
end-to-end in [`docs/core/how-to-use.md`](docs/core/how-to-use.md). Per-band
walkthroughs: [`docs/guides/getting-started.md`](docs/guides/getting-started.md),
[`docs/guides/figures-and-analysis.md`](docs/guides/figures-and-analysis.md),
[`docs/guides/testing-and-reproducibility.md`](docs/guides/testing-and-reproducibility.md),
[`docs/guides/extending-and-automation.md`](docs/guides/extending-and-automation.md).

## 🏗️ Project Structure

Two-layer architecture:

- **Layer 1 — `infrastructure/`** (generic, reusable): build, validation,
  rendering, LLM, publishing, etc. Plus `scripts/` (entry-point orchestrators)
  and `tests/` (infrastructure tests, ≥60 % coverage).
- **Layer 2 — `projects/<name>/`** (project-specific, customizable): `src/`
  (algorithms, ≥90 % coverage), `tests/`, `scripts/` (thin orchestrators),
  `manuscript/` (markdown sections + `config.yaml`).
- **Output** is generated under each exemplar's project-local
  `projects/templates/<name>/output/` tree. Final deterministic evidence
  (publication PDFs, figures, analysis data, hydrated manuscripts, and
  release/validation registries) may be tracked for public exemplars;
  checkpoints, logs, telemetry, pipeline snapshots, and LaTeX/slide build
  intermediates are disposable, ignored, and regeneratable.
- **Docs** live under `docs/` (full hierarchy in
  [`docs/AGENTS.md`](docs/AGENTS.md)); per-directory `AGENTS.md` files document
  every leaf.

### System Architecture Overview

A short summary lives here; full architecture diagrams (system overview,
module-dependency graph, per-stage data flow, configuration-system flow) are
maintained in [`AGENTS.md`](AGENTS.md#core-architecture) and
[`docs/core/architecture.md`](docs/core/architecture.md). In short:

- **Entry points:** `./run.sh` (interactive or `--pipeline`) and
  `uv run python scripts/runner/execute_pipeline.py --project <name> [--mode core]`;
  numbered orchestrators under `scripts/pipeline/` run `stage_00_setup.py` through `stage_13_docxplus.py` (setup → copy, LLM, executive report, metadata, ebook, docxplus — see [`scripts/AGENTS.md`](scripts/AGENTS.md)).
- **Orchestration:** the pipeline runs Setup → Tests → Analysis → Render →
  Validate → Copy, with optional LLM Review and LLM Translations stages.
- **Core systems:** importable `infrastructure/` packages (Layer 1; live list
  in [`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md))
  plus per-project `projects/{name}/src/` algorithms (Layer 2); see
  [`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md) for
  the live module list.
- **Data flow:** project source + manuscript markdown + `config.yaml` flow
  through the pipeline into `output/<name>/{pdf,figures,data,reports}/`.
- **Quality assurance:** infra ≥60 % and project ≥90 % coverage gates,
  no-mocks policy, deterministic seeds, real PDF/markdown validation.
- **Configuration:** `projects/{name}/manuscript/config.yaml` plus environment
  overrides feed PDF metadata, LaTeX preamble, figure labels, and validation
  rules.

**Directory Overview with Documentation Links:**

| Directory | Purpose | Documentation |
| --- | --- | --- |
| **`infrastructure/`** | Generic build/validation tools (Layer 1) | [infrastructure/AGENTS.md](infrastructure/AGENTS.md) |
| **`scripts/`** | Entry point orchestrators | [scripts/AGENTS.md](scripts/AGENTS.md) |
| **`tests/`** | Infrastructure test suite | [tests/AGENTS.md](tests/AGENTS.md) |
| **`projects/{name}/src/`** | Project-specific scientific code (Layer 2) | Per-project `AGENTS.md` |
| **`projects/{name}/tests/`** | Project test suite | Per-project `AGENTS.md` |
| **`docs/`** | **Documentation hub** | **[docs/documentation-index.md](docs/documentation-index.md)** |
| **`projects/{name}/manuscript/`** | Research manuscript sections | Per-project `AGENTS.md` |
| **`output/`** | Generated public evidence plus local build output | Final evidence is tracked selectively; runtime residue is ignored |

**📚 Explore Documentation:** See **[docs/documentation-index.md](docs/documentation-index.md)** for documentation structure

## 🔑 Key Architectural Principles

The repository follows a **thin orchestrator pattern**: business logic lives
only in `infrastructure/` and `projects/{name}/src/`; scripts coordinate, never
implement. Tests prohibit mock frameworks and prefer real execution; remaining
`pytest.monkeypatch` dependency replacements are explicitly inventoried rather
than treated as proof of a mock-free suite. Coverage gates remain strict. Full
narrative + benefits:
[`docs/architecture/thin-orchestrator-summary.md`](docs/architecture/thin-orchestrator-summary.md),
[`docs/core/architecture.md`](docs/core/architecture.md).

## ✨ Key Features

- **Test-driven development** with ≥60 % infra and ≥90 % project coverage gates
  ([`docs/core/workflow.md`](docs/core/workflow.md)).
- **Automated script execution** via thin-orchestrator scripts under
  `projects/{name}/scripts/` ([`scripts/AGENTS.md`](scripts/AGENTS.md)).
- **Markdown-to-PDF pipeline** with cross-referenced manuscripts and figure
  integration ([`docs/usage/markdown-template-guide.md`](docs/usage/markdown-template-guide.md),
  [`docs/modules/pdf-validation.md`](docs/modules/pdf-validation.md)).
- **Accessible presentation profile** that preserves archive rendering by
  default while optionally producing one semantic Beamer/Reveal pair per
  section ([`docs/usage/output-formats.md`](docs/usage/output-formats.md#accessible-presentation-profile)).
- **Validated build system** with 17 declared stages, a default 10-stage
  explicit core+LLM path and a default 8-stage `--mode core` path, and CI gates
  ([`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md)).
- **Generic + reusable** — drop the same `infrastructure/` into any project that
  follows the layout ([`docs/usage/template-description.md`](docs/usage/template-description.md)).

## 📦 Optional export: docxplus

An opt-in stage exports a project as a conforming `.docx` (and `.docxplus`, the same
bytes under a name that says so) which *also carries the project's own source tree*
in a signed manifest. Word, LibreOffice, and Google Docs open it as an ordinary
document; `docxplus` recovers the repository from inside it.

```bash
uv sync --extra docxplus
uv run python scripts/pipeline/stage_13_docxplus.py --project templates/template_code_project
```

The container format is imported from upstream
([docxology/docxplus](https://github.com/docxology/docxplus), pinned to a released
tag) rather than vendored: this repository stays the rendering engine, and the
specification stays the container project's business. The stage is excluded from
default runs by its `docxplus` tag and skips cleanly when the extra is absent, so
nobody who does not want it pays for it.

## 🔒 Security & Monitoring

LLM input sanitization (`infrastructure.llm.core.sanitization`), security
validators (`infrastructure.core.security`), runtime health checks
(`infrastructure.core.runtime.health_check`), rate limiting, and HTTP security
headers. Full surface and worked usage examples:
[`docs/development/security.md`](docs/development/security.md).

## 🛠️ Installation & Setup

### Installed SDK

Use an existing Python 3.14+ environment and an actual matching SDK wheel. Set
`SDK_PYTHON` to that environment's interpreter and `SDK_WHEEL` to the wheel's
local path; an intended version is not evidence that a download or package-index
release exists.

```bash
uv pip install --python "$SDK_PYTHON" "$SDK_WHEEL"
"$(dirname "$SDK_PYTHON")/research-template" --help
```

The wheel contains the `infrastructure` SDK and its `research-template` entry
point, not the exemplar trees or repository `scripts/`. The pipeline needs a
real project and its declared script targets; use a checkout to author the
canonical examples. Optional package extras, such as
`research-project-template[rendering,publishing]`, are distinct from checkout
development groups.

### Checkout author

Run `uv sync --locked` from the repository root to prepare `.venv/` from
`pyproject.toml`, `uv.lock` and `.python-version`. The supported CI minors are
3.14 and 3.15; the local default is 3.14. Already-prepared dispatch and explicit
runtime nomination are documented in [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md).

Pandoc and TeX are rendering prerequisites, not prerequisites for importing the
SDK. Follow the canonical
[startup and setup guide](docs/guides/startup-and-setup.md) for system tools,
the first selected core pipeline, and optional contributor checks. It also
documents `scripts/shell/setup-system-deps.sh`; `--check` observes preparation
without installing. To generate a manuscript, continue with the
[Quickstart](#quickstart).

## 🐳 Docker Support

`docker-compose up` (or `docker build -t research-template . && docker run -it
research-template`) builds a reproducible image with pandoc, TeX, Ollama LLM
server support, persistent model/output volumes, and hot-reload. See
`Dockerfile` and `docker-compose.yml`.

## 🔧 Customization

### Project Metadata Configuration

Set the title, authors, DOI, keywords, and output options in `config.yaml`
beside the manuscript sources. The renderer discovers populated `manuscript/`
or `docs/manuscript/` directories. The [configuration reference](AGENTS.md#configuration-system)
describes supported options and runtime overrides. Use the
[Code Project example](projects/templates/template_code_project/manuscript/config.yaml.example)
to see how rendering, publication, and optional translation settings fit together.

### Forking an exemplar

Use the canonical [fork guide](docs/guides/fork-an-exemplar.md) for the clean-copy
helper, new project/author identity, SDK source selection and preparation of the
fork's own environment. It also explains the source-bound `.template-export.json`
manifest and the difference between checkout-local and independent exported use.
Raw directory creation or copying is not an equivalent runnable-project setup.

### Adding Project-Specific Scripts

Place Python scripts under `projects/{name}/scripts/`. They must follow the
**thin orchestrator pattern**: import computation from `projects/{name}/src/`
or `infrastructure/`, handle only I/O / visualization / orchestration, print
output paths to stdout for manifest collection, and never implement algorithms
inline. Worked examples and the full pattern walkthrough live in
[`scripts/AGENTS.md`](scripts/AGENTS.md) and
[`docs/architecture/thin-orchestrator-summary.md`](docs/architecture/thin-orchestrator-summary.md).

### Manuscript Structure

Per-project manuscript files live in `projects/{name}/manuscript/`:
`config.yaml`, `preamble.md`, zero-padded numbered chapter files
(`00_abstract.md` onward), optional `S01_*.md` supplements, and
`99_references.md`. Exact chapter slugs vary per project — the canonical
exemplar is [`projects/templates/template_code_project/manuscript/`](projects/templates/template_code_project/manuscript/);
the numbering system and slug rules are authoritative in
[`docs/usage/manuscript-numbering-system.md`](docs/usage/manuscript-numbering-system.md).

## 📊 Testing

Fast local lane first: `uv run --no-sync python scripts/gates/local_gate.py format lint types`
runs the same commands as the `Lint & Type Check` job, and `--changed` narrows them to your
working-tree files. `gates`, `security`, `unit` and `infra` cover the remaining hosted lanes;
`--list` prints the exact argv.

TDD with strict coverage gates: **infrastructure ≥ 60 %**, **projects ≥ 90 %**.
No unit-level mock frameworks — tests use real data, real files; HTTP boundaries use `pytest-httpserver` (in-process test server). The
project pipeline runs a focused `pipeline-smoke` infrastructure contract plus
the selected project's declared test profile; its default quick selection is not
the whole release/native matrix. Run the full infrastructure gate explicitly
with `uv run python scripts/pipeline/stage_01_test.py --infra-only --infra-scope full`;
run a project suite with `uv run python scripts/pipeline/stage_01_test.py --project-only
--project <name>`. Per-suite commands and coverage report flags are documented in
[`tests/AGENTS.md`](tests/AGENTS.md) and
[`docs/development/testing/testing-guide.md`](docs/development/testing/testing-guide.md);
live coverage / test counts live in
[`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md).

## Output

Public exemplars retain deterministic deliverables and evidence under both
`projects/templates/<name>/output/` and the copied `output/templates/<name>/`
surface. These are retained publication evidence, not blanket-disposable trees.
Runtime state (`.checkpoints/`, `.pipeline/`, `logs/`, telemetry, snapshots) and
renderer intermediates remain local-only under the tracking policy.
Preserve retained public evidence before regeneration or cleanup; do not
blanket-delete either output tree. Private project outputs remain local-only.
See [Public Exemplar Outputs And Mirrors](#public-exemplar-outputs-and-mirrors).

## 🔍 How It Works

Two entry points — `./run.sh` (interactive or `--pipeline`) and
`uv run python scripts/runner/execute_pipeline.py --project <name> [--mode core]`.

<!-- BEGIN:STAGE_SUMMARY -->
The default [`pipeline.yaml`](infrastructure/core/pipeline/pipeline.yaml) declares **17 named stages** (indices 0–16). Default `--mode core` runs execute **8** stages; explicit `--mode live` executes **10** selected core and live stages. Opt-in tags (`archival`, `bundle`, `docxplus`, `ebook`, `metadata`, `provenance`, `science`) stay out of these selections unless a stage is invoked directly. YAML stage indices do not match `stage_NN_*.py` prefixes.
<!-- END:STAGE_SUMMARY -->

<!-- BEGIN:STAGE_TABLE -->
<!-- This block is generated from [`infrastructure/core/pipeline/pipeline.yaml`](infrastructure/core/pipeline/pipeline.yaml) by `scripts/docgen/stage_table.py`. Do not hand-edit. Stage indices are **0-based positions in the YAML** and intentionally do **not** match the `scripts/pipeline/stage_NN_*.py` numeric prefixes (for example, stage 11, "Copy Outputs", runs `scripts/pipeline/stage_05_copy.py`). -->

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

Full per-stage flowchart, failure/skip transitions, and the script-to-stage
mapping for `--mode core` live in [`AGENTS.md`](AGENTS.md#pipeline-stages) and
[`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md). Workflow narrative:
[`docs/core/workflow.md`](docs/core/workflow.md). Architecture narrative:
[`docs/core/architecture.md`](docs/core/architecture.md).

## 📚 Documentation Index

The curated documentation map lives in
[`docs/documentation-index.md`](docs/documentation-index.md). It is a maintained
map, not an exhaustive per-file inventory; generated counts and roster facts
remain source-bound. Top-level entry points:

- **System reference** in [`AGENTS.md`](AGENTS.md) and [`docs/AGENTS.md`](docs/AGENTS.md)
- **Walkthroughs:** [`docs/guides/getting-started.md`](docs/guides/getting-started.md),
  [`docs/core/how-to-use.md`](docs/core/how-to-use.md) (12 skill levels),
  [`docs/reference/quick-start-cheatsheet.md`](docs/reference/quick-start-cheatsheet.md)
- **Architecture:** [`docs/core/architecture.md`](docs/core/architecture.md),
  [`docs/architecture/thin-orchestrator-summary.md`](docs/architecture/thin-orchestrator-summary.md),
  [`docs/architecture/two-layer-architecture.md`](docs/architecture/two-layer-architecture.md)
- **Pipeline & build:** [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md),
  [`docs/CLOUD_DEPLOY.md`](docs/CLOUD_DEPLOY.md)
- **Modules:** [`docs/modules/modules-guide.md`](docs/modules/modules-guide.md),
  [`infrastructure/AGENTS.md`](infrastructure/AGENTS.md)
- **Quality / testing:** [`tests/AGENTS.md`](tests/AGENTS.md),
  [`docs/development/testing/testing-guide.md`](docs/development/testing/testing-guide.md)
- **Agent code navigation:** [`docs/guides/codegraph-local.md`](docs/guides/codegraph-local.md),
  [`docs/guides/leann-local.md`](docs/guides/leann-local.md)
  (optional local indexes; never committed artifacts)
- **Best practices:** [`docs/best-practices/best-practices.md`](docs/best-practices/best-practices.md)
- **Live facts (auto-derived):** [`docs/_generated/COUNTS.md`](docs/_generated/COUNTS.md),
  [`docs/_generated/active_projects.md`](docs/_generated/active_projects.md)
- **Per-directory `AGENTS.md`** files in `infrastructure/`, `scripts/`, `tests/`, `docs/`, and every `projects/{name}/{src,scripts,tests,manuscript}/`.

## 🤝 Contributing

**[contribution guide](docs/development/contributing.md)** | **[Code of conduct](docs/development/code-of-conduct.md)** | **[Roadmap](docs/development/roadmap.md)**

We welcome contributions! To contribute:

1. Ensure all tests pass with coverage requirements met - [Testing Guide](tests/AGENTS.md)
2. Follow the established project structure - [Architecture](docs/core/architecture.md)
3. Add tests for new functionality - [Workflow](docs/core/workflow.md)
4. Update documentation as needed - [Documentation Guide](docs/AGENTS.md)
5. **Maintain thin orchestrator pattern** - scripts use src/ methods - [Pattern Guide](docs/architecture/thin-orchestrator-summary.md)

**Recent Improvements:**

- Build system optimizations - [Performance Optimization](docs/operational/config/performance-optimization.md)
- Test suite enhancements
- Simplified directory structure with markdown/ elimination

## 📄 License

This project is licensed under the Apache License 2.0. See the [LICENSE](LICENSE) file for details.

## 📚 Citation

The machine-readable [`CITATION.cff`](CITATION.cff) is the single source of
truth (GitHub's "Cite this repository" widget reads it). If you use this
template in your research, please cite:

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.19139090.svg)](https://doi.org/10.5281/zenodo.19139090)

Use the citation metadata attached to the actual released version you consume.
The concept DOI recorded here is metadata, not proof that a prepared version or
its assets are available from Zenodo; verify the actual release and archival
records through the [publication runbook](docs/guides/publication-runbook.md).

**BibTeX:**

```bibtex
@software{friedman_template_2026,
  author    = {Daniel Ari Friedman},
  title     = {A template/ approach to Reproducible Generative Research:
               Architecture and Ergonomics from Configuration through Publication},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.19139090},
  url       = {https://doi.org/10.5281/zenodo.19139090}
}
```

**Plain text:**
Daniel Ari Friedman. (2026). *A template/ approach to Reproducible Generative
Research: Architecture and Ergonomics from Configuration through Publication.*
Zenodo. <https://doi.org/10.5281/zenodo.19139090>

## 🆘 Troubleshooting

Common issue catalog — failing tests, missing pandoc/xelatex, PDF quality, LLM
unavailability — lives in
[`docs/operational/troubleshooting/README.md`](docs/operational/troubleshooting/README.md)
and [`docs/reference/faq.md`](docs/reference/faq.md). Pipeline entry points and
flags: [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md). PDF validator:
[`docs/modules/pdf-validation.md`](docs/modules/pdf-validation.md).

## 🔄 Migration from Other Projects

To adapt this template: copy `infrastructure/` and `scripts/`, mirror the
`projects/{name}/{src,tests,scripts,manuscript}/` layout, adopt
`config.yaml` (see [`AGENTS.md`](AGENTS.md#configuration-system)), and validate by
running the pipeline. Worked examples:
[`docs/usage/examples.md`](docs/usage/examples.md),
[`docs/best-practices/migration-guide.md`](docs/best-practices/migration-guide.md).

## 🏗️ Architecture Benefits

Thin orchestrator pattern delivers single-source-of-truth business logic,
high testability (≥90 % project coverage), reusability across projects,
and CI-gated quality. Full benefits + rationale:
[`docs/core/architecture.md`](docs/core/architecture.md).

---

## Quick Navigation by Task

| Task | Start here |
| --- | --- |
| **Assistants / editors** | [`AGENTS.md`](AGENTS.md#for-assistants-and-automation), [`.agents/AGENTS.md`](.agents/AGENTS.md) |
| Write documents | [`docs/guides/getting-started.md`](docs/guides/getting-started.md), [`docs/usage/markdown-template-guide.md`](docs/usage/markdown-template-guide.md) |
| Add figures | [`docs/guides/figures-and-analysis.md`](docs/guides/figures-and-analysis.md), [`docs/usage/visualization-guide.md`](docs/usage/visualization-guide.md) |
| Fix issues | [`docs/operational/troubleshooting/README.md`](docs/operational/troubleshooting/README.md), [`docs/reference/faq.md`](docs/reference/faq.md) |
| Understand architecture | [`docs/core/architecture.md`](docs/core/architecture.md), [`docs/architecture/two-layer-architecture.md`](docs/architecture/two-layer-architecture.md) |
| Configure system | [`docs/operational/config/configuration.md`](docs/operational/config/configuration.md), [`AGENTS.md`](AGENTS.md) |
| Run pipeline | [`docs/RUN_GUIDE.md`](docs/RUN_GUIDE.md) |
| Contribute code | [`docs/development/contributing.md`](docs/development/contributing.md), [`docs/rules/AGENTS.md`](docs/rules/AGENTS.md) |
| Find all docs | [`docs/documentation-index.md`](docs/documentation-index.md) |
| Check the backlog | [`TO-DO.md`](TO-DO.md) |
| See what changed | [`CHANGELOG.md`](CHANGELOG.md) |

---

## 🎉 Get Started Now

**Ready to begin?** Choose your path:

1. **New User?** → Start with **[Quickstart](#quickstart)** or **[docs/guides/getting-started.md](docs/guides/getting-started.md)**
2. **Developer?** → Read **[docs/core/architecture.md](docs/core/architecture.md)** and **[docs/core/workflow.md](docs/core/workflow.md)**
3. **Need Help?** → Check **[docs/reference/faq.md](docs/reference/faq.md)** or **[docs/operational/troubleshooting/README.md](docs/operational/troubleshooting/README.md)**
4. **Explore All Docs?** → Browse **[docs/documentation-index.md](docs/documentation-index.md)**

**📚 Documentation Hub:** All documentation is organized in the **[docs/](docs/)** directory with guides for every aspect of the template.
