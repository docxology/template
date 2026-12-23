# tests/infra_tests/ - Infrastructure Module Tests

Infrastructure tests cover the reusable modules under `infrastructure/`. They use real files, real subprocesses, and real services when a test explicitly requires one. **No mocks** (`MagicMock`, `mocker.patch`, `unittest.mock`) are allowed anywhere.

## Coverage

```bash
uv run python scripts/pipeline/stage_01_test.py --infra-only --infra-scope pipeline-smoke
uv run python scripts/pipeline/stage_01_test.py --infra-only --infra-scope full
uv run pytest tests/infra_tests/ --cov=infrastructure --cov-report=html --cov-fail-under=60
uv run pytest tests/infra_tests/ -m "not requires_ollama"
```

Floor: **60%** for the full scope. `pipeline-smoke` is intentionally coverage-free
and is used inside project pipelines as a fast real contract check. Coverage is
measured over `infrastructure/` only.

## Optional dependencies (Ollama / LaTeX / pandoc)

Some tests are gated behind optional external tools. `requires_ollama` tests
**fail-loud** when Ollama is absent (by design — auto-started first, then a
setup-guidance failure); `requires_latex`/pandoc rendering tests **skip** when no
TeX engine or pandoc is found. Deselect either surface explicitly, e.g.

```bash
uv run pytest tests/infra_tests/ -m "not requires_ollama and not requires_latex"
```

The full opt-out + setup commands, which features become unavailable, and the
per-marker behaviour live in the
[optional-dependencies capability matrix](../../docs/development/optional-dependencies.md).

## Directory -> Module Mapping

| Directory | Focus |
|-----------|-------|
| `autoresearch/` | `infrastructure/autoresearch/` — deterministic readiness planning and reports |
| `benchmark/` | `infrastructure/benchmark/` plus `pytest-benchmark` suites |
| `config/` | `infrastructure/config/` — secure_config schema expectations |
| `core/` | `infrastructure/core/` — logging, files, runtime, pipeline, telemetry, security |
| `core/config/` | Config schema extensions, strict loading, JSON schema |
| `core/pipeline/` | Lower-level pipeline helpers such as multi-project parallelism |
| `core/telemetry/` | Telemetry retention and report rotation |
| `documentation/` | `infrastructure/documentation/` — figures, API docs |
| `doctor/` | `infrastructure/doctor/` — diagnostics, safe fixes, undo, scorecards |
| `fonds/` | `infrastructure/fonds/` — fonds discovery, structure validation, confidentiality guards |
| `gates/` | `scripts/gates/` — opt-in gate scripts, pass and fail paths |
| `git_hook_smoke/` | Fast pre-push smoke coverage |
| `orchestration/` | `infrastructure/orchestration/` — CLI, menu, PipelineRunner, logs, secure wrapper |
| `pipeline/` | Contract tests for the declarative pipeline DAG (`pipeline.yaml`) |
| `project/` | `infrastructure/project/` — discovery, layout validation |
| `prose/` | `infrastructure/prose/` — readability, outline, editorial quality, reports |
| `provenance/` | `infrastructure/provenance/` — content-addressed artifact tracking and lineage |
| `reference/` | `infrastructure/reference/` — BibTeX parse/write, models, CLI |
| `search/` | `infrastructure/search/` — literature client, backends, cache, CLI |
| `llm/` | `infrastructure/llm/` — Ollama client, prompts, streaming, reviews, translations |
| `methods/` | `infrastructure/methods/` — methods orchestration plans |
| `publishing/` | `infrastructure/publishing/` — metadata, citations, Zenodo, arXiv |
| `rendering/` | `infrastructure/rendering/` — PDF, LaTeX, web, slides |
| `reporting/` | `infrastructure/reporting/` — pipeline reports, dashboards, executive summaries |
| `scientific/` | `infrastructure/scientific/` — benchmarking, stability |
| `skills/` | `infrastructure/skills/` — SKILL.md discovery, manifest |
| `steganography/` | `infrastructure/steganography/` — watermarking, encryption |
| `validation/` | `infrastructure/validation/` — docs scanning, links, repo scanning, integrity |
| `validation/docs/` | Documentation linter regressions: Mermaid, links, consistency, doc pairs |
| `regression/` | Negative controls for the `tests/regression/` collection manifest |
| `research/` | `infrastructure/research/` — research workflow plus `scripts/pipeline/stage_10_research_workflow.py` |
| `rules/` | `infrastructure/rules/` — rule discovery, structure validation, public scope |
| `sia/` | `infrastructure/sia/` — loop runner, CLI, context ledger, evaluation |
| `tools/` | `infrastructure/tools/` — tool discovery, structure validation, public scope |

Top-level files outside subfolders include `test_docs_discovery_consistency.py`,
`test_documentation_index_invariants.py` (documentation invariants),
`test_backup_restore_contract.py` (real disposable rsync round trips for the
full-backup/restore shell pair plus daily/weekly failure and remote-validation
checks), `test_stage_05_copy_formats.py` (real
filesystem Stage 5 HTML-only copy behavior with clean and stale-PDF source
trees), `test_cogant_coverage_table_check.py` (parses
the COGANT staging `check_coverage_table.py` helper for manuscript Table 9 vs
`coverage report`), and `test_cogant_manuscript_crossrefs_audit.py` (loads
`audit_manuscript_crossrefs.py` against the staging manuscript tree).

## File Naming Convention

Prefer **one behavioral test module per production module**. Use
``@pytest.mark.parametrize`` for branch/error paths instead of spawning
``*_expanded_coverage*`` or ``*_full_coverage*`` companion files.

Legacy ``*_coverage*`` suffix files were removed in the 2026-05-24 wave-3
consolidation. Do not add parallel supplement tiers for new work.

## See Also

- [`AGENTS.md`](AGENTS.md)
- [`../README.md`](../README.md)
