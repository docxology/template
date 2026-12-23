# Root required acceptance

This page describes the default `full` profile. The
[5.3.0 SDK release](release-boundary.md) uses `sdk-v1` and makes no claim
about the four Root host/minor results or native scientific fidelity.

## Reproduce a failure

Select the exact branch in [Platform required acceptance](../../.github/workflows/platform-required-acceptance.yml)
and keep the profile set to `full`. The optional `diagnostic` input selects the
smallest useful run.

| Diagnostic input | Evidence to inspect |
| --- | --- |
| `root-regressions` | Each Linux and macOS Python version runs the coverage workspace, standalone export, resource mirror, isolated TeX and portable Root replay modules twice. Inspect the process records, JUnit XML and both output streams in each `root-regressions-*` archive. |
| `root` | All four original audits, the case policy and combined coverage. The independent Root results job checks ownership and reopens each original. |
| `browser` | Check text, mathematical expressions and Mermaid figures in Chrome. The hosted job logs include separate results for the positive and altered inputs. |
| One public example name such as `template_template` | One fresh [native format observation](../guides/native-format-acceptance.md) for that project. |
| Empty | The entire qualifying workflow. Only this selection can assemble a complete candidate. |

An initial failure remains a failure even when a second invocation succeeds.
If an interpreter exits before it writes JUnit XML, use its original stdout,
stderr and process record. A missing XML file alone cannot distinguish a
timeout from a collection error. The isolated reruns use the same pytest
arguments as the [full lane](../development/root-case-lane-execution.md).
They omit unrelated prerequisites such as the model and Lean compiler.
Full acceptance still prepares every declared prerequisite.

The [regression runner](../../infrastructure/core/testing/root_regressions.py)
derives the expected JUnit identities from the reviewed policy for each module.
It checks each attempt against the entire list. Two reports with the same
missing test both fail. A fresh export may seed multiple mirror tests for the
same project and Git tree. Every test still exercises its own copy, remote
and command line.

Compare timings only after both attempts have the same test identities.
Use `elapsed_seconds` from each process record for its wall time and the
JUnit case times to locate slow fixtures. Adding worker times measures the
total work across runners. For elapsed workflow time, use the start and
finish timestamps instead. A timeout gives a lower bound. Keep the
[module scheduling estimates](../development/root-case-lane-execution.md)
separate from the original deadlines. A slow core module runs intact so its
fixtures and teardown still share the same process. The external fixture
lane can split an expensive module across processes.

When diagnosing coverage, compare the raw file roster with the combined
report. A measured file with no executed branches still counts toward
the 60% threshold. The reader reconstructs the report from the original
per-file branch records, including those with no hits.

The supervisor subtracts admission time before it launches the selected
interpreter. The census and each subsequent lane use the remaining time
from that same launch, including interpreter startup. Readback checks the
launch command, the census cap, each case timeout and sequential elapsed
time. Parallel chunks in a lane count once for the lane's wall time.

The hosted full Root observation gives each platform and Python combination
up to 16,800 seconds (4 hours 40 minutes) for the whole cohort. The four
host/minor cohorts now execute the complete 18,370-node case inventory; the
measured macOS 3.15 core lane alone used 10,379 seconds and the external
fixture lane can add over an hour, so the previous four-hour whole-cohort cap
could not complete a green run. Individual test deadlines still apply. The
workflow reserves additional time for dependency setup, cleanup and evidence
upload.
The PDFium expiry test starts a separate three-minute clock for the actual
runtime admission after the checkout and installation complete.

Each selected interpreter checks the complete original cohort twice. The first
read supplies the case, policy and coverage checks for that interpreter. The
second verifies the written gates, the input files and the interpreter against
the first read. If the evidence changed or the second read failed, provisional
passes become failures. The two reads share no results across interpreters
or attempts.

For portable Root evidence, a reader can reuse a successful reconstruction
only for the same authorized origin, proof and bundle. On each read it checks
the held files, implementation, policy, Source and deliverables again. A
different reader opens and verifies the originals independently.

## Inventory and prerequisites

The source-owned [literal policy](../../infrastructure/config/root-case-policy.json)
binds every collected function, parameter member, source hash and fixture/marker
metadata hash. The Root declaration requires schema 3 and the policy requires
`template-root-case-policy-v3`. It retains Python 3.14 and 3.15 on Linux and macOS,
with platform applicability declared explicitly for each family. Missing tools,
prepared local models, public contract fixtures and external datasets block the
applicable required cells. They do not remove those cells.

The prerequisite inventory declares executable names, real public fixture paths,
installed Python distributions and actual provider environment keys. Private
contract controls use tracked public fixtures; private checkouts and credentials
are not prerequisites. External Requests/FastAPI fixture trees and timeseries
data must be prepared before their original controls can pass. Rendering needs
the declared native tools, including a prepared browser for Mermaid and
`rsvg-convert` for SVG front matter. Ubuntu supplies the converter through
[librsvg2-bin](https://manpages.ubuntu.com/manpages/noble/man1/rsvg-convert.1.html).
The macOS workflow uses [Homebrew librsvg](https://formulae.brew.sh/formula/librsvg). Git clone
revision controls require actual Git 2.51 or newer. The original tests remain
responsible for tool version, daemon, prepared model and rendering behavior.

The four hosted Root jobs install the locked `dev`, `installed-build`,
`active-inference`, `timeseries-bench` and `rendering-pptx` dependency groups,
clone the declared public Requests/FastAPI fixtures through the
existing source-owned fixture helper, and call the existing deterministic
synthetic generator for ten explicitly synthetic time-series fixtures. Synthetic
fixtures are not described as downloaded M4 data. No literal case is removed.
Model daemon/model acquisition requires separate user approval; the workflow
keeps automatic test model pulls disabled and missing models block admission.

The native job also installs `rendering-pptx` explicitly, preserving source
default groups. Its [browser dependency preparer](../../infrastructure/reporting/native_dependency_preparation.py)
reads the exact MathJax 4.0.0 and NewCM font 4.0.0 registry URLs and SHA-512
integrities from the source lock. Finite original download processes and original
archives are retained under `output/readiness/native-dependencies`; the existing
CDN inspector independently checks their package closure. These bytes certify
the pinned offline source assets, not CDN availability. Library version output
is not substituted for the native producer's before/after decoder-byte custody.

The hosted Ubuntu native job prepares LibreOffice, Calibre, Java and ZBar from
the runner's authenticated Ubuntu package repositories, then executes their
actual version commands. See the official [Calibre package inventory](https://packages.ubuntu.com/noble/calibre).
The separate [EPUBCheck preparer](../../scripts/shell/prepare_native_epubcheck.py)
uses the official [W3C EPUBCheck 5.4.0 release](https://github.com/w3c/epubcheck/releases/tag/v5.4.0),
exact 33,093,170-byte archive and pinned SHA-256. It rejects unsafe/duplicate ZIP
members and expanded archives over 64 MiB before extracting into a fresh runner
scratch directory. The native observer receives the actual bundle JAR and
resolved Java runtime `bin/java` paths, retaining its independent engine custody
and original rendering/reader checks. Preparation success does not certify any
native format; the complete original observer still determines those outcomes.

The v3 policy retains the exact authenticated Monid production catalog case in
its full census as `optional-external`, visibly unexecuted and uncertified.
Deterministic local SDK, authentication, request, parsing and error controls
remain mandatory. Only this literal family may use the optional classification;
other obligations cannot be waived through this protocol. Mandatory runtime
selection excludes its production request while full source coverage and original
collection retain the case. An API key does not authorize its execution.

The [official API](https://monid.ai/docs/api/discover) requires an API key for
`POST /v1/discover`; the [pricing documentation](https://monid.ai/docs/guide/pricing)
describes execution prices without establishing a free discovery contract. The
retained review records billing `unverified`, exact provider/operation and
`MONID_API_KEY`. It is historical visibility rather than execution authority;
separate authorization and verified eligibility are needed for a production call.
Required `live-unverified` cases remain blocked by
`unpaid-operation-eligibility-unverified` even when a key is supplied.

The original census producer emits a lossless canonical JSON DAG in a bounded
canonical zlib/base64 envelope. Readback rejects oversized, truncated, corrupt or
trailing streams and verifies exact original DAG size/hash and re-encoding. Deduplication
retains every original observation, literal member, original pytest exit code,
process and interpreter custody. Independent readback expands the authenticated
representation before applying the existing strict original validators. Altered,
cyclic, forward, ambiguous or unused observations are refused. The 64 MiB archive
and expanded observation ceilings remain unchanged.

The [dedicated workflow](../../.github/workflows/platform-required-acceptance.yml)
collects four supported Root host/minor audits, every selected native format
for all public examples, and all project, installed/export and remaining
source-owned obligations. Each literal Root cell has a fixed host/minor owner;
Linux 3.14 owns policy and combined Root branch coverage. A blocked owner remains
blocked even if another audit reports pass. No duplicate gate chooses a winner.
Every original audit must retain its complete declared target inventory. Linux owns
common auxiliary gates; Darwin 3.14 owns both actual macOS gates. The actual
transfer receipt has its own fixed producer. Full original blocked audits remain
bound to the aggregate; ownership never chooses outcomes by status.

Each single-host command in live mode returns 75 when the targets assigned
to other runners remain blocked. The [job check](../../infrastructure/reporting/root_job_outcome.py)
requires that exact command result, zero original and normalized cohort exits,
a current source tree, and a pass for every owned gate. A timeout, interrupted
command, missing receipt, or upload failure fails the job. The independent reader
still examines the available archives. The full workflow requires all four jobs
to succeed before it can publish a candidate.

Hosted Root readback uses a separate versioned portable observation contract.
Original workers observe physical Root identity, exact interpreter and packages,
loaded SDK custody, and every selected runtime provider file before and after
actual cases. No executable distribution is copied. The collector independently
retrieves all four fixed Root artifact IDs through the official API, verifies exact
repository/run/SHA/workflow/archive digests, and admits each confined member's
actual bytes. The candidate header binds this original origin manifest.

The [independent Root report](../../infrastructure/reporting/root_matrix_diagnostic.py)
can run while other jobs are still uploading results. If the artifact count
increases between pages, the report preserves the earlier API responses
and starts the entire listing again under the original deadline. At most
two restarts are allowed. A truncated listing, duplicate ID, failed process
or changed archive remains a failure.

An external exact-SHA handoff supplies a typed expected context. The portable
reader refuses without it, authenticates the complete original evidence closure
against one fixed host/minor artifact, and reconstructs every original command,
census, policy unit, setup/call/teardown outcome, finite timeline and coverage arc
against current source. It does not reopen an original host's filesystem. Current
local readback requires physical identity and selected runtime checks.
One reader decodes the evidence graph once per proof and bundle path and
digest. Each gate still checks the held files, hosted context and source
selection. A missing or replaced snapshot invalidates reuse. A fresh reader
authenticates the archive, walks the graph and reconstructs coverage again.

Sandbox transfer uploads only an independently admitted current Root export with
one-day retention, downloads that exact artifact ID, and verifies actual API
repository/run/SHA metadata and retrieved ZIP bytes. It uses existing read-only
contents/actions scope. It neither publishes a release nor acquires credentials.
The final aggregate independently validates the complete candidate profile and
stages only its referenced public evidence. A failed, blocked or unknown candidate
produces an audit and cannot upload `platform-required-acceptance`. A passed
bundle includes `output/readiness/release-candidate/receipt.json` with exact
`source_commit`. Full admission requires the successful same-repository
run, exact SHA, original artifacts and receipt digest. The SDK profile has its
own receipt and cannot convert an incomplete full run into a pass.

After integrating source changes, regenerate the original complete census and
review/update every changed literal family/member/source/metadata binding.
Recollect once more against the installed final policy before collecting runtime
acceptance. Earlier census bytes cannot be rewritten into fresh execution proof.
