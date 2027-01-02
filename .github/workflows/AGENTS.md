## Fast functional CI

`ci.yml` runs on main pushes, pull requests and manual dispatch. It uses Linux
and Python 3.14: lint/types and public data/security guards, pipeline smoke,
a standalone wheel build and focused behavioral tests for every public template,
and the required `CI Gate`. `.github/project-smoke.json` names the actual tests;
the smoke runner refuses missing projects, empty selections and escaping paths.
These are functional checks, with no full-suite coverage or native acceptance claim.

Ordinary functional infrastructure and document-consuming contract jobs import
one genuine same-run Source-bound Linux store, then revalidate pinned tools.
The producer has 300 minutes including capture and upload. Consumer envelopes,
ten-minute smoke-execution steps and original deep-contract clocks are unchanged.
The project matrix waits for the producer. Only Search restores its snapshot
and verifies the converter, with 180 minutes for the job and ten minutes for tests.
See [the canonical CI guide](../../docs/development/ci.md) for custody and budgets.

Manual CI dispatch accepts an optional exact public `coverage-project` and calls
`exemplar-coverage.yml` for its own locked release-profile measurement. The
**Public exemplar coverage** workflow calls the same job across the complete
Source-derived roster in one dispatch, with up to eight concurrent projects and separate
commit/input-hash bound artifacts. Its optional project input selects exactly
one public exemplar. Require every selected measurement and the final matrix
gate, then verify the retrieved artifacts before updating coverage provenance.
The public matrix and CI share one Linux document preparation workflow. Each
run creates its own verified store artifact. Search and Textbook restore it in
converter mode. EDA restores it in native mode. These three jobs require an exact
artifact ID, manifest digest and fresh provider verification. The public matrix
skips preparation for single-project requests without document dependencies.
All coverage jobs retain their 135-minute limit and original test budgets.
The reusable coverage job prepares converters for Search's real HTML/citeproc
and Textbook's real EPUB consumer, and native providers for EDA's real
XeLaTeX/font test. Other own suites retain their locked Python readers and
existing tools; full native/publication acceptance prepares its own prerequisites.
The ordinary `CI Gate` also requires both complementary infrastructure lanes and
accepts the optional coverage job's skip only when unrequested.

The former cross-version/full-suite matrix remains in `hardening.yml`, invoked
manually. In `platform-required-acceptance.yml`, select `sdk-v1` for the
5.3.0 SDK release. The default `full` profile retains independent scientific,
native, auxiliary and Root stress checks. Each profile requires its own
authenticated evidence for the exact commit. Further
hardening choices and the local commands are in [`docs/development/ci.md`](../../docs/development/ci.md).

# CI/CD Workflows

Root-original acceptance prepares an exact Source-locked PDFium wheel before
execution-user setup. `TEMPLATE_TEST_PDFIUM_WHEEL` is a narrowly approved public
fixture locator; Linux grants read/search access only to its fresh `template-*`
asset root. The fixture helper requires curl 8.4.0 or newer and verifies exact
bounded bytes without installing them or granting native execution authority.
Each hardening infrastructure matrix cell also prepares and exports this exact
fixture after environment sync, before selecting its external-fixture controls.
Missing preparation remains a failure, never a reason to skip those controls.

Changed wrapping-header contracts run `test_latex_texttt_native.py` in the
existing deep-contract lane with a prepared real XeLaTeX provider. Pure rendering
smoke remains separate; the native regression requires zero compiler errors for
both the selected-package and absent-package fallback document inputs.


## Overview

The `workflows/` directory contains GitHub Actions workflows that automate the continuous integration and delivery pipeline for the Research Project Template. These workflows ensure code quality, test reliability, and compatibility across environments.

## Directory Structure

```mermaid
flowchart LR
    W[.github/workflows/]
    W --> META[AGENTS.md · README.md]
    W --> FAST[ci.yml<br/>Linux/Python 3.14 functional checks · CI Gate]
    W --> CI[hardening.yml<br/>Manual complete Source-derived matrices<br/>Slow lane · Hardening Gate]
    W --> STALE[stale.yml<br/>Auto-label/close stale issues/PRs]
    W --> REL[release.yml<br/>Manual publication from an accepted version tag]
    W --> REQUIRED[platform-required-acceptance.yml<br/>SDK or full qualification]
    W --> DA[dependabot-automerge.yml<br/>Auto-merge safe Dependabot PRs]
    W --> RB[rebind.yml<br/>Post-merge receipt rebind on main]

    classDef d fill:#0f172a,stroke:#0f172a,color:#fff
    classDef code fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef doc fill:#0f766e,stroke:#0f172a,color:#fff
    class W d
    class FAST,CI,STALE,REL,REQUIRED,RB code
    class META doc
```

## Infrastructure coverage

Use [the dedicated workflow](infrastructure-coverage.yml) only on reviewed
source. The [CI guide](../../docs/development/ci.md#infrastructure-coverage)
describes owner dispatch and the head-specific PR body edit, tree checks,
artifact verification and costs.
Keep the complete Linux 3.14 selection and union verifier aligned with
hardening. Preserve its independent manual matrix and both existing gates.

## Optional exhaustive hardening (`hardening.yml`)

### Triggers

`workflow_dispatch` only. Each manual run uses its unique run ID and preserves
its evidence independently. This lane is not a requirement for ordinary main
integration. Its aggregate check is named **Hardening Gate**.

**Global env:** `UV_FROZEN=true`, `MPLBACKEND=Agg` (non-interactive matplotlib backend).

### Job Graph

`health`, `validate`, `security`, and `docs-lint` run independently alongside **`lint`**; each uses its own checkout and setup. `setup-hook-windows-smoke` depends on **`verify-no-mocks`** and **`detect`** and is skipped unless `needs.detect.outputs.setup_hook == 'true'`. The test jobs run through the independent `verify-no-mocks` subtree; `test-infra` also consumes `detect-projects`. An individual job can pass when lint fails. The aggregate `ci-gate` must still fail when a required job fails or is unexpectedly skipped. This graph describes [`hardening.yml`](hardening.yml); workflow checks and review verify its current dependencies and aggregate policy.

```mermaid
flowchart TB
    DET[detect<br/>optional-project outputs]
    DETP[detect-projects<br/>validated capability matrix output]
    ACTLINT[actionlint<br/>lints workflow YAML · standalone]
    LINT[lint]
    HEALTH[health<br/>unified JSON artefact]
    VNM[verify-no-mocks<br/>parallel with lint · no needs:]
    VAL[validate]
    SEC[security]
    DL[docs-lint<br/>mermaid + cross-links + consistency<br/>installs mmdc + chrome-headless-shell]
    VNM --> SHW[setup-hook-windows-smoke<br/>skipped if no setup_hook.py]
    DETP -.->|infra_matrix output| TI
    VNM --> TI[test-infra<br/>dynamic matrix from detect-projects<br/>manual: ubuntu × 3.14/3.15 + macOS × 3.15<br/>full supported matrix · four complete shards per environment]
    TI --> IC[coverage-infra<br/>complete 3.14 Linux union ≥60%]
    VNM --> TR[test-regression<br/>claim-binding pins · tests/regression/]
    VNM --> TP[test-project<br/>capability manifest roster × canonical Python versions<br/>stage_01_test.py --project per cell]
    VNM --> FL[fep-lean<br/>ubuntu-only · skipped if no lean-toolchain]
    DET --> SHW
    DET --> FL
    DETP --> TP
    PERF[performance<br/>no needs · CI-FAST-PERF-1]

    classDef gate fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef matrix fill:#0f766e,stroke:#0f172a,color:#fff
    classDef terminal fill:#7c2d12,stroke:#0f172a,color:#fff
    classDef info fill:#334155,stroke:#0f172a,color:#fff
    class DET,DETP,LINT,VNM gate
    class TI,TR,TP,FL,SHW matrix
    class VAL,SEC,DL,PERF,ACTLINT terminal
    class HEALTH info
```

### Shared setup — local composite actions

Jobs that need Python share one local composite action,
[`.github/actions/setup-python-env`](../actions/setup-python-env/action.yml),
which runs `astral-sh/setup-uv` (with `uv.lock` cache) + `actions/setup-python`.
The pinned action SHAs and cache config live there once instead of being
copy-pasted per job. Usage (checkout **must** come first — a local action's
files only exist after checkout):

```yaml
steps:
  - uses: actions/checkout@<sha>
  - uses: ./.github/actions/setup-python-env       # defaults to Python 3.14
    # with: { python-version: ${{ matrix.python-version }} }  # matrix jobs only
  - run: uv sync                                    # per-job groups stay explicit
```

`detect` and `actionlint` are checkout-only and do not use it. Each job keeps
its own `uv sync …` line so optional groups (`rendering`/`monitoring`/`discopy`)
remain visible per job. When bumping a setup action's SHA, edit the composite
action — not each job.

The gate steps are shared the same way, by both `ci.yml` and this workflow:

| Action | Callers |
| --- | --- |
| [`setup-actionlint`](../actions/setup-actionlint/README.md) | the `actionlint` job of each workflow (one pin: release commit, version, installer SHA-256) |
| [`run-public-lint`](../actions/run-public-lint/README.md) | `lint` in both workflows; `ci.yml` passes `safety-scan: "true"`, hardening passes `type-check: ratchet` |
| [`run-tracked-guards`](../actions/run-tracked-guards/README.md) | `lint` in both workflows (sequential, blocking) |
| [`run-safety-scan`](../actions/run-safety-scan/README.md) | hardening `security` (Bandit over the Source-derived roster, `no-mocks: "false"`); `ci.yml` reaches it through `run-public-lint` |
| [`check-browser`](../actions/check-browser/README.md) | `ci.yml` `test-infra` and `test-contract` |
| [`setup-tex-toolchain`](../actions/setup-tex-toolchain/README.md) | hardening `test-infra-slow` and `release-rehearsal` (identical cached xelatex/bibtex block) |

`run-public-lint` runs its gates concurrently inside one step — Ruff check, Ruff
format, and the type gate each write their own log and the step aggregates their
exit status — so the measured serial lint time no longer adds up. The
public-source scope producer and the tracked-tree guards stay sequential. A
GitHub Actions step cannot overlap another step, so the safety scan joins the
same wave from inside `run-public-lint` rather than as a sibling step.

The `health` and `docs-lint` jobs additionally share
[`.github/actions/setup-docs-lint`](../actions/setup-docs-lint/action.yml),
which provisions the pinned Node runtime/cache plus real `mmdc` and
`chrome-headless-shell`. This keeps unified health's `docs-lint` constituent
behaviorally equivalent to the dedicated documentation job.

### Job Details

#### 1. Lint & Type Check (`lint`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **Shared gates:** [`run-public-lint`](../actions/run-public-lint/README.md) with `type-check: ratchet` (Ruff check, Ruff format check, `scripts/gates/mypy_ratchet.py`, concurrently with separate logs) and [`run-tracked-guards`](../actions/run-tracked-guards/README.md) (confidentiality, secrets, generated artifacts — sequential).
- **Tools:** `./.github/actions/run-public-lint` (Ruff check, Ruff format check, `scripts/gates/mypy_ratchet.py`), `./.github/actions/run-tracked-guards` (confidentiality, secrets and generated artifacts), `scripts/audit/check_exemplar_configs.py`, and `scripts/audit/check_release_versions.py` (with `--tag "$RELEASE_TAG"` when manually dispatched at a tag ref). The publication audit is **not** part of this job: `hardening.yml` runs the source-only `publication-audit --all-public --strict --format json`, and `release.yml` runs the modular `scripts/audit/check_publication_outputs.py --all-public --strict --jobs 4` over rendered exemplars and uploads one receipt per project.
- **Scope:** Ruff and mypy use the public scopes from `infrastructure.project.public_scope ci-paths` (resolved once inside the shared action); Bandit lives in the `security` job.

#### 2. Static Health Report (`health`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **Depends on:** nothing; the job performs its own checkout and setup alongside `lint`.
A red static gate turns this job red and blocks `ci-gate`; this page does not certify hosted-runner behavior beyond that.
- **Purpose:** Runs `uv run python -m infrastructure.core.health --json --quiet` → `health-report.json`; every represented static gate blocks, while behavioral and platform matrices remain separate jobs; a gate exiting non-zero must turn the job red, and warnings alone never satisfy it. Negative control: when any represented static gate fails, `infrastructure.core.health` exits non-zero and blocks this job rather than reporting green alongside a failure.
A negative control backs this contract: deliberately breaking any represented static check locally flips the aggregate health report away from healthy status, which blocks the job.
  - **Negative control:** removing or weakening a represented static gate in `infrastructure/core/health.py` must make the `health` job fail on the next run — a green report with a missing gate is invalid.

#### 3. Verify No Mocks Policy (`verify-no-mocks`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **Script:** [`scripts/audit/verify_no_mocks.py`](../../scripts/audit/verify_no_mocks.py) (repository root)
- **Enforced policy:** no configured prohibited mock-framework imports/calls
  (`MagicMock`, `mocker.patch`, `unittest.mock`, and related lexical forms) in
  test files.
- **Boundary:** `--inventory` separately classifies permitted environment
  isolation and semantic dependency replacement. CI enforces a zero ceiling
  for dependency replacements; environment isolation remains permitted.

#### 3b. Setup hook — Windows smoke (`setup-hook-windows-smoke`)

- **Runner:** `windows-latest` / Python 3.14
- **Depends on:** `verify-no-mocks`
- **Conditional:** `if: needs.detect.outputs.setup_hook == 'true'` — no-op skip when no project ships [`infrastructure.project.setup_hook`](../../infrastructure/project/setup_hook.py). The `detect` job computes this because job-level `hashFiles()` is invalid in GitHub Actions.
- **Step:** `uv run pytest tests/infra_tests/project/test_setup_hook.py` with `PYTHONUTF8=1`

#### 4. Infrastructure Tests (`test-infra`)

- **Pinned source setup:** `test-infra` and `coverage-infra` both initialize the direct submodule declared by the actual Root gitlink and `.gitmodules` using the pinned checkout action's `submodules: true`. This checks out the committed kmyth object; the declaration's branch is not used to advance it. Initialization is an explicit network-capable setup boundary before Python setup and source observation. Tests subsequently clone this actual local checkout without network. Both jobs use `persist-credentials: false`, so setup credentials are removed before test or merge code runs. The merge runner receives the same complete source bytes as the coverage workers; missing pins remain failures, with no fixture fabrication or skip. Genuine clone/reference and submodule-tamper controls in `tests/infra_tests/project/test_public_reference.py` verify the native Git inventory and pinned object bytes without workflow Source-text guards. `test-project`, `test-infra-slow`, and `public-matrix-receipt` use the same pinned, credential-free checkout contract before their genuine standalone export controls.
- **Sync:** `uv sync --locked --group public-exemplars --group installed-build`. Genuine wheel/sdist controls use the prepared, locked build backend.
- **Offline warm:** a scratch `uv sync --frozen` against the selected interpreter re-populates the uv cache with every locked default-group wheel (setup-uv prunes registry wheels from the saved cache), so infra tests that build fresh environments with `uv sync --locked --offline` do not depend on a cold or pruned cache. The scratch environment is deleted.
- **Document tools:** Both platforms invoke [`setup-acceptance-documents`](../actions/setup-acceptance-documents/action.yml) once. Linux verifies immutable source/compiler/dependency inputs and exact glibc-linked Pandoc/crossref bodies; macOS verifies exact official archives. Font archives, complete TeX/native-reader preparation and actual executable probes remain required. Linux installs `poppler-utils`; macOS installs `poppler`. Both lanes directly check `pdftoppm` and `pdffonts` before the actual PDF controls. Package caches cannot certify preparation or acceptance.
- **Matrix:** Supported environments are: Linux Python 3.14/3.15 and macOS Python 3.15. The source-declared `ci_infra_partition.py` emits four complete module shards per environment (source-derived cell count). The four measured C4 families are assigned distinct shards; every other current or future collected module receives a stable SHA-256 assignment. No test is marked slow or removed by partitioning.
- **Selection:** `ci_infra_shard_plugin` partitions actual pytest collection after the unchanged ordinary marker expression. Each selected case belongs to exactly one shard; empty/duplicate/noncanonical inventory, worker disagreement and incomplete actual completion fail. The plugin is explicitly loaded for this invocation, so nested pytest jobs retain their own selection.
- **Diagnostics:** On the xdist controller the plugin also keeps a bounded, diagnostics-only record (`output/readiness/ordinary-infra-ci/diagnostics/shard-N.json`) of active cases, recent events, first failures and worker loss, labeled by declared public test family and member hash only. Every shard uploads it with `if: always()` as `infra-diagnostics-<os>-<python>-<shard>`; the manual `test-infra-slow` job loads the plugin with `--infra-ci-observer-only slow` to retain `shard-slow.json` as `infra-diagnostics-slow` without partition or selection admission. These records identify where a crashed or cancelled job was, and cannot replace a selection receipt or authorize coverage.
- **Budgets:** The job is 90 minutes, pytest remains `--timeout=120`, and every existing per-case timeout override remains effective. Linux retains `-n auto`, macOS retains `-n 2`, and both use `--dist load --maxschedchunk=1`. Faster completion is a hypothesis until fresh hosted timings establish it; additional jobs repeat preparation and may increase total runner minutes.
- **Coverage:** Only the four Python 3.14/Linux shards instrument execution. Per-shard thresholds are replaced by the required `coverage-infra` complete-union gate at the same ≥60% floor. The gate refuses missing/extra/duplicate/stale/failed selection records, incomplete case unions and changed coverage bytes, then merges genuine branch measurements in memory and writes confined JSON/XML. Codecov upload remains nonblocking after this required local threshold passes.
- **Receipt scope:** Ordinary selection records bind infrastructure/scripts/infra tests/CI configuration source bytes. They do not replace full public source custody, installed-wheel, live, platform or release acceptance; missing Root release policy remains blocked.
- **MathJax live viewport:** The manual hardening browser spec runs once on shard 0 of Python 3.14/Linux. Its existing tool provisioning, completed-typesetting checks and failure policy remain unchanged.

For an unpartitioned local check, the existing full `pytest tests/infra_tests/` command remains supported without this explicit plugin. An exact shard invocation requires a fresh owned checkout and uses `-p infrastructure.core.testing.ci_infra_shard_plugin --infra-ci-shard N` with the workflow's marker expression; the slow lane's observer-only form is `-p infrastructure.core.testing.ci_infra_shard_plugin --infra-ci-observer-only slow -m slow`. The selection receipt is local execution state, not a cache or resume authorization.

#### 4b. Regression Tier — claim-binding pins (`test-regression`)

- **Depends on:** `verify-no-mocks`, `timeout-minutes: 20`, ubuntu-only.
- **Sync:** `uv sync --group public-exemplars`.
- **What it runs:** `uv run pytest tests/regression/ -q --no-cov --timeout=120 --junitxml=<fresh job-local report>`, serial (no `-n auto`) — see [`docs/maintenance/regression-testing.md`](../../docs/maintenance/regression-testing.md) for why (exemplars ship colliding top-level `src` packages resolved via per-project aliases + temporary `sys.meta_path` finders whose isolation is collection-order-sensitive).
- **Collection contract:** the ordinary run must exit zero, including successful collection. "Assert regression tier is not empty" then reads that run's fresh JUnit report and requires at least 3 actual case entries with no failures or errors. Missing/malformed reports and empty or undersized suites block. This replaces a second collection-only invocation while keeping the original selector and three-case minimum.

#### 4c. Integration Tier — repository wiring (`test-integration`)

- **Depends on:** `verify-no-mocks`, `timeout-minutes: 20`, ubuntu-only.
- **Sync:** `uv sync --group public-exemplars`.
- **What it runs:** `uv run pytest tests/integration/ -q --no-cov --timeout=120 --junitxml=<fresh job-local report>`, serial.
- **Collection contract:** the same successful-run JUnit census requires at least 3 case entries and no failures or errors. Collection errors retain pytest's nonzero exit; missing/malformed, empty, or undersized reports block. The shell and pipeline suite selector stays unchanged.

#### 5. Project Tests (`test-project`)

- **Sync:** `uv sync --locked --group public-exemplars --group installed-build` — the deterministic dependency union includes DisCoPy, monitoring, scientific, LLM-client, and PPTX dependencies plus the prepared backend for offline genuine-wheel controls. **Hypothesis** comes from the **dev** group (see root `pyproject.toml` `[dependency-groups]` and `default-groups`).
- **Standalone preparation:** the Autoresearch cell separately exports the root `installed-build` group and its own exact nonlocal runtime lock, both with hashes, and installs each into a disposable environment with `uv pip sync --no-config --no-build --require-hashes` before tests. The lockfile `uv sync` above fetches wheels by locked URL and does not record the registry entries that the offline genuine-wheel acceptance (`uv pip sync --offline`) resolves from, so this explicit setup is what fills the cache for it; the root and exemplar locks retain their independent versions.
- **Matrix:** **Per-project split** — the `detect-projects` job runs `scripts/gates/public_capabilities.py --ci-matrix-json`, which validates unique normalized package identities, full-minor Python compatibility, source/test syntax, format declarations, compiled/confined direct hydration, analysis declarations, reason-bearing skips, exact roster membership, and exact matrix parity before emitting the canonical `project × Python` include list. The current source of truth yields every canonical exemplar × Python 3.14/3.15, with the exact cell count derived by the manifest on `ubuntu-latest`; no project or Python literal is duplicated in workflow YAML. Both matrix jobs set `UV_PYTHON` and assert the selected runtime minor so the repository `.python-version` cannot override a matrix cell. Job `timeout-minutes: 135`; its direct Stage-01 invocation owns one 115-minute generic-or-declared project budget, leaving 20 minutes for setup, descendant cleanup, and uploads. The full pipeline's separate 120-minute stage wrapper is not present on this hosted direct path. These limits provide execution capacity; they do not show that a project suite passed or emitted valid evidence.
- Each isolated job enforces the project's **≥ 90%** coverage floor on its `src/` via Stage 01. Isolation also avoids pytest plugin-name collisions across projects.
- **Coverage files:** project-local `.coverage.project` for the generic pytest path or `.coverage` for a declared structured verifier; both are isolated, cleaned before the run, and independently produce the same project-local `coverage_project.json`.
- **Scope:** [`scripts/pipeline/stage_01_test.py`](../../scripts/pipeline/stage_01_test.py) `--project <name> --project-only --include-slow` (one invocation per matrix cell). The workflow uploads the resulting project-local JSON directly; it does not synthesize a separate XML report. Rotating local projects are not part of this public-repo gate; dedicated project jobs own their own toolchains.
- **External render tools:** every lane unconditionally invokes [`setup-acceptance-documents`](../actions/setup-acceptance-documents/action.yml) for exact pinned Pandoc/crossref preparation. EDA selects `native` because its ordinary tests directly require XeLaTeX and embedded JuliaMono faces; other ordinary project cells select `converter`. Infrastructure and all genuine acceptance callers retain the default native package/font preparation. Test selections, coverage floors and required native acceptance remain unchanged; no runtime or cost improvement is established until genuine execution is measured.
- **Codecov upload:** On Python 3.14 / `ubuntu-latest` only; upload failures do not fail CI

#### 6. fep_lean — real Open Gauss + Lake (`fep-lean`)

- **Conditional:** Job is **skipped** unless `projects/fep_lean/lean/lean-toolchain` exists and the `detect` job emits `fep_lean == 'true'`. When fep_lean lives under `projects/working/`, `detect` reports `false` and the job is skipped. Promote with `mv projects/working/fep_lean projects/fep_lean` to activate.
- **Runner:** `ubuntu-latest` / Python 3.14 only; job `timeout-minutes: 60`
- **Depends on:** `verify-no-mocks`
- **Working directory (when present):** `projects/fep_lean` for pytest; `projects/fep_lean/lean` for Lake warm-up
- **Toolchain:** SHA-pinned elan installer (with checksum verification) + pinned
  `lean-toolchain`, `lake build` warm-up
- **Open Gauss:** clone [math-inc/OpenGauss](https://github.com/math-inc/OpenGauss), `./scripts/install.sh --plain --noninteractive --skip-system-packages`, `gauss doctor`
- **Tests:** `uv run pytest tests/ --timeout=1200 --cov=src --cov-fail-under=89` with `COVERAGE_FILE: ../../.coverage.fep_lean`
- **Scaling:** Full catalogue × Lean is expensive; if runtime grows past the job budget, split slow integration tests behind a pytest marker or shard topics in a follow-up workflow.

#### 7. Validate Manuscripts (`validate`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **Steps:**
  1. `infrastructure.validation.cli markdown projects/*/manuscript/` — validates all active project manuscripts
  2. `scripts/docgen/api_reference.py --check` — API reference drift gate
  3. Dynamic project import check — imports the public project source paths from `infrastructure.project.public_scope`

#### 8. Security Scan (`security`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **pip-audit:** blocking; audits the root all-groups/all-extras export and every canonical public-exemplar all-extras export, builds `--ignore-vuln` args from [`.github/pip-audit-ignore.txt`](../pip-audit-ignore.txt), and retries each export up to **3** times with backoff on failure (transient OSV/network issues)
- **bandit:** `bandit -c bandit.yaml -r -ll`, covers `infrastructure/`, `scripts/`, `projects/`; path exclusions are in `bandit.yaml` (`exclude_dirs`, including archive/WIP roots and `.venv` / `site-packages` so local trees are not scanned)

#### 9. Documentation Lint (`docs-lint`)

- **Runner:** `ubuntu-latest` / Python 3.14 / Node 24
- **Depends on:** nothing; the job performs its own checkout and setup alongside `lint`.
- **Timeout:** 15 minutes
- **External tools (real, not mocked):**
  - `mmdc` (mermaid-cli) — pinned in the root `package.json`; run `npm ci`
  - `chrome-headless-shell` — `npx --no-install puppeteer browsers install chrome-headless-shell`, exported via `CHROME_EXECUTABLE_PATH`
- **Linters (thin orchestrator [`scripts/audit/lint_docs.py`](../../scripts/audit/lint_docs.py)):**
  1. **Mermaid** — every fenced \`\`\`mermaid block in `docs/`, `infrastructure/`, `.github/`, `scripts/`, and root `*.md` is rendered with the real `mmdc` binary. Failure exits non-zero.
  2. **Cross-links** — every relative Markdown link must resolve on disk; fenced and inline-code spans are skipped.
  3. **Consistency** — `N Python (sub)packages` claims must match the live count under `infrastructure/`; rotating project names (`fep_lean`, `cogant`, …) must be conditionally framed in long-lived docs.
Skip lists narrow the scan — they do not certify the excluded trees; anything outside the skips still fails the lint job.
  4. **Doc pairs** — permanent-template content folders must carry paired `AGENTS.md` and `README.md`; generated/local paths and rotating projects are excluded.
- **Escape hatch:** append `<!-- noqa: docs-lint -->` to a Markdown line to suppress consistency or broken-link warnings on that line. Negative control: adding a deliberately broken relative link to a tracked doc makes `uv run python scripts/audit/lint_docs.py` exit non-zero — the run fails when any unresolved cross-link is reported.
This skip list bounds what the linter checks: it scans tracked documentation only, and checking skip rules does not prove correctness of excluded generated trees.
- **Scope guarantees:** the linter scans only tracked Markdown outside generated/local paths such as `output/`, `.venv/`, `.claude/`, `projects/archive/`, `projects/working/`, `htmlcov/`, and `node_modules/`; inside those trees it enforces nothing. Known-wrong input: an unlisted build tree such as a fresh `dist/` holding broken links is NOT skipped by these guarantees — the exclusion list is closed, and excluding a new path requires an explicit entry in `infrastructure/validation/docs/scan_scope.py`.
- **Module:** [`infrastructure/validation/docs/`](../../infrastructure/validation/docs/) — `mermaid_lint.py`, `cross_link_lint.py`, `consistency_lint.py`, `doc_pair_lint.py`.

#### 10. Performance Check (`performance`)

- **Runner:** `ubuntu-latest` / Python 3.14
- **Depends on:** nothing (CI-FAST-PERF-1 — the job consumes no upstream artifacts, so no `needs:`; `ci-gate` still requires it). It therefore runs in the first wave instead of after the slowest project cell.
- **Threshold:** each `infrastructure.core` or public project `src` cold import from `infrastructure.project.public_scope` must complete in ≤ 5 seconds
- **Per-module timing** and the roster-dependent total are reported to stdout for trend analysis

### Quality Gates

| Gate | Threshold | Enforced by |
|---|---|---|
| Ruff linting | zero violations | `lint` job |
| Ruff formatting | zero diffs | `lint` job |
| mypy strict gate | zero errors across the generated public source scope | `lint` job |
| Mock-framework lexical gate | zero prohibited imports/calls | `verify-no-mocks` job |
| Public capability parity | exact roster/matrix; compatible Python floors; valid package/render/hydration/analysis declarations | `detect-projects` + unified `health` |
| Infrastructure coverage | ≥ 60% | `coverage-infra` complete-union job |
| Per-project coverage (standalone) | ≥ 90% | each project's own pytest gate |
| Combined-union public-project coverage | ≥ 75% | `test-project` job (`DEFAULT_FAIL_UNDER`) |
| fep_lean coverage | ≥ 89% | `fep-lean` job (skipped if `projects/fep_lean/lean/lean-toolchain` absent) |
| pip-audit | no unignored vulnerabilities | `security` job |
| Bandit MEDIUM+ (`bandit.yaml`) | zero findings | `security` job |
| Import time | ≤ 5 seconds total | `performance` job |

---

## Stale Workflow (`stale.yml`)

Runs daily at 01:00 UTC using `actions/stale@v10.3.0`.

| Item | Stale after | Closed after |
|---|---|---|
| Issues | 60 days inactive | + 14 days |
| Pull Requests | 30 days inactive | + 14 days |

**Exempt labels:** `pinned`, `security`, `in-progress`, `blocked`, `do-not-close`

---

## Release Workflow (`release.yml`)

Triggers only on `workflow_dispatch` with an explicit existing annotated tag.
The dispatch can use the tag or the reviewed workflow on `main` with
`expected_tag_commit`. The release always checks out the fully qualified tag
ref and checks its commit before running source code. Dispatches serialize by
tag and never cancel in-flight publication. Pushing a tag starts neither the
release workflow nor its acceptance checks.

1. Resolves the requested tag before checkout, initializes its pinned submodules, and proves `HEAD` equals the dereferenced tag commit
2. Prepares supported interpreters, the locked release environment and identical acceptance fixture inputs; audits pristine published exemplars before the installed handoff
3. For 5.3.0, requires a successful `sdk-v1` run for the exact `main` commit, the `sdk-release-acceptance-<run>-<attempt>` artifact ID and the SHA-256 of `output/readiness/sdk-release/receipt.json`. Verify the repository, commit, original attempt, complete SDK evidence and exact tested wheel
4. Runs the tagged-SHA no-mocks and bounded pipeline-smoke gates, root release contract and fail-closed public capability manifest
5. Reuses the installed matrix verified in step 3. Preparation, an import smoke test or a partial matrix cannot establish SDK acceptance
6. Builds the final source distribution and admits its exact final bytes alongside the wheel already accepted by the installed matrix; the pristine published audit has already passed before derived execution
7. Selects `docs/releases/<tag>.md` for the actual tag, with maintained notes listed in the [release-note index](../../docs/releases/README.md), and adds accepted-commit, hosted-run and receipt-hash bindings
8. Refuses existing releases before preparation and again before draft creation. Checks the remote annotated tag, seals an attempt-bound artifact of the four admitted assets and exact notes, then creates one draft and records its ID
9. Uploads the four admitted assets to the new draft ID and independently downloads them by asset ID for byte verification before publication
10. Rechecks the annotated ref, draft ID and uploaded asset inventory before publishing. This transition may trigger public Zenodo archival and requires the applicable publication consent
11. Retrieves the public release and its four assets without credentials, and verifies the original admitted hashes again. Tags containing `-rc`, `-beta` or `-alpha` are pre-releases. Refer to the [release procedure](../../docs/maintenance/release-boundary.md) for an interrupted attempt

The [acceptance workflow](platform-required-acceptance.yml) shares
`common-original` between `sdk-v1` and `full`. The default `full` profile
additionally requires all four Root host/minor combinations, auxiliary
observations and the native matrix. Preserve its original evidence and strict
independent collector. Only full qualification can establish those claims.
Follow the [release procedure](../../docs/maintenance/release-boundary.md)
for the SDK's exact CI, publication, package and transfer requirements.

The pinned [checkout action](https://raw.githubusercontent.com/actions/checkout/3d3c42e5aac5ba805825da76410c181273ba90b1/action.yml) uses the Node 24 JavaScript action runtime.
Release publication uses the GitHub CLI rather than a JavaScript release action.
The JavaScript action runtime is independent of the Node 24 document toolchain selected by
[`setup-docs-lint`](../actions/setup-docs-lint/action.yml).
GitHub-hosted runners satisfy the documented runtime requirement; self-hosted
runners must be Actions runner `v2.327.1` or newer.

## Dependabot Automerge Workflow (`dependabot-automerge.yml`)

Triggers on `pull_request_target` (opened, reopened, synchronize, ready_for_review) and on `workflow_run` completion of `CI` — but only acts on `github.actor == 'dependabot[bot]'` PRs.

1. `qualify` reads update metadata via `dependabot/fetch-metadata@v3.1.0` and applies the `automerge:dependabot-minor-patch` label only for `semver-minor`/`semver-patch` updates in a declared ecosystem (`github_actions`, `pip`); anything else has the label removed
2. `merge` squash-merges the PR after a successful `CI` run for its current head commit, requiring an open non-draft PR into `main`, a CLEAN merge state, and the same head SHA (`--match-head-commit` makes that binding atomic)
3. Never checks out or executes PR HEAD code — only reads metadata and calls the GitHub API — so the elevated triggers do not expose secrets to untrusted code
4. GitHub's native auto-merge is not used: `allow_auto_merge` is `false` on this repository, so `gh pr merge --auto` failed with `Auto merge is not allowed for this repository (enablePullRequestAutoMerge)` (run 40627322822). Ineligible or still-blocked PRs are recorded as skips, not failures

---

## Rebind Workflow (`rebind.yml`)

Dispatch-only for now (`workflow_dispatch`, `dry_run` default `true`). It exists
because a rendered-provenance receipt binds the tracked implementation under
`infrastructure/` and `scripts/` plus its exemplar's source and config closure: a
merged lock bump or infrastructure edit invalidates all 25 receipts without
moving a rendered byte, so a tree verified green at the pull-request head is red
on `main` after the merge.

1. `actions/checkout` initializes the `kmyth` submodule before any measurement. The stage fingerprint of every receipt contains 125 records under `infrastructure/steganography/kmyth`, so a rebind measured without the submodule stamps a digest that CI rejects later
2. The decision step mirrors `infrastructure/validation/rendered_snapshot/_records.py`: root `.gitignore`/`.python-version`/`pyproject.toml`/`uv.lock`, every tracked path under `infrastructure/` and `scripts/`, and every tracked exemplar path except `output/` and the snapshot-excluded documentation names. For a pushed range everything else skips, and both the log and the run summary state the reason — there is no `paths:` filter, so a skip is always reported rather than silent. A manual dispatch always acts and reports what the tip touched
3. It refuses to rebind anything but the tip of `origin/main`, and pins `SOURCE_DATE_EPOCH` to the committer timestamp of the commit being rebound, never the runner's clock
4. The rebind is the last step that writes: `refresh_rendered_provenance.py --all-public --rebind --jobs 4` restamps receipts without re-rendering
5. Both gates then run on the **committed** tree, with a clean index: `scripts/audit/check_publication_outputs.py --all-public --strict --jobs 4` must report `blocking=0, review_required=0`, and `publication-audit --all-public --strict --rendered` must pass. Nothing has been pushed at that point, and a failure fails the job; there is no retry and no override
6. The commit is confined to `projects/templates/*/output/reports/*.json`, so the rebind's own push matches no trigger path — structural termination, no `[skip ci]`. Anything else is refused, not committed
7. The push (only when `dry_run` is false) refuses a verification that did not succeed and refuses when `main` advanced during the rebind — no force push, no retry
8. The always-run summary prints the trigger and dry-run state, the rebind target tree, any rebind commit and its tree, the `kmyth` submodule SHA, the decision with its reason, and each step outcome
9. A tolerant informational step prints the measured `stage` and `config` digests beside the ones the receipt records, for `templates/template_code_project`: a green gate cannot show which digest the receipts were stamped with, so a checkout shape that differs from a developer's would otherwise surface as a later rejection by everyone else instead of in the run itself

**Why dispatch-only.** `main` requires the `CI Gate` check with
`enforce_admins: true` and no bypass actors, and required status checks must have
a successful, skipped or neutral status before any change reaches a protected
branch; a commit created inside the runner has no status yet, so a direct push of
it is refused no matter how thoroughly the job has verified it. The automatic
trigger lands only once the owner provisions a credential that may bypass the
check — a branch-protection bypass for the pushing identity, or a fine-grained
token in a secret — by adding `push: branches: [main]` to the `on:` block; the
pushed-range classification is already written and tested for that trigger. Until
then a rebind is a dispatch, and an exact-SHA `CI Gate` for a rebind commit comes
from dispatching `ci.yml` for it, because a push made with the repository's own
`GITHUB_TOKEN` starts no new workflow run.

---

## Local CI Simulation

```bash
# Reproduce lint locally
uv sync
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff format --check
uv run python -m infrastructure.project.public_scope source-paths | xargs uv run mypy

# Reproduce infrastructure tests locally
COVERAGE_FILE=.coverage.infra uv run pytest tests/infra_tests/ \
  --cov=infrastructure \
  --cov-fail-under=60 \
  -m "not requires_ollama"

# Reproduce project tests locally (matrix job ignores fep_lean). The root
# default groups include the deterministic public-exemplar dependency union.
uv sync
COVERAGE_FILE=.coverage.project uv run python scripts/pipeline/stage_01_test.py --project-only --all-projects --public-projects --non-strict --include-slow
uv run coverage xml -o coverage-project.xml

# fep_lean only — requires gauss, lake, lean on PATH (see that project's tests/AGENTS.md when present)
(cd projects/fep_lean && COVERAGE_FILE=../../.coverage.fep_lean uv run pytest tests/ \
  --timeout=900 \
  --cov=src \
  --cov-fail-under=89 \
  -m "not requires_ollama")

# Reproduce security scan locally (mirror CI — build ignores from file)
IGNORE_ARGS=()
while IFS= read -r raw || [ -n "$raw" ]; do
  [[ "$raw" =~ ^[[:space:]]*# ]] && continue
  line="${raw%%#*}"
  line="$(echo "$line" | xargs)"
  [ -z "$line" ] && continue
  IGNORE_ARGS+=(--ignore-vuln "$line")
done < .github/pip-audit-ignore.txt
AUDIT_DIR="$(mktemp -d /tmp/template-public-audit.XXXXXX)"
uv export --all-groups --all-extras --frozen --no-hashes \
  --no-emit-project --output-file "$AUDIT_DIR/root.txt"
uv run pip-audit --requirement "$AUDIT_DIR/root.txt" \
  --no-deps --disable-pip "${IGNORE_ARGS[@]}"
for project in $(uv run python -m infrastructure.project.public_scope project-names); do
  slug="${project//\//-}"
  uv export --project "projects/$project" --all-extras --frozen --no-hashes \
    --no-emit-project --output-file "$AUDIT_DIR/${slug}.txt"
  uv run pip-audit --requirement "$AUDIT_DIR/${slug}.txt" \
    --no-deps --disable-pip "${IGNORE_ARGS[@]}"
done
uv run bandit -c bandit.yaml -r -ll infrastructure/ scripts/ projects/
```

---

## Troubleshooting

### Linting failures
```bash
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check --fix
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff format
```

### Test failures
```bash
# Infrastructure
uv run pytest tests/infra_tests/ -v --tb=long -s

# Project tests — prefer the orchestrator (runs one pytest per project; avoids conftest/package collisions):
uv run python scripts/pipeline/stage_01_test.py --project template_code_project

# Advanced / blanket globs — running **all** `projects/*/tests/` in **one** pytest process can fail when multiple projects ship `tests/conftest` packages with identical names; use per-project directories instead.

uv run pytest projects/*/tests/ -v --tb=long -s

# Single test
uv run pytest tests/infra_tests/test_foo.py::TestClass::test_method -s --pdb
```

### Coverage below threshold
```bash
# Infrastructure report
COVERAGE_FILE=.coverage.infra uv run pytest tests/infra_tests/ \
  --cov=infrastructure --cov-report=html
open htmlcov/index.html

# Project report — replace SRC_PATH with `projects/<name>/src` from _generated/active_projects.md when benchmarking coverage manually:
COVERAGE_FILE=.coverage.project uv run pytest projects/templates/template_code_project/tests/ \
  --cov=projects/templates/template_code_project/src --cov-report=html
open htmlcov/index.html
```

### Performance check slow
```bash
# Profile imports
uv run python -c "
import cProfile, pstats, io
pr = cProfile.Profile()
pr.enable()
import infrastructure.core
pr.disable()
s = io.StringIO()
ps = pstats.Stats(pr, stream=s).sort_stats('cumulative')
ps.print_stats(20)
print(s.getvalue())
"
```

---

## See Also

- [`../GITHUB.md`](../GITHUB.md) — `.github/` human guide (workflows, Dependabot, templates)
- [`../AGENTS.md`](../AGENTS.md) — GitHub integration overview
- [`../../AGENTS.md`](../../AGENTS.md) — Root system overview and pipeline stages
- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [uv Documentation](https://docs.astral.sh/uv/)
- [Codecov Documentation](https://docs.codecov.com/)

The infrastructure partition changes execution placement only. The required `coverage-infra` job consumes every 3.14/Linux shard, validates their complete disjoint case union and source/data identities, and enforces the unchanged 60% floor. The existing `ci-gate` complete-job policy includes this job; an unsuccessful or skipped merge prevents optional exhaustive hardening acceptance. Root 4 release evidence remains separately required.

The complete collected parameters in the three PDFium runtime, PDFium use-time
and Source-wheel guard modules are balanced over those same four shards.
Ordinary modules keep their stable file assignment. Every original control and
per-case audit remains required; independent mutable Source/installations and
the existing clocks are not replaced by shared results or larger deadlines.
See the [execution details](../../docs/development/ci.md).

The manual `public-matrix-receipt` job uses one outer project worker. This
preserves its complete 25-project roster, current marker selection, serial inner
execution, per-test clocks and coverage floors while avoiding contention between
scientific experiment fixtures that commit real SQLite observations. The
120-minute job budget is unchanged; no seed, trial, sample or scientific result
is substituted to fit it.

The `full` profile's auxiliary execution uses a complete project matrix and
one separate Root checks cell. Each serial cell retains its 1,800-second
operation deadline; four hosted cells may run concurrently. This changes
aggregate scheduling allowance from the former global operation. The full
profile's installed reader authenticates every original producer job,
attempt, artifact digest and confined graph; no successful subset qualifies.

## Paper frontmatter compiler contracts

`test_paper_frontmatter_native.py` and
`test_paper_frontmatter_reconstruction_native.py` run as complete required
`test-contract` modules with the converter, XeLaTeX and PDF readers prepared.
Their three real compiler cases retain their original assertions; pure admission
and reconstruction cases remain in the original smoke modules. Supplemental
frontmatter ownership adds both kinds of consumer without removing conventional
or package-fallback tests. Missing compiler providers fail these contracts.


`root-policy-census.yml` is manual collection/review only. Its four Linux/Darwin
3.14/3.15 targets admit the exact dispatch SHA. Preparation and collection check
out `github.sha` directly; `source_sha` is only an equality assertion, never a
selector for code executed against the dispatch ref's caches. They retain the
Root-original locked groups and pinned fixture/document/browser/model preparation
chain. Model readiness inference remains preparation, not an executed Root
test or unpaid-capability producer. Linux keeps the existing unprivileged
execution profile; owned-daemon cleanup and bounded export run after collection.
Both original CLI streams/exit and all census/ledger bindings are retained with
hidden files for thirty days. Optional author mode creates only a canonical
Linux 3.14 draft from an exhaustive reviewed committed template; the other three
targets collect again and refuse any template/member/fixture drift. It cannot
install policy, push, tag, publish or satisfy required runtime acceptance.
One shared 300-minute Ubuntu preparation job transports the genuine complete
Nix store only within the same Source/run/attempt/client. Linux consumers keep
root ownership, original trust metadata and unconditional source/body/signature
verification. Each of the four policy jobs still has its original 75-minute
outer and 660-second collection clock. A snapshot is preparation DATA, not
classified runtime acceptance or permission to replay an immutable original.


## Manual tagged PDF tool probe

[`root-tagged-pdf-probe.yml`](root-tagged-pdf-probe.yml) probes the unchanged
`tests/infra_tests/rendering/test_figure_alt_real_pandoc.py::test_registry_alt_reaches_real_tagged_pdf_structure_tree`
on Linux/macOS with both supported Python minors. `source_sha` must equal
`GITHUB_SHA`, and both checkout and imported/installed Root SDK identity are
checked before the actual test. Preparation uses the current locked Root groups
and `setup-acceptance-documents` without changing TeX versions or preparing a
model/provider producer. Linux retains the existing execution-user boundary.

The original argv, binary stdout/stderr, actual exit and JUnit are diagnostic
inputs, not substituted test results. Require exactly one completed testcase
and zero JUnit failures/errors/skips; the test's unsupported-tool skip is a
failed probe. An always-run bounded export retains the test diagnostics and
selected case files (at most 64 regular TeX/log/PDF/aux/PNG/JSON files, 4 MiB each,
16 MiB total) separately from original wrapper streams/exit. Hidden files are
included in each narrow artifact. No policy, full Root/native or release
acceptance follows from this one-family capability check. Preserve the frozen
census and ARL preflight protocols when changing this separate workflow.

## Mandatory manual-probe and census guards

The tagged-PDF probe and policy-census workflows test each required dispatch,
review-mode and final outcome predicate as a separate shell command with an
explicit failure exit. This also avoids reliance on version-specific errexit
handling of compound double-bracket tests. Do not join
mandatory assertions with an AND list followed by another command: Bash
`set -e` permits its first predicate to fail, and a later summary can hide the
failed outcome. Continue-on-error retains diagnostics; the final guard must
propagate the original failed outcome after export.

The probe retains the native setup action's actual document-tool provenance
alongside the wrapper exit and streams. A green Actions conclusion alone cannot
qualify the tool: require the original wrapper exit zero, the exact unchanged
test's one-case JUnit result with zero skips/errors/failures, and its passed
probe record. Compiler logs and PDFs remain original bounded diagnostics.


The `full` profile's native reader selects `--native-cell-union`
from the checked-out workflow. Every Source-declared
cell must complete its genuine installed Original and upload its distinct
native index and shards. Cell-qualified paths preserve the original evidence
and transport receipts. The fresh reader consumes them under one Source and
clock. `NATIVE_SHARDING_CELLS=true` selects the matrix producer. The legacy
whole-roster job can still collect diagnostics when sharding is disabled.
The complete job requires successful matrix production before setup.
A cell or transport DATA alone cannot establish whole-roster or release
acceptance. Successful native-cell artifacts request 30 days of retention.
Retainers check each actual expiry at retrieval time.

## Formal process-consumer qualification

`formal-process-probe.yml` admits exact-source scoped branch pushes or explicit
manual dispatch, on Darwin3.14/3.15. Prepare the own locked `dev` and
`formal-tools` extras, not a nonexistent `dev` dependency group or an unqualified
SDK fallback. Execute only the two declared existing process consumers with the
original one-second operation and120-second pytest case clocks. Require the
original exit0, exactly two JUnit cases with zero failures/errors/skips, actual
source/interpreter/package origin and retained original streams/probe record.

Independent run-ID concurrency never cancels another run; tag pushes do not
trigger this diagnostic. Original records may establish Formal ISC130 only with
genuine corresponding Linux evidence and unchanged consumer Source. They do not
establish complete project coverage, the90% release-profile floor, Root/native
or release acceptance. Preserve local execution-policy refusals; use the genuine
hosted platform rather than an alternate process-query API to bypass them.
