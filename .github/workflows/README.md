## Infrastructure coverage

The owner of `docxology/template` can request [Infrastructure coverage](infrastructure-coverage.yml)
after reviewing a revision. For workflow changes record independent adversarial
review and require green blocking CI before integration.

- Dispatch on the reviewed ref with its full commit ID as `source_sha`. This
  route requires the workflow to be registered on the default branch.
- For a non-draft PR from this repository to `main`, review the exact head.
  As `docxology`, edit the existing PR description to add one literal comment
  `<!-- measure-infrastructure HEADSHA -->`. Replace `HEADSHA` with all 40
  lowercase hexadecimal characters of that commit ID. If the description
  was empty, save ordinary text first so the edit has a previous body.
  Title edits, removals and edits that retain the comment request no work.
  To request another run, remove the comment and save before adding it back.
  A later push requires a fresh review and a comment for the new head.
  GitHub's temporary merge commit must have the event's base and head as
  parents and exactly the head tree. If they differ, update the branch
  and review the new revision.

Only attempt 1 qualifies. Start a new run after failure. Allow up to five
minutes for admission, 300 for a fresh Linux document store, 90 per parallel
shard and 15 for aggregation. These job limits total 680 runner minutes at
most across seven Linux jobs, excluding queue time. The four Python 3.14
shards use hardening's ordinary infrastructure marker selection. A complete,
disjoint, successful union must reach 60% with branch coverage.

Require a successful union job and the matching
`infrastructure-union-<commit>-<run>-1` artifact. Check the measured commit,
reviewed commit, shared tree, run and attempt in `coverage-source.txt`
against the event. Retrieve all four `infra-coverage-shard-<n>` artifacts
under `output/readiness/ordinary-infra-ci/coverage-data/` with their directory
names intact. Check every SHA-256 in the manifest against the union JSON, XML
and original shard files. These artifacts expire after seven days.
The workflow uses read-only repository access and skips Codecov. Functional
CI, complete hardening, exemplar coverage and release acceptance remain separate.

## Fast functional CI

`ci.yml` runs on main pushes, pull requests and manual dispatch. It uses Linux
and Python 3.14: lint/types and public data/security guards, pipeline smoke,
a standalone wheel build and focused behavioral tests for every public template,
and the required `CI Gate`. `.github/project-smoke.json` names the actual tests;
the smoke runner refuses missing projects, empty selections and escaping paths.
These are functional checks, with no full-suite coverage or native acceptance claim.

Cheap `actionlint`, `lint` and `detect-projects` gates must succeed before the
shared `prepare-linux-documents` producer starts. That producer uses the existing
[document-preparation action](../actions/setup-acceptance-documents/action.yml)
in converter mode and captures the verified replay closure of the pinned provider
outputs, every declared output of their derivations, the realized compiler
evaluation plan and the producer's fetched sources. It keeps the complete
registration database. The **300-minute
producer job includes setup, provider preparation, capture and upload**.
The consumer jobs keep their separate execution limits.

Infrastructure smoke and the existing document-consuming contract cells retrieve
the producer's immutable artifact by exact artifact ID and take the expected
manifest SHA256 only from that producer's frozen output. The existing transport
binds repository, exact Source, run, attempt, Nix client body and provider
recipes/pins. No store snapshot is reused across runs, Sources or attempts.
Missing, corrupt or mismatched DATA fails the existing validators; there is no
unchecked fallback.

Restore requires a fresh root-owned store, recomputes `closure(roots)` from the
complete registrations and requires the transported payload and original trust
metadata to match exactly. Normal Source-pinned
provider preparation and full source/body/signature verification still run
after restore; native consumers still prepare their declared TeX, fonts,
readers and browser. This shared artifact is **prepDATA**, never test outcomes,
native authority or runtime acceptance.

Every infrastructure smoke job keeps its 75-minute outer envelope, 540-second
child budget and **10-minute smoke-execution step**. Existing deep contracts
retain their 6,600-second whole-module ceiling, explicit case clocks and
120-minute outer envelope (165 minutes for native-document preparation).
Source/SDK, pre-import/live-original and closing custody, unprivileged/offline
execution, native observation clocks and coverage floors remain unchanged.

The project matrix waits for both `detect-projects` and the shared producer.
Only Search retrieves the exact snapshot and verifies the converter. Its job
allows 180 minutes including preparation. Other project jobs have 10 minutes.
Each project smoke test step still has a 10-minute limit.

`CI Gate` requires the shared producer and the full existing selected job union,
then verifies the complete disjoint infrastructure smoke/contract receipts.
Only the declared documentation-only project skip and unrequested own-coverage
skip are accepted. Prepared YAML or offline actionlint does not establish
hosted CI timing/success, a complete exact-Source candidate/F, or release
acceptance. See [the ordinary CI contract](../../docs/development/ci.md).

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

The lint job delegates its public gates to
[`run-public-lint`](../actions/run-public-lint/action.yml), which resolves both
public scopes once, preserves producer failure, and passes the same nonempty lint
array to both Ruff commands while the type gate runs concurrently in its own log
(`ci.yml` also folds the safety scan into that wave). The tracked-tree guards stay
sequential. Infrastructure smoke exercises those boundaries after declared
preparation: Source-pinned converters and Poppler, selected real TeX controls
and the installed browser. Contract cells retain their source-declared
converter/native, TeX and browser preparation. These focused tests do not
implicitly prepare a model or replace the complete native acceptance matrix.

The former cross-version/full-suite matrix remains in `hardening.yml`, invoked
manually. In `platform-required-acceptance.yml`, select `sdk-v1` for the
5.3.0 SDK release. The default `full` profile retains independent scientific,
native, auxiliary and Root stress checks. Each profile requires its own
authenticated evidence for the exact commit. Further
hardening choices and the local commands are in [`docs/development/ci.md`](../../docs/development/ci.md).

# workflows/ — CI/CD Pipelines

GitHub Actions workflows for automated quality assurance, testing, and deployment. Enforces development standards across Python versions and environments.

For Dependabot, issue/PR templates, and the full GitHub integration picture, see **[`../GITHUB.md`](../GITHUB.md)** in the parent `.github/` folder.

## Workflows

| File | Trigger | Purpose |
|---|---|---|
| [`ci.yml`](ci.yml) | main push, pull request, or manual | Linux/Python 3.14 functional checks, all public project wheel builds and focused behavioral tests, aggregated by `CI Gate` |
| [`hardening.yml`](hardening.yml) | manual only | Complete Source-derived project and infrastructure matrices, slow lane, compiler/security/document checks and `Hardening Gate`; declared optional projects remain conditional |
| [`stale.yml`](stale.yml) | Daily 01:00 UTC | Auto-label and close stale issues/PRs |
| [`release.yml`](release.yml) | manual only, with an existing accepted tag and authenticated handoff | Publish admitted distributions and verify retrieved GitHub Release assets |
| [`platform-required-acceptance.yml`](platform-required-acceptance.yml) | manual only | SDK release evidence (`sdk-v1`) or complete platform qualification (`full`, default) |
| [`dependabot-automerge.yml`](dependabot-automerge.yml) | `pull_request_target` + `workflow_run` (Dependabot only) | Marks safe (minor/patch) Dependabot PRs, then squash-merges them after the `CI` run for the same head commit succeeds |

## Optional exhaustive hardening (`hardening.yml`)

Every infrastructure matrix cell prepares the exact Source-locked PDFium wheel
and exports `TEMPLATE_TEST_PDFIUM_WHEEL` before its external-fixture tests. This
authenticates test input bytes; it does not grant native or release acceptance.

### Job Graph

`health`, `validate`, `security`, and `docs-lint` run independently alongside **`lint`**; `verify-no-mocks` gates the test matrix. Every job remains required by **`ci-gate`**. See [`AGENTS.md`](AGENTS.md).

```mermaid
flowchart TB
    LINT[lint<br/>Ruff + mypy + exports audit]
    HEALTH[health<br/>blocking static JSON report]
    VNM[verify-no-mocks]
    VAL[validate<br/>markdown + api-ref check + imports]
    SEC[security<br/>pip-audit + bandit -c bandit.yaml]
    DL[docs-lint<br/>mermaid + links + consistency]
    VNM --> SHW[setup-hook-windows-smoke<br/>conditional · Windows]
    VNM --> TI[test-infra<br/>ubuntu × py314/315 + macOS × py315<br/>four complete shards per environment]
    TI --> IC[coverage-infra<br/>complete py314 Linux union ≥ 60%]
    VNM --> TR[test-regression<br/>claim-binding pins]
    VNM --> TP[test-project<br/>validated capability matrix<br/>each ≥ 90% own src/]
    VNM --> FL[fep-lean optional<br/>gauss + lake · timeout 60m]
    PERF[performance<br/>independent · import time ≤ 5 s]

    classDef gate fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef matrix fill:#0f766e,stroke:#0f172a,color:#fff
    classDef terminal fill:#7c2d12,stroke:#0f172a,color:#fff
    classDef info fill:#334155,stroke:#0f172a,color:#fff
    class LINT,VNM gate
    class TI,TP,FL,SHW matrix
    class VAL,SEC,DL,PERF,IC terminal
    class HEALTH info
```

`test-infra` retains its 90-minute hosted budget and unchanged per-case
timeouts. Its Linux/macOS cells invoke the shared
[`setup-acceptance-documents`](../actions/setup-acceptance-documents/action.yml)
once before the tests; Source-pinned Linux builds or exact macOS archives,
native package preparation and actual executable probes remain required.

### Quality Gates

| Gate | Threshold |
|---|---|
| Ruff lint | zero violations |
| Ruff format | zero diffs |
| mypy strict gate | zero errors across the generated public source scope |
| `check-all-exports` | zero violations |
| Mock-framework lexical gate | zero prohibited imports/calls |
| Semantic stand-in gate | zero dependency replacements; environment isolation classified separately |
| Public capability parity | exact roster/project-Python matrix; unique normalized package identities; full-minor Python compatibility; parseable source/tests; compiled/confined direct hydration entrypoints; reason-bearing skips |
| Infrastructure coverage | ≥ 60% |
| Per-project coverage (standalone) | ≥ 90% |
| Combined-union public-project coverage | ≥ 75% |
| pip-audit | blocking (ignore IDs from `.github/pip-audit-ignore.txt`; retries in CI) |
| Bandit MEDIUM+ (`bandit.yaml`) | zero findings |
| Docs lint | mermaid + cross-links + consistency + doc-pair coverage clean |
| Import time | ≤ 5 s total |

Each `test-project` cell has a 135-minute hosted-job backstop. Within that job,
the directly invoked Stage-01 application gives generic pytest one total
6,900-second subprocess-wait and retry-admission deadline, or gives an
explicitly declared verifier one 6,900-second attempt. Post-timeout process-tree
cleanup may complete outside that inner boundary. The hosted command does not
pass through the full pipeline's separate 7,200-second stage wrapper; the
remaining 1,200 seconds are setup, descendant-cleanup, and upload margin. These
ceilings are capacity controls, not evidence that tests passed, coverage met
its floor, or a structured verifier receipt was produced.

### Local CI Simulation

```bash
# Lint
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff format --check
uv run python -m infrastructure.project.public_scope source-paths | xargs uv run mypy

# Infrastructure tests
uv run pytest tests/infra_tests/ \
  --cov=infrastructure --cov-datafile=.coverage.infra --cov-fail-under=60 \
  -m "not requires_ollama"

uv sync
npm ci
export PATH="$PWD/node_modules/.bin:$PATH"
COVERAGE_FILE=.coverage.project uv run python scripts/pipeline/stage_01_test.py --project-only --all-projects --public-projects --non-strict --include-slow
uv run coverage xml -o coverage-project.xml

# Security (mirror CI — ignores file + bandit.yaml)
IGNORE_ARGS=()
while IFS= read -r raw || [ -n "$raw" ]; do
  [[ "$raw" =~ ^[[:space:]]*# ]] && continue
  line="${raw%%#*}"; line="$(echo "$line" | xargs)"
  [ -z "$line" ] || IGNORE_ARGS+=(--ignore-vuln "$line")
done < .github/pip-audit-ignore.txt
uv run pip-audit "${IGNORE_ARGS[@]}"
uv run bandit -c bandit.yaml -r -ll infrastructure/ scripts/ projects/
```

## Stale Workflow (`stale.yml`)

| Item | Stale after | Closed after |
|---|---|---|
| Issues | 60 days | + 14 days |
| PRs | 30 days | + 14 days |

Exempt labels: `pinned` · `security` · `in-progress` · `blocked` · `do-not-close`

## Release Workflow (`release.yml`)

For 5.3.0, first require a successful `CI Gate` on the final `main` SHA.
Dispatch [platform-required-acceptance.yml](platform-required-acceptance.yml)
with `profile=sdk-v1` and the successful push `ci_run_id` for that SHA. The [release procedure](../../docs/maintenance/release-boundary.md)
requires the all-project config guard and both strict publication audits.
The `common-original` job supplies all 153 SDK gates, including the complete
installed matrix, exports, runtime tests, coverage and Root export transfer.

Only after qualification, create the matching annotated tag and dispatch the
reviewed `release.yml` on `main` with the tag and its exact expected commit.
The workflow checks out that tag's source. Supply the successful run ID, the exact ID of
`sdk-release-acceptance-<run>-<attempt>` and the SHA-256 of the logical
`output/readiness/sdk-release/receipt.json`. The tag must resolve to the
same commit. The release checks the original evidence, no-mocks gate,
bounded pipeline smoke tests, Root release contract and capability manifest.
Asset checks verify the original tested wheel and final source distribution.

The acceptance workflow defaults to independent `full` qualification.
It covers all required Root host/minor units (Python 3.14/3.15 on macOS/Linux), common
installed/export/runtime observations, Source-derived complete auxiliary
project cells and separate Root checks, the native-format inventory, and an
independent collector. Auxiliary cells run serially within individual
1,800-second operations, with four concurrent cells. This changes aggregate
scheduling allowance; it never qualifies an earlier failed global operation. The collector uploads
`platform-required-acceptance` only after every required exact-source gate passes.
The complete platform archive and SDK archive have distinct scopes.
Publish only with the evidence required for the tagged version. An SDK
handoff cannot certify full scientific fidelity or Root stress results.

The release body starts with the maintained notes for the tag and includes
the accepted commit, hosted run and receipt SHA-256. The workflow retains the
admitted installed wheel, final source distribution, overview PNG, byte
manifest and exact notes in an attempt-bound Actions artifact before creating
a draft. It checks the existing annotated ref and refuses duplicate releases.
It uploads to the new draft ID, verifies each downloaded draft asset by
numeric ID, then rechecks the tag, draft and asset IDs before publishing.
It verifies the public release and its downloads without credentials.
Tags containing `-rc`, `-beta` or `-alpha` are marked as pre-releases.
Follow the [release procedure](../../docs/maintenance/release-boundary.md)
for interrupted publication and authorized Zenodo archival.

The pinned [checkout action](https://raw.githubusercontent.com/actions/checkout/3d3c42e5aac5ba805825da76410c181273ba90b1/action.yml) uses the Node 24 JavaScript action runtime.
Release publication uses the GitHub CLI rather than a JavaScript release action.
The JavaScript action runtime is independent of the Node 24 document toolchain selected by
[`setup-docs-lint`](../actions/setup-docs-lint/action.yml).
GitHub-hosted runners satisfy the documented runtime requirement; self-hosted
runners must be Actions runner `v2.327.1` or newer.

## Troubleshooting

```bash
# Fix linting
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff check --fix
uv run python -m infrastructure.project.public_scope lint-paths | xargs uv run ruff format

# View CI run logs
gh run list --workflow=CI --limit=5
gh run view <run-id> --log-failed

# A new attempt cannot reuse an earlier attempt's prepared-store artifact.
# Preserve the failed original; use the preparation/dispatch guidance below.

# Debug specific test
uv run pytest tests/infra_tests/test_foo.py::TestClass::test_method -s --pdb

# Coverage HTML report
uv run pytest projects/templates/template_code_project/tests/ --cov=projects/templates/template_code_project/src --cov-report=html
open htmlcov/index.html
```

A failed consumer cannot adopt an earlier attempt's store snapshot. Any
owner-authorized fresh run/attempt must include its own successful producer and
matching consumers; preserve the original failed receipts rather than relabeling
them. Follow [ordinary CI](../../docs/development/ci.md) and the existing
[`ci.yml`](ci.yml) dispatch contract, not a consumer-only retry that reuses DATA.

## Adding New Jobs

```yaml
jobs:
  new-job:
    runs-on: ubuntu-latest
    needs: [lint]
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@9c091bb21b7c1c1d1991bb908d89e4e9dddfe3e0 # v7.0.0
      - uses: ./.github/actions/setup-python-env
      - name: Sync dependencies
        run: uv sync
      - name: Custom check
        run: uv run python scripts/custom_check.py
```

## See Also

- [`../GITHUB.md`](../GITHUB.md) — Full `.github/` guide (templates, Dependabot, CI overview)
- [`AGENTS.md`](AGENTS.md) — Full CI/CD technical documentation
- [`../AGENTS.md`](../AGENTS.md) — GitHub integration overview
- [`../../AGENTS.md`](../../AGENTS.md) — Root system overview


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


## Focused tagged PDF capability probe

[`root-tagged-pdf-probe.yml`](root-tagged-pdf-probe.yml) is manual-only. Its four
Linux/macOS Python 3.14/3.15 targets require the exact dispatch and checkout SHA,
use the Source-locked Root environment and existing native document preparation,
and run only `test_registry_alt_reaches_real_tagged_pdf_structure_tree` from
[`test_figure_alt_real_pandoc.py`](../../tests/infra_tests/rendering/test_figure_alt_real_pandoc.py).
The original test and its skip predicates remain unchanged. The probe additionally
requires an actual zero pytest exit and exactly one JUnit case with no failure,
error or skip; an unsupported LuaLaTeX tagging mode therefore fails the probe.

Linux uses the existing unprivileged execution account. The test's disposable
scratch stays outside Source; the artifact retains original pytest argv,
stdout/stderr bytes, exit and JUnit, plus bounded selected TeX/log/PDF/figure
diagnostics. Original wrapper streams and exit are retained separately, including
bootstrap refusals. Both exports include hidden files and remain available for
thirty days. This diagnostic does not install policy, execute other Root cases,
or grant full Root, native, scientific or release acceptance. The genuine four
target run is still required to establish this capability on hosted toolchains.

## Formal macOS process consumers

[`formal-process-probe.yml`](formal-process-probe.yml) runs two existing real
consumers on macOS with Python3.14/3.15: live-versus-terminated-unreaped process
observation and timeout cleanup of an owned detached descendant. Scoped branch
pushes run it automatically when its workflow, Formal runtime/test/locks, or the
shared core/Root locks change. Tag pushes do not trigger it; independent runs
never cancel each other. Once registered, manual dispatch accepts the exact
published branch commit as `source_sha` and refuses a different checkout.

The own isolated environment uses the locked `dev` and `formal-tools` extras,
including the genuine current SDK required by Formal's conftest. Each target
retains the actual source/interpreter/package origin, argv and source hashes,
binary stdout/stderr, original exit, JUnit and passed probe record for thirty
days. Require exactly both unchanged cases, zero failures/errors/skips and the
original one-second operation/120-second case clocks. Unknown process
observations remain conservative; no local process-policy bypass is required.

The probe does not replace complete release-profile scientific tests or their
90% coverage floor, four-target Root collection, native or release acceptance.
GitHub's [manual-event registration contract](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)
explains why scoped branch pushes provide the initial pre-Main verification.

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
