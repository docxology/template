## Fast functional CI

`ci.yml` runs on main pushes, pull requests and manual dispatch. It uses Linux
and Python 3.14: lint/types and public data/security guards, complementary pipeline smoke
shards and required selected full-module contract jobs, standalone wheel builds and focused behavioral tests,
and the required `CI Gate`. `.github/project-smoke.json` names the actual tests;
the smoke runner refuses missing projects, empty selections and escaping paths.
These are functional checks, with no full-suite coverage or native acceptance claim.

Main/manual runs select every public project. Exact project-only PRs include
transitive consumers; shared, unknown or ambiguous changes select the full roster.
Infrastructure includes changed tests and declared Source owners without dropping
the baseline union. `CI Gate` requires both test lanes and checks their original
pytest selection/outcome receipts for an exact disjoint union. JUnit is diagnostic.
Routine automatic jobs contain at most twelve complete modules, with dedicated
jobs for selected process measurement, run-matrix and Root acceptance modules. At most sixteen
routine jobs run concurrently; the 540-second job-body clock is unchanged.
Ordinary functional infrastructure shares one Source/run/attempt-bound Linux
preparation artifact after the cheap gates; producer and consumer refusals remain
blocking. Protocol and budget details belong to the
[canonical CI guide](../docs/development/ci.md).
Changed-contract lanes also run eight at a time (`max-parallel: 8`): over the 27
measured modules the longest-path schedule is 2626s at 3 lanes, 1337s at 6, and
1031s at 8, where the slowest module sets the floor. Native document contract
jobs reserve 165 minutes for the cold setup and module. Other contract jobs
retain 120 minutes.
Guide-only pull requests enumerate the complete documentation test-module
roster, keeping heavy documentation contracts in their prepared jobs. Only the
exemplar matrix skips, and `CI Gate` requires that exact declared outcome. Main
and manual runs retain the full selection. Runtime text and artwork do not
qualify as guide-only changes. Each module runs serially; concurrency comes from
independent jobs with original collection and outcome receipts.
The existing bounded execution boundary cleans up owned descendants and retains
the original OS/effective exits in a diagnostic that grants no acceptance.
Full contract jobs explicitly clear marker and keyword filters, refuse any
deselection, and use the established 120-second infrastructure pytest default;
explicit family/module markers and original operation deadlines retain authority.
The CLI setting does not alter timeout defaults in nested producer environments.
The installed-SDK native-loader correctness module uses a converter-prepared
full contract lane, not a 540-second smoke shard. Its complete module selection,
1,200-second original operation and 1,800-second pytest ceiling remain unchanged.
Its cold SDK dependencies come from the hash-required Root lock and are warmed
before the offline body; the same preparation precedes Linux Root originals.
The glibc family remains mandatory on both Linux Python minors, with explicit
compiler/build prerequisites, rather than becoming a passing Darwin skip.
`platform-native-preflight.yml` adds an incomplete cold installed diagnostic;
it prepares only the selected exemplar and its declared local providers, then
uses the production Original/Current admissions without a duplicate all-project
prelude. Its bounded result never qualifies full release acceptance.

The former cross-version/full-suite matrix remains in `hardening.yml`, invoked
manually. `platform-required-acceptance.yml` is also manual-only; its original
custody requirements remain mandatory for formal release acceptance. Further
hardening choices and the local commands are in [`docs/development/ci.md`](../docs/development/ci.md).

Required Linux auxiliary qualification uses the Source-derived project matrix.
Each complete public project and the separate Root checks own one serial
`--matrix-cell` operation with `--auxiliary-workers 1` and 1,800 seconds.
This versioned partition changes aggregate scheduling and compute allowance;
it never qualifies an earlier failed global invocation. Root preparation/admission stay
serial, with one complete gate at a time per project. The gates within each
cell share its original deadline. Fresh installed candidate and release readers
live-authenticate every exact producer job, artifact and attempt and require the
complete disjoint gate union. Passing auxiliary observations require verified
guardian cleanup; deadline refusals retain absent child IDs and exit codes.
Cleanup admission also requires a successful final token census: an observation
error cannot stand in for verified absence.

Functional infrastructure smoke and selected contract jobs, complete Linux Root
observations, and Linux auxiliary acceptance prepare a fresh unprivileged
execution account before custody. The strict census keeps its global process
view and same-owner rule. Setup detaches shared cache hardlinks before scoped
ownership changes and forwards only declared runtime inputs. Original commands
retain their arguments and exit status; an always-run export copies readiness
bytes for the runner's artifact reader without changing captured permissions.
Source-declared disposable pytest scratch is excluded from that transport;
the exclusion record grants no observation or receipt authority.
Prepared model services keep their original runner-owned cleanup. Hosted checks
must verify the profile; setup and local tests alone establish no Linux or release
acceptance.

# GitHub Integration

## Overview

The `.github/` directory contains GitHub-specific configuration and automation for the Research Project Template. This includes continuous integration workflows, issue templates, PR templates, and other GitHub integrations that ensure code quality and collaborative development.

**Human entry point:** [GITHUB.md](GITHUB.md) — GitHub overview, doc map, and [Agent & automation entry point](GITHUB.md#agent--automation-entry-point). **This file (`AGENTS.md`):** job names, paths, and thresholds for automation and agents.

## Publication

**Title**: *A template/ approach to Reproducible Generative Research: Architecture and Ergonomics from Configuration through Publication*
**DOI**: [10.5281/zenodo.19139090](https://doi.org/10.5281/zenodo.19139090)
**Record**: [zenodo.org/records/19139090](https://zenodo.org/records/19139090)
**License**: Apache 2.0

Public exemplar GitHub/Zenodo records are generated into [`.github/GITHUB.md`](GITHUB.md#published-exemplars--pipeline-productivity-advanced-provenance-and-autopoiesis) from [`../docs/_generated/publication_records.md`](../docs/_generated/publication_records.md). Refresh them with:

```bash
uv run python scripts/docgen/publication_records.py --refresh-external
```

## Directory Structure

```mermaid
flowchart TB
    GH[.github/]
    GH --> META[AGENTS.md · GITHUB.md]
    GH --> DEP[dependabot.yml<br/>Automated dependency updates]
    GH --> PRT[PULL_REQUEST_TEMPLATE.md]
    GH --> ITPL[ISSUE_TEMPLATE]
    GH --> WF[workflows]

    ITPL --> ITPL_DOCS[AGENTS.md · README.md]
    ITPL --> ITPL_F[config.yml · bug_report.md ·<br/>feature_request.md · documentation.md]

    WF --> WF_DOCS[AGENTS.md · README.md]
    WF --> WF_FAST[ci.yml<br/>Linux/Python 3.14 functional checks · CI Gate]
    WF --> WF_CI[hardening.yml<br/>20 jobs — 2 conditional via detect outputs — fep-lean, setup-hook-windows-smoke — manual-only lanes — public-matrix-receipt, test-infra-slow — 1 aggregation gate — ci-gate]
    WF --> WF_STALE[stale.yml<br/>Auto-label/close stale issues/PRs]
    WF --> WF_REL[release.yml<br/>Exact-tag release handoff]
    WF --> WF_REQUIRED[platform-required-acceptance.yml<br/>Original observations + strict candidate collector]
    WF --> WF_DA[dependabot-automerge.yml<br/>Auto-merge safe Dependabot PRs]
    WF --> WF_RB[rebind.yml<br/>Post-merge rendered-receipt rebind on main]

    classDef d fill:#0f172a,stroke:#0f172a,color:#fff
    classDef pkg fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef f fill:#0f766e,stroke:#0f172a,color:#fff
    class GH d
    class ITPL,WF pkg
    class META,DEP,PRT,ITPL_F,WF_DOCS,WF_FAST,WF_CI,WF_STALE,WF_REL,WF_REQUIRED,WF_RB f
```

## Continuous Integration (CI/CD)

### Infrastructure coverage

The separate [infrastructure coverage workflow](workflows/infrastructure-coverage.yml)
measures one reviewed tree. Follow the [workflow guide](workflows/README.md#infrastructure-coverage)
for owner dispatch, the head-specific PR body edit and required evidence.
Keep CI and manual hardening independent.

### Optional exhaustive hardening (`workflows/hardening.yml`)

**Triggers:** manual **`workflow_dispatch`** only.
**Concurrency:** Each manual hardening run retains its unique run group so later commits or dispatches cannot cancel exact-commit verification.

**Pipeline jobs** (job ids in `hardening.yml`; display names differ — use `name:` for branch protection):

**20 jobs total; 2 depend on optional-project presence (fep-lean, setup-hook-windows-smoke), gated by the `detect` job's outputs
(`needs.detect.outputs.*`) — NOT a job-level `hashFiles()` (that is invalid
in a job `if:` and rejects the whole workflow at parse). 2 further jobs
(`public-matrix-receipt`, `test-infra-slow`) run only on the manual dispatch.**

| # | Job id | Display name (representative) | Depends on | Python | Runner |
| --- | --- | --- | --- | --- | --- |
| 1 | `detect` | Detect optional projects | — | — | ubuntu (always) |
| 2 | `detect-projects` | Detect public capability matrix | — | manifest-owned 3.14 + 3.15 | ubuntu (always) |
| 3 | `actionlint` | Actionlint | — | — | ubuntu (always) |
| 4 | `lint` | Lint & Type Check | — | 3.14 | ubuntu |
| 5 | `health` | Static Health Report | — | 3.14 | ubuntu |
| 6 | `verify-no-mocks` | Verify No Mocks Policy | — (parallel with `lint`) | 3.14 | ubuntu |
| 7 | `setup-hook-windows-smoke` | Setup hook (Windows smoke) | verify-no-mocks, detect | 3.14 | windows · runs iff `needs.detect.outputs.setup_hook == 'true'` |
| 8 | `test-infra` | Infra Tests (matrix) | verify-no-mocks, detect-projects | 3.14/3.15 | ubuntu (×3.14/3.15) + macOS (3.15 only) — four complete shards per pair, source-derived cells per manual run; dynamic `infra_matrix` output from `detect-projects` |
| 9 | `test-regression` | Regression Tier (claim-binding pins) | verify-no-mocks | 3.14 | ubuntu |
| 10 | `test-project` | Project Tests (per-project matrix) | verify-no-mocks, detect-projects | capability-manifest versions | ubuntu only — exact project/Python include matrix from `public_capabilities.py` |
| 11 | `fep-lean` | fep_lean (gauss + lake) | verify-no-mocks, detect | 3.14 | ubuntu · runs iff `needs.detect.outputs.fep_lean == 'true'` |
| 12 | `validate` | Validate Manuscripts | — | 3.14 | ubuntu |
| 13 | `security` | Security Scan | — | 3.14 | ubuntu |
| 14 | `docs-lint` | Documentation Lint | — | 3.14 | ubuntu |
| 15 | `performance` | Performance Check | — (no `needs:`; CI-FAST-PERF-1) | 3.14 | ubuntu |
| 16 | `public-matrix-receipt` | Public Matrix Receipt (receipt-bearing full matrix) | — | 3.14 | ubuntu · manual only |
| 17 | `test-infra-slow` | Infra Slow Lane (`pytest.mark.slow`) | verify-no-mocks | 3.14 | ubuntu · manual only — exercises the slow-marked suite PR lanes deselect |
| 18 | `test-integration` | Integration Tier (run.sh + pipeline CLI) | verify-no-mocks | 3.14 | ubuntu — runs the registered `tests/integration/` suite on manual full-suite runs |
| 19 | `coverage-infra` | Infrastructure Union Coverage | test-infra | 3.14 | ubuntu · validates all four transferred selections/data hashes and requires ≥60% union coverage |
| 20 | `ci-gate` | Hardening Gate | all 19 upstream jobs (`if: always()`) | — | ubuntu · aggregation — fails if any upstream job failed or was cancelled; skipped counts as intentional |

**Lint job** also runs `uv run python -m infrastructure.skills check-all-exports` (MED5 `__all__` gate), `scripts/audit/check_tracked_generated_artifacts.py` (rejects generated outputs and local `.codegraph/` indexes), **`scripts/audit/check_template_drift.py --strict`** (exemplar doc/script drift against Layer-1 contracts), and **`scripts/audit/check_tracked_all.py`** — the **confidentiality guard** that fails CI if any path outside the public allowlists for `projects/`, `fonds/`, `rules/`, or `tools/` is git-tracked (this is a public repo; confidential/rotating resources are local-only). **`validate`** runs manuscript markdown validation (one dir per invocation, looped over `projects/*/manuscript/`), `scripts/docgen/api_reference.py --check`, and imports each `projects.{name}.src`. **`security`** runs blocking **`pip-audit`** (IDs from [`.github/pip-audit-ignore.txt`](pip-audit-ignore.txt), up to 3 retries on failure) and **`bandit -c bandit.yaml -r -ll`** over `infrastructure/`, `scripts/`, and `projects/`. Path exclusions (`projects/working/`, `projects/ongoing/`, `projects/published/`, `projects/archive/`, `projects/other/`, plus `.venv`, `site-packages`, `.lake`, the vendored `infrastructure/steganography/kmyth` submodule, and named rotating research projects such as `projects/BeeStack` — **not** the rendered `projects/active/` mirror) live in [`bandit.yaml`](../bandit.yaml) (`exclude_dirs`).

**Display name (branch protection):** the optional fep_lean job is reported as **`fep_lean (gauss + lake)`** (`hardening.yml` `name:` on job id `fep-lean`). It runs only when the `detect` job sets `fep_lean == 'true'` (`if: needs.detect.outputs.fep_lean == 'true'`) — a job-level `hashFiles()` is **invalid** in a job `if:` and would reject the whole workflow at parse, which is why the `detect` job exists. When fep_lean lives under `projects/working/`, `detect` reports `false` and the job is skipped. Promote with `mv projects/working/fep_lean projects/active/fep_lean` to activate CI. **Branch protection must NOT mark the two conditional jobs (`fep-lean`, `setup-hook-windows-smoke`) as required** — they are skipped (not failed) when their project is absent, so requiring them would wedge every PR.

Infrastructure and project coverage are uploaded to **Codecov** only from their
Python 3.14 / `ubuntu-latest` cells; upload failures do not fail CI.

The `verify-no-mocks` job runs [`scripts/audit/verify_no_mocks.py`](../scripts/audit/verify_no_mocks.py) at the repository root (not under `.github/`).

### Stale Workflow (`workflows/stale.yml`)

Runs daily. Issues → stale after 60 days, closed after 14 more. PRs → stale after 30 days, closed after 14 more. Exempt labels: `pinned`, `security`, `in-progress`, `blocked`, `do-not-close`.

### Release Workflow (`workflows/release.yml`)

Manual dispatch requires an existing version tag, the successful same-repository
Required acceptance run ID, its exact artifact ID, and the aggregate receipt
SHA-256. The workflow checks out the requested tag and proves `HEAD` matches its
dereferenced commit. It prepares the locked public-exemplar and installed-build
environment, audits all pristine public outputs, and verifies hosted provenance.

An independently installed reader revalidates the complete candidate, including
the original Python 3.14/3.15 installed matrix, from the authenticated artifact.
The bounded pipeline-smoke lane, no-mocks gate, root version contract, capability
manifest, exact wheel/source-distribution admission, and byte recheck remain
blocking. Every release follows this one path.

[`platform-required-acceptance.yml`](workflows/platform-required-acceptance.yml)
collects four supported Root host/minor units, common and native observations,
and uploads only a passed complete exact-source bundle. Ordinary CI artifacts
cannot authorize publication. Release metadata and notes must be frozen before
that acceptance run; preparing those files does not establish publication.

The workflow binds the accepted source to the remote annotated tag and
refuses existing releases before preparing assets and again before draft
creation. It retains an attempt-bound artifact with the four admitted files,
authored notes and exact source and handoff digests. It uploads by the new
draft's numeric ID, verifies the four retrieved draft assets by asset ID
and verifies the public downloads without credentials. The run summary
records publication, recovery artifact ID and digest, and public verification.
See the [release procedure](../docs/maintenance/release-boundary.md).

### Dependabot Automerge Workflow (`workflows/dependabot-automerge.yml`)

Two guarded jobs. `qualify` runs on `pull_request_target` for Dependabot PRs only
(`github.actor == 'dependabot[bot]'`): it reads `dependabot/fetch-metadata` and
applies the `automerge:dependabot-minor-patch` label only for `semver-minor` and
`semver-patch` updates from the ecosystems declared in `dependabot.yml`
(`github_actions`, `pip`), removing it otherwise. `merge` runs on
`workflow_run` completion of `CI` and squash-merges the PR only when that run
succeeded for the PR's current head commit, the label is present, the head branch
is in this repository, the PR is an open non-draft PR into `main`, and the merge
state is CLEAN; `--match-head-commit` makes the head binding atomic with the
merge. Otherwise it records a skip instead of failing.

GitHub's native auto-merge is **not** used: `allow_auto_merge` is `false` on this
repository, so `gh pr merge --auto` failed with
`Auto merge is not allowed for this repository (enablePullRequestAutoMerge)`
(run 40627322822, PR #162) and blocked every otherwise-green bump. Major bumps are
left for human review. Neither job checks out or executes PR HEAD code — they read
update metadata and call the GitHub API — so the elevated trigger exposes no
secrets to untrusted code.

### Rebind Workflow (`workflows/rebind.yml`)

Dispatch-only for now (`workflow_dispatch`, `dry_run` default `true`), acting on
the receipt-affecting surface that can move a fingerprint: root
`.gitignore`/`.python-version`/`pyproject.toml`/`uv.lock`, anything tracked under
`infrastructure/` or `scripts/`, or any tracked exemplar path outside `output/`
and the snapshot-excluded documentation names. For a pushed range a non-matching
push skips and states why in the run summary, so no `paths:` filter can hide a
run; a manual dispatch always acts. It initializes the `kmyth` submodule before
measuring, refuses to rebind anything but the tip of `origin/main`, pins
`SOURCE_DATE_EPOCH` to the committer timestamp of the commit being rebound,
restamps receipts with
`refresh_rendered_provenance.py --all-public --rebind --jobs 4`, commits them, and
then proves `check_publication_outputs.py --all-public --strict --jobs 4`
(`blocking=0, review_required=0`) plus
`publication-audit --all-public --strict --rendered` on that committed tree
before anything is pushed; a failed gate fails the job and pushes nothing. It also
prints the measured `stage` and `config` digests for one exemplar beside the ones
its receipt records, so a checkout shape that differs from a developer's is
visible in the run rather than in a later rejection. The
commit is confined to `projects/templates/*/output/reports/*.json`, which cannot
trigger the job again, and the push refuses a failed verification or a `main`
that advanced. The job needs `contents: write`. It is dispatch-only because
required status checks must pass before any change reaches a protected branch and
a runner-created commit has no status yet: the automatic `push` trigger lands
once the owner provisions a credential that may bypass the check, and an
exact-SHA `CI Gate` for a rebind commit is obtained by dispatching `ci.yml` for
it, since a push made with the repository's own `GITHUB_TOKEN` starts no new
workflow run.

## Dependabot (`dependabot.yml`)

[`dependabot.yml`](dependabot.yml) at the repository root: **GitHub Actions** (`package-ecosystem: github-actions`, `directory: /`) and **Python** (`package-ecosystem: pip`, `directory: /`) both read the root **`pyproject.toml`** / lockfile — compatible with **uv**. Weekly **Monday 09:00 UTC**, max **5** open PRs per ecosystem. Groups: **`actions-minor`** (Actions minor/patch), **`dev-tools`** and **`scientific-core`** (Python).

## Quality Gates

| Gate | Threshold |
| --- | --- |
| Ruff lint | zero violations |
| Ruff format | zero diffs |
| mypy strict gate | zero errors across the generated public source scope |
| Mock-framework lexical gate | zero prohibited imports/calls (`--inventory` debt remains advisory) |
| Public capability parity | exact public roster and CI matrix; unique normalized package identities; complete moving-patch Python series; parseable source/tests; compiled/confined direct hydration; reason-bearing skips |
| Infrastructure coverage | ≥ 60% |
| Project coverage (per-project standalone) | ≥ 90% |
| Combined-union public-project gate (`DEFAULT_FAIL_UNDER`) | ≥ 75% via local `scripts/pipeline/stage_01_test.py --project-only --all-projects --public-projects` (CI `test-project` enforces per-exemplar 90% only) |
| pip-audit | zero known vulns not listed in `.github/pip-audit-ignore.txt` |
| Bandit MEDIUM+ (`-c bandit.yaml`) | zero findings |
| Mermaid diagrams render under `mmdc` | zero failures |
| Markdown cross-links resolve on disk | zero broken links |
| Permanent-template folders carry `AGENTS.md` + `README.md` | zero missing pairs |
| `N Python (sub)packages` claims match reality | zero stale counts |
| Rotating projects in long-lived docs are conditional | zero ghost references |
| Import time | ≤ 5 s |
| Module line count (`scripts/gates/module_line_count_check.py`) | warn ≥ 800 / fail ≥ 950 for `infrastructure/` + `scripts/`; warn ≥ 150 / fail ≥ 250 for `projects/*/scripts/` |

## Local Hook Parity (`.pre-commit-config.yaml`)

The repo ships a [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) whose
cheap hooks mirror CI gates so a commit or push that would fail CI fails locally
first. Expensive gates stay blocking in CI and are manual-stage locally.

**Pre-commit (fast, mandatory):**

| Hook id | Mirrors CI step | Typical runtime |
| --- | --- | :-: |
| hygiene hooks (`check-added-large-files`, `check-merge-conflict`, `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-toml`, `check-json`) | tracked-tree hygiene (no single CI step) | <1 s each |
| `staged-secret-scan` | staged-index counterpart of the tracked-secret guard | ~1–2 s |
| `ruff-ci` | [`run-public-lint`](actions/run-public-lint/README.md) Ruff check + format on the public CI scope | ~2–5 s |
| `skill-reachability-check` | docs-lint skill front-door and index completeness gate | <1 s |

**Pre-push (fast, mandatory):**

| Hook id | Mirrors CI step | Typical runtime |
| --- | --- | :-: |
| `pre-push-quick` | `verify-no-mocks` + tracked-artifact/secret guards + `tests/infra_tests/git_hook_smoke/` | ~3 s |
| `skills-check` | `infrastructure.skills check` (manifest freshness; also in the blocking static `health` report) | <1 s |
| `operations-check` | `infrastructure.skills operations-check` (operation-manifest freshness) | <1 s |
| `all-exports-check` | `infrastructure.skills check-all-exports` (hardening `lint` MED5 gate) | <1 s |
| `skill-reachability-check` | docs-lint skill front-door and index completeness gate | <1 s |

**Manual only** — `pre-commit run --hook-stage manual <id>`:

| Hook id | Blocking CI owner |
| --- | --- |
| `mypy-ci` | [`run-public-lint`](actions/run-public-lint/README.md) in `ci.yml` `lint` and hardening `lint` |
| `bandit-quick` (MEDIUM+) | [`run-safety-scan`](actions/run-safety-scan/README.md) in `ci.yml` `lint` and hardening `security` |
| `bandit-low` (LOW+ against `bandit.yaml`'s allow-list) | hardening `security` shell-injection sweep keeps the LOW floor |
| `docs-contract-guard` | hardening `lint` (template drift, `check_backlog.py`, `check_claim_bindings.py`), hardening `validate` (api-reference, exemplar roster, COUNTS, publication records), the static `health` report, and the infra test suite (public-AGENTS memory test) |

Mypy and Bandit left the commit stage because they cost tens of seconds; the two
documentation contracts that previously existed *only* in `docs-contract-guard`
(`check_backlog.py`, `check_claim_bindings.py`) were added to hardening `lint` so
no check was dropped, only moved.

To run the local suites deliberately:

```bash
pre-commit run --hook-stage pre-push --all-files
pre-commit run --hook-stage manual --all-files
```

`uv run python scripts/docgen/counts.py --check` still rejects stale coverage
provenance in the owning `counts` health gate and the full-hardening
documentation job. The counts writer and explicit provenance refresh retain their
existing validation. A requested hosted measurement must pass its job, CI Gate
and the whole workflow; verify the retrieved artifact's exact source commit and
project input hash before refreshing the dated snapshot. Functional CI passing
alone does not promote older coverage measurements to a current claim. Release's
exact-source acceptance and coverage custody requirements remain separate and
unchanged.

The optional hardening lint job also runs the deterministic source-only publication audit across
the generated public roster:

```bash
uv run python -m infrastructure.validation.cli publication-audit --all-public --strict --format json
```

For release sign-off, add `--rendered` after running each exemplar's canonical
pipeline; that mode makes artifact manifests, evidence registries, and figure
registries blocking requirements. Subjective editorial findings remain
`review_required` and are reported without weakening deterministic failures.

The stricter LOW+MEDIUM+HIGH sweep stays available on demand:
`pre-commit run --hook-stage manual bandit-low` (same allow-list, wider severity).

## Branch Protection

Verified against GitHub on 2026-10-03: `main` is protected and requires the
**`CI Gate`** check from GitHub Actions (app ID `15368`). Administrator
enforcement is enabled, force pushes are disabled, and the required-check
policy has `strict: false`. GitHub currently has no required PR-approval or
CODEOWNERS-approval rule for this branch, and no additional branch rulesets
were reported. These are observed settings; recheck the external control before
integration rather than treating this snapshot as permanent configuration.

[`workflows/ci.yml`](workflows/ci.yml) defines `CI Gate` as the aggregate of
the six always-required functional jobs; each must succeed. The optional
`own-exemplar-coverage` job must succeed when manual coverage is requested and
must be skipped otherwise. Missing, failed or cancelled required results are refused. The manual full matrix has a separate
`Hardening Gate` in `hardening.yml`. Before updating
`main`, verify a successful `CI Gate` for the exact candidate commit. An older
successful main run does not establish acceptance for a new revision. CI success
also does not replace the complete required-acceptance handoff for a root 4+
release described above.

[`CODEOWNERS`](CODEOWNERS) routes review requests; it does not configure branch
protection. Changes under the sensitive workflow/configuration paths listed in
[`sensitive-ownership.yaml`](sensitive-ownership.yaml) must receive the review
required by that repository policy. Its single-maintainer exceptions require
recorded independent adversarial review and green blocking CI; they do not
authorize bypassing status checks or review obligations.

## Issue Templates

| Template | Labels | Use for |
| --- | --- | --- |
| Bug Report | `bug`, `needs-triage` | Reproducible errors with log output |
| Feature Request | `enhancement`, `needs-triage` | New capabilities and improvements |
| Documentation Update | `documentation`, `needs-triage` | Incorrect or missing docs |

Blank issues are disabled. General questions should go to **GitHub Discussions**.
See [`ISSUE_TEMPLATE/AGENTS.md`](ISSUE_TEMPLATE/AGENTS.md) for local editing rules.

## Troubleshooting

```bash
# Fix linting locally
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check --fix
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff format

# Local coverage diagnostic (not the functional smoke or full hosted matrix)
uv sync --locked --group public-exemplars --group installed-build
# Prepare Poppler explicitly: brew install poppler (macOS), or
# sudo apt-get install poppler-utils (Linux).
COVERAGE_FILE=.coverage.infra uv run pytest tests/infra_tests/ \
  -n 2 --dist loadscope --benchmark-disable \
  --cov=infrastructure --cov-report=term-missing --cov-fail-under=60 \
  --durations=10 \
  -m "not requires_ollama and not requires_docker and not network and not slow and not bench and not benchmark and not performance" \
  --timeout=120
# Uncached serial diagnostic oracle: remove the xdist flags above.
uv sync --group public-exemplars
COVERAGE_FILE=.coverage.project uv run python scripts/pipeline/stage_01_test.py --project-only --all-projects --public-projects --non-strict --include-slow
uv run coverage xml -o coverage-project.xml

# Local installed-environment security diagnostic; not the frozen export audit
IGNORE_ARGS=()
while IFS= read -r raw; do [[ "$raw" =~ ^[[:space:]]*# ]] && continue; line="${raw%%#*}"; line="$(echo "$line" | xargs)"; [ -z "$line" ] || IGNORE_ARGS+=(--ignore-vuln "$line"); done < .github/pip-audit-ignore.txt
uv run pip-audit "${IGNORE_ARGS[@]}"
# Hardening instead audits frozen root + every canonical public-project export,
# using --requirement, --no-deps and --disable-pip; see workflows/hardening.yml.
uv run bandit -c bandit.yaml -r -ll infrastructure/ scripts/ projects/
# Module line count (also in `uv run python -m infrastructure.core.health --gates=module-line-count`):
uv run python scripts/gates/module_line_count_check.py
# Strict LOW+MEDIUM+HIGH sweep against the documented allow-list:
uv run bandit -c bandit.yaml -r --severity-level low infrastructure/ scripts/

# Check workflow status via GitHub CLI
gh workflow list
gh run list --workflow=CI --limit=5
gh run view <run-id> --log
```

## See Also

- [`GITHUB.md`](GITHUB.md) — Contributor-oriented GitHub integration guide
- [`workflows/AGENTS.md`](workflows/AGENTS.md) — Detailed CI/CD workflow documentation
- [`../AGENTS.md`](../AGENTS.md) — Root system overview
- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [uv Documentation](https://docs.astral.sh/uv/)

The infrastructure partition changes execution placement only. The required `coverage-infra` job consumes every 3.14/Linux shard, validates their complete disjoint case union and source/data identities, and enforces the unchanged 60% floor. The existing `ci-gate` complete-job policy includes this job; an unsuccessful or skipped merge prevents optional exhaustive hardening acceptance. Root 4 release evidence remains separately required.
