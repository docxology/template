# tests/infra_tests/project/ — Tests for `infrastructure.project`

## Purpose

Auxiliary print controls use actual Source copies, audited workers, real
Pandoc/Poppler and original supervisor handles. Keep the one shared native
fixture scoped to Darwin; do not replace ToolAPI, Code, or hosted collectors
with mocked results. Hosted end-to-end qualification still requires a real
same-run artifact; local byte predicates do not claim API authentication.

Tests for `infrastructure.project.discovery` (`discover_projects`, project metadata loading) and `infrastructure.project.validation` (`validate_project_structure`). All tests follow the No-Mocks Policy: real `tmp_path` directories with real files instead of mocks.

## Files

- `_root_descendant.py` checks that the host can observe a process before the census, lane and runtime controls start a detached child. These tests require native `ps` access. Run them on the hosted Linux and macOS workers if a local profile refuses that prerequisite. A refused launch leaves cleanup unverified.

- `test_pdfium_fixture_preparation.py` — actual-platform locked wheel selection, finite curl capability DATA, physical scratch/file controls and hosted fixture ordering; no network or native-provider grant.

- `test_discovery.py` — exhaustive coverage of `discover_projects()`: nested project layouts, qualified-name handling, the `src/` + `tests/` runnable filter, manuscript-only projects, archived/in-progress filtering, edge cases (~47 KB)
- `test_standalone_conformance.py` — standalone repository conformance rules: public/private profiles, required files/dirs, API placeholders, manuscript schema/sources, version alignment, CI pins/workflows, links, exemptions, fleet aggregation, and non-destructive stubs
- `test_standalone_conformance_runtime.py` — runtime conformance checks with real `tmp_path` fixtures: `docs.ignored-shipped-paths` (gitignored/untracked inline-code path claims), `ci.inherited-workflows` (auto-close-on-open issue workflows), `ci.actions-enabled` (`enabled=true` with `--check-gh`, skipped offline/local-only), links, and hygiene
- `test_standalone_conformance_repository.py` — repository metadata and manuscript checks with real `tmp_path` fixtures: `versioning.pyproject-metadata`, `versioning.repository-url` (origin/profile match, Homepage/Upstream ignored), `versioning.uv-lock` (missing warning and `uv lock --check --offline`), and `manuscript.render-formats` (all-false mapping fails)
- `test_validation.py` — `validate_project_structure()` happy paths and failure modes (missing dir, missing `src/`, missing `tests/`, no Python files in `src/`)
- `test_thin_orchestrator_drift.py` — drift policy: **repo** `scripts/` fat files emit **WARNING**; **project** `scripts/` fat files emit **ERROR**; `scan_project_scripts()` only scans `PUBLIC_PROJECT_NAMES` exemplars
- `test_drift_pyproject_publication.py` — `check_pyproject_publication_consistency()`: `[project] version` / `[project] authors` in each exemplar's `pyproject.toml` must match `CITATION.cff`. Positive controls prove the detector fires on injected version drift, scaffold placeholder authors, uncredited authors, and unparseable TOML; negative controls pin PEP 440 equivalence (`0.1 == 0.1.0`) and the skip rules for absent/`dynamic` keys

## Drift vs line-count policies

| Scope | Tool | Fat script (≥200 lines, 3+ non-trivial functions) |
| --- | --- | --- |
| `scripts/` (repo) | `check_repo_scripts()` | WARNING — consider moving helpers to `infrastructure/` |
| `projects/{name}/scripts/` | `check_project_scripts()` | ERROR — move logic to `src/` |
| Public exemplar scripts | `scan_project_scripts()` | FAIL at 250 lines (WARN at 150) |

Project script detection uses paths starting with `projects/` and containing `/scripts/`.

## Running

```bash
uv run pytest tests/infra_tests/project/ -v
uv run pytest tests/infra_tests/project/ --cov=infrastructure.project --cov-report=term-missing
```

## See Also

- [`../../../infrastructure/project/AGENTS.md`](../../../infrastructure/project/AGENTS.md) — module under test
- [`../AGENTS.md`](../AGENTS.md)
- [`README.md`](README.md)

The test_active_pipeline_diagnostics.py controls cover actual phase deltas/raw bytes, symlink and byte/census refusals, literal Source registry admission without execution, and real validator issues with foreign-source refusal. The Active domain source remains standalone.


`test_public_root_policy_census.py` checks actual Source-template Git/file
admission, strict fresh member/fixture review binding, executable workflow input
admission and macOS export programs, and real CLI refusal before census on wrong
Source. It discovers the real dispatch guard by its declared input contract,
not a job name or positional step index. Component DATA fixtures never stand in
for an original census or classified runtime acceptance.

Root authoring and optional-catalog runtime controls preserve every retained
shared-fixture family's declared lane and required prerequisites, including
external DATA. Do not default those cases to core or waive their obligations.
Keep actual selected-interpreter, custody and unexecuted-catalog consumers,
not declaration inventories or incidental family totals. Local nested pytest
scratch must be physically outside every Source, Git and selected-runtime tree.

Document-action shell controls supply all declared optional inputs before
exercising real invalid-mode and missing/nonexecutable-Python refusals. Do not
replace these boundaries with output echoes. Public exemplar metadata comes
from the canonical roster generator; keep public manifest and physical tracking
checks, not generated-copy, heading-wording or test-count assertion pins.
