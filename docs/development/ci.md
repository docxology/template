# Functional CI and optional hardening

The public template should be easy to install and use. Default CI checks that
contract on Linux/Python 3.14, without starting Docker, Lean, or the complete
native document acceptance matrix. Selected behavioral controls prepare and use
their actual browser and document tools.

On main and manual runs, every public template builds a wheel and runs the real behavioral tests listed
in `.github/project-smoke.json`, in a separate pytest process. Most tests use a disposable project copy; tests
whose fixtures require genuine monorepo source/DATA run from their canonical
project and use their existing disposable fixtures. The selection
must cover the complete public roster and contain existing project-local tests.
Project-only pull requests select changed projects and their declared transitive
consumers. Shared or unknown paths, renames, deletions and ambiguous changes
select every public project. An unreadable Git change roster fails selection.

Infrastructure preserves the complete baseline smoke union, adds changed tests and
declared Source owners, and splits the selection into complementary file
shards with at most twelve modules in automatic mode. Selected process-heavy
modules retain dedicated jobs. At most sixteen routine cells run concurrently;
the separate contract matrix retains its eight-cell concurrency limit. More
cells increase the aggregate compute allowance. Measured seconds determine both
job count and placement, targeting 240 seconds per routine job within a 64-job
planning preference. Broad rosters expand beyond that preference when needed
to retain the twelve-module cap; hosted concurrency remains sixteen jobs. Without any applicable measurement, file capacity determines job count
and byte sizes only balance placement. Neither estimate proves a cell will fit its deadline. Explicit one-to-eight shard
requests retain their existing manual packing behavior.
Smoke keeps its 540-second child budget and ten-minute execution-step limit;
the surrounding infrastructure job allows 75 minutes including preparation.
Contract jobs use the existing full-infrastructure 120-second per-test default,
retain explicit test-owned timeout markers, and have a separate 6600-second
whole-module ceiling below the existing Root acceptance budget. The explicit
pytest option applies to this test process; nested producer environments retain
their original timeout settings. Both lanes emit
nonce-bound original pytest selection/outcome receipts and JUnit diagnostics.
The shared bounded subprocess boundary includes startup in the original
deadline and cleans up owned process groups and detached descendants. A separate
request-bound process diagnostic preserves raw OS/effective exits, timeout and
custody status even when pytest cannot finish its receipts; it never grants
acceptance. The wheel typing contract uses the existing full-submodule checkout
to exercise actual authored native content in wheel and source distributions.
The final gate checks the exact combined union and rejects missing, duplicated
or overlapping members. Neither lane replaces complete release acceptance.

Lint/type checks,
Bandit, secret scanning and the public tracking boundary remain blocking. The
`CI Gate` requires every selected functional job to succeed. Guide-only pull
requests enumerate actual documentation test modules, retaining prepared
full-module jobs for the heavy documentation contracts, and skip only the
exemplar matrix. Main and manual events retain the full selection. Runtime
prompts, manuscripts, dependency text files and rendering artwork do not qualify
for this reduction. The aggregate accepts only that declared exemplar skip and
the unrequested coverage skip; missing, cancelled or failed required jobs fail.
Contract modules execute serially inside independent jobs so original collection
and outcome receipts remain verifiable; the contract matrix supplies concurrency.

The environment cache includes the resolved Python version, OS, architecture,
dependency group and root lock/package/Python-selector inputs. Every caller
still runs its declared locked reconciliation. Reused downloads or environments
are preparation inputs, never accepted runtime results.

Ordinary CI runs actionlint, lint/types and Source-derived selection before one
`prepare-linux-documents` producer. Its 300-minute limit includes the genuine
Source-pinned converter build, root-owned replay-closure capture with the
complete registration database, and upload. The replay includes pinned outputs,
their declared derivation outputs, the already-built Hadrian evaluation plan,
and fetched sources.
Infrastructure smoke and document-consuming contract jobs retrieve that exact
same-run artifact ID and manifest SHA-256. They restore the transported replay
closure plus its original complete registrations and trust metadata, then
reverify the Source, run, attempt, signed
client, compiler/dependency closure and executable-body pins before consumption.
The snapshot is preparation DATA, never a cached test result or acceptance.
The producer and every consumer remain blocking in `CI Gate`; neither a missing
artifact nor failed revalidation falls back to an unverified tool.

All project smoke jobs wait for the shared producer. Search retrieves and
verifies its snapshot within a 180-minute job. Other project jobs have 10
minutes. All project test steps remain capped at 10 minutes.
The infrastructure smoke's 540-second body and ten-minute
execution step, deep-contract budgets and coverage floors are unchanged.
Hosted completion and timing must establish whether this preparation route fits;
offline actionlint or a prior preparation run cannot establish that result.

Hardening retains four infrastructure shards for Linux on both supported Python
minors and macOS on Python 3.15. Linux uses `ubuntu-24.04`, matching the pinned
Noble APT admission rather than admitting a new runner distribution implicitly.
Original pytest worker identity comes from actual `Config.workerinput`; an
inherited `PYTEST_XDIST_WORKER` does not turn a fresh serial controller into a
worker. The Active project cells and public-matrix interpreter include the
existing `active-inference` group; default SDK installation is unchanged.

Linux hardening infrastructure and its separate slow lane run under the existing
[fresh execution-account profile](../../.github/actions/setup-ci-execution-user/README.md).
Prepare tools, browser binaries and the copied Active environment before
handoff. Invoke the selected `.venv/bin/python` directly and explicitly nominate
it for nested `uv` consumers; the account's credential-filter allowlist is not
expanded. Locked native exports likewise select their actual installed
interpreter rather than inheriting `.python-version`.

Infrastructure scheduling uses `load --maxschedchunk=1`. Ordinary modules retain
their stable file assignment. The complete parameter inventories in
`test_native_pdfium_runtime_guard.py`, `test_native_pdfium_verify_current.py` and
`test_native_source_wheel_guard.py` are distributed round-robin over the same four
shards, in canonical collected order. Every control retains its independent
Source, wheel, installation and fresh audit; no mutable authority or result is
shared to save time. Extra worker-local fixture setup trades bounded duplication
for balanced execution. Worker crashes must return their genuine failed exit
without artificial controller interruption. Worker counts, marker selections,
job and per-test clocks, explicit test-owned timeout markers and the 60% complete
coverage union remain unchanged.

Export Linux coverage under the same execution account, then always transport
the original readiness bytes before artifact upload. The runner uploads from
`TEMPLATE_CI_ARTIFACT_DIRECTORY`; macOS retains its original `output/readiness`
paths. Partial diagnostics never establish complete selection or coverage.
Keep evidence-class mutation fixtures separate from the loaded SDK and require
their initialized pinned Source closure instead of accepting skipped controls.

Hardening retains each infrastructure shard's original JUnit report in
`infra-case-diagnostics-<os>-<python>-<shard>`. JUnit distinguishes case failures,
setup errors and skips; a completed-node selection receipt alone is not proof
that a case passed. Linux transports JUnit through the existing fresh-account
readiness exporter rather than expanding its environment allowlist.

Linux also exports the fresh account's retained numbered `pytest-N` case trees
into `pytest-case-diagnostics/`. The selected original diagnostic leaves match
the macOS artifact scope, including captured copied-package subprocess streams.
No-follow directory descriptors, execution-UID checks and single-link regular
files exclude aliases, substituted files, fixture checkouts and browser caches.
Readiness and case transport share the original 120-second deadline, 16 GiB byte
ceiling and 300,000-entry ceiling; neither export grants runtime acceptance.
Portable filesystem controls do not establish the hosted account transition.
Selected leaf descriptors bind to their original census metadata. Copies remain
private until the final roster/byte checks pass; failed staging stays below the
execution account's private temporary root, outside the uploaded artifact path.
Traversal-only fixture aliases are pruned, never followed. Native Git Trace2
files are selected beside their numbered factory fixture, not inside its Source.

On macOS, owned case workspaces live beneath the runner's temporary directory.
Pytest's parent/worker fault handler emits a nonterminating stack observation
after 90 seconds. Genuine PDFium children use only synchronous, fixed
caller-thread progress records: no child watchdog or additional profiler is
installed. Optional FD2 write failures do not replace the original verification
or mutation outcome. `verify:unwound` means the observed verifier exited and its
previous profiler was restored, not that verification succeeded or the entire
execution context closed. A missing optional record does not prove its boundary
was never reached.

The complete public-reference fixture also retains the real native Git staging
Trace2 events. Its explicit subprocess environment nominates a sibling trace
file outside copied/staged Source; neither inherited variables nor `git -c`
enable Trace2 through this sanitized environment. All public bytes, every
canonical project's stable outputs, empty directories, pinned submodule and the
existing staging timeout remain intact. See the
[Git Trace2 contract](https://git-scm.com/docs/api-trace2) for event semantics;
the last emitted event is not an exact blocked instruction.

The diagnostic artifacts select those fixture traces and genuine PDFium
stdout, stderr, exit, runtime-input and observation files, excluding pytest's
`current` workspace aliases. They do not upload whole fixture clones, virtual
environments or wheel payloads. Logs can contain run-local paths; review them
before redistribution. Missing exits, partial records and failed runs remain
missing or failed: these diagnostics do not grant Source admission, waive any
provider or deadline check, or establish complete hardening, main or release
acceptance.

Infrastructure smoke imports and revalidates the same-run converter store before
its Poppler and selected TeX install. The Linux producer builds Source-pinned
dynamic converters; macOS hardening uses exact official archives.
Selected compiler controls verify the recommended fonts and `pzdr.tfm`, which
XeTeX hyperlink support requires. The auxiliary contract additionally prepares
its declared Pandoc/XeTeX producers and readers.
Native portability and Auto prepare fresh caches with Source-locked build tools
in a backend-only environment. Online runtime preparation uses those tools
without build isolation or dependency resolution and installs into a separate
target, allowing exact locked sdists to build without polluting the backend.
Both preparation and native consumption nominate archives for the actual
selected interpreter's minor. Fresh consumers still require offline,
no-build and exact-hash installation; neither `uv sync` state nor a restored
environment proves those archives remain available to that consumer.

Run a project's same selection locally after locked root setup:

```bash
uv sync --locked --group installed-build
.venv/bin/python scripts/gates/ci_smoke.py --project templates/template_code_project
```

Advanced Literature Review also needs its declared Meta provider installed;
CI builds that provider wheel before its behavioral tests. Search Project's
bibliography test also performs a real Pandoc conversion; only that job uses the
existing pinned converter-only preparation, without native document prerequisites.
A project wheel
build is packaging evidence; these source-tree tests do not certify installation
outside the checkout, publication, native rendering, or scientific validity.

## Push-time checks and measurement provenance

As of 2026-10-13, normal pre-push checks retain security, public tracking,
no-mocks, behavioral smoke and documentation contracts. `COUNTS.md`
synchronization and dated coverage provenance checks run explicitly through
the `counts` health gate and the full-hardening documentation job, rather than
on every push. This permits
publishing a verification branch when a required local tool is unavailable.

Run the strict snapshot check with:

```bash
uv run python scripts/docgen/counts.py --check
```

Stale provenance remains a failure in those owning checks. Manually dispatch
**Public exemplar coverage** to measure the complete Source-derived public roster
in one run, with at most eight projects executing concurrently. An optional exact
qualified `coverage-project` limits an investigative run to one public exemplar.
The reusable coverage job preserves each project's tools, locked profile, full
suite, coverage floor and original timeout. It checks the checkout commit before
and after measurement and uploads a separate artifact per project. The final
matrix gate requires every selected project to pass.

The public matrix and CI share one Linux document preparation workflow. Each
run creates its own verified store artifact. Search and Textbook restore it in
converter mode. EDA restores it in native mode. These three jobs require an exact
artifact ID, manifest digest and fresh provider verification. The public matrix
skips preparation for single-project requests without document dependencies.
All coverage jobs retain their 135-minute limit and original test budgets.

CI's existing optional `coverage-project` input calls the same reusable job.
For either route, retrieve the original measurement artifact and verify its
source commit, project input hash and complete passing measurement before
updating the snapshot and provenance together. Until then, retain the dated
measurement and report the outstanding verification. Release's exact-source
acceptance and coverage custody still apply independently.

## Infrastructure coverage

The owner of `docxology/template` can request [Infrastructure coverage](../../.github/workflows/infrastructure-coverage.yml)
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

## Further hardening

`platform-native-preflight.yml` runs for relevant native/dependency pull-request
changes and manual dispatch. After tool preparation, its cold installed operation
has at most 1800 seconds on one original clock, reserving a 30-second launch tail
and a 15-second supervised-worker tail so the inner owner returns and retains its
worker process, cleanup and guardian receipts before the outer watcher ends. It
prepares Code and its actual
Source-declared local providers, then runs that exemplar through the production
Original and independent Current route, including all enabled formats. The route
owns its fresh provider and reader admissions; the diagnostic does not repeat an
all-project preparation prelude. Its tool setup omits the unrelated Lean compiler.
The record explicitly declares incomplete release selection and cannot authorize
a tag or publication. Complete original, reader and handoff roles keep the full
public provider roster and the required acceptance clocks. This narrower scope
does not itself establish that the native diagnostic will fit its deadline.

Native core stages explicitly use the nominated cold interpreter, and terminal
readback requires the exact selected environment commitment. Stage launch
deadlines stay within the original clock. An unsuccessful Original stops further
original launches after its process and raw evidence are retained; the missing
remainder keeps the complete release selection failing. Fixed public phase,
PID and remaining-time diagnostics locate delays without authorizing acceptance.

The full required-acceptance workflow derives one Linux auxiliary cell for
each complete public project plus separate Root checks, with four concurrent
jobs and one serial 1,800-second operation per cell. This changes aggregate
scheduling and compute allowance from the former global operation; earlier
failures remain failures. Same-run live collection authenticates every unique
producer attempt and complete original graph. Darwin print, the four Root
host/runtime artifacts, common installed/runtime and full native-format
originals retain their separate owners. Installed cells use three bounded
dependency-aware workers. The `full` reader still requires every host/runtime
obligation, coverage floor and original case limit.

For the [5.3.0 SDK release](../maintenance/release-boundary.md), require
`CI Gate` on the exact `main` commit and explicitly dispatch `sdk-v1`.
It shares the complete installed, export, runtime, coverage and transfer
checks with `full`. Scientific fidelity and Root stress qualification
require their own successful `full` run.

Use the manual **Optional Hardening** workflow for the former complete
infrastructure shards, Python 3.14/3.15 project suites, aggregate coverage,
platform breadth and extended documentation checks. Use the separate manual
**Platform required acceptance** workflow when original source/runtime custody,
native document replay or formal release acceptance is needed. Neither runs
on an ordinary main push. Existing full-suite coverage floors and release
custody requirements remain in those lanes.

Each project's README suggests its next hardening step. Focused CI passing
means the named functional selection passed. It does not close the recorded
exhaustive acceptance or historical measurement gaps. Coverage snapshots are
dated evidence and must be remeasured before promoting them to a current
full-suite claim. An explicit hardening run may still expose those gaps.
