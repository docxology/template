# Release boundary

The root package metadata declares **5.3.0**, published on 2026-12-20 as the
[v5.3.0 GitHub release](https://github.com/docxology/template/releases/tag/v5.3.0)
and archived under [Zenodo version DOI 10.5281/zenodo.25434716](https://doi.org/10.5281/zenodo.25434716)
in the [software series 10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351).
Full scientific and stress qualification remains open in issues
[#530](https://github.com/docxology/template/issues/530) and
[#531](https://github.com/docxology/template/issues/531).
This minor release coordinates the Root SDK and all 25 canonical exemplar
compatibility bindings while preserving each project's own versions,
published identifiers and provider declarations. The
[5.3.0 notes](../releases/v5.3.0.md) describe the changes to rendering,
verification and runtime diagnostics. The earlier
[5.2.0 preparation](../releases/v5.2.0.md) and
[5.1.0 preparation](../releases/v5.1.0.md) retain their historical records.

**Final metadata must precede expensive release evidence.** Freeze the final
implementation, dependency locks and authored release materials. Run the
Source-owned publication producers in current provider order. Current Source
regenerates all 25 canonical public scopes in `refresh` mode. Canonical Stage 02
precedes the refresh for Pitch, Autoresearch, Code, Search and Template. Unchanged-output
rebinds require explicit `rebind-only` mode. Derive the exact plan from tracked
ownership. Require the unchanged all-project
exemplar-config guard and both strict publication audits on the committed tree.

Measure genuine release-profile coverage for all 25 canonical exemplars at
committed Source `C` after the initial publication outputs settle. While `HEAD`
remains `C`, import the actual measured literals and regenerate their
provenance and counts. Commit the import
as `D`. Regenerate outputs that consume the imported measurements through
their real Source-owned producers, then review and commit that delta as `Q`.
Use `Q = D` only when no dependent output changes are required. Compare all
25 project input hashes and the Active Inference measurement-support hash
against the original measurements at `C`. Remeasure any affected inputs after
their Source settles.

Dispatch the coordinated publication workflow from exact Source `Q` with
`source_sha=Q`, the declared `expected_version` and explicit `rebind-only` mode.
It produces report-only candidate `E`. Each original Stage 4 call must preserve
its output fingerprint. The mode excludes analysis, rendering fallback and
compiled-manuscript changes. If it refuses, preserve the failure, perform an
explicit real refresh, and remeasure affected inputs. Require the unchanged
all-project exemplar-config guard and both strict publication audits on the
resulting committed tree. See the [publication refresh guide](publication-refresh.md).

## SDK release and independent full qualification

Land reviewed outputs through pull requests and compare the merged tree
with the tested tree. Require a successful `CI Gate` for that exact `main`
commit. Recheck the config guard and both strict publication audits on the
committed tree and again at the matching tag.

The [acceptance workflow](../../.github/workflows/platform-required-acceptance.yml)
has two profiles. Select `sdk-v1` explicitly for the 5.3.0 SDK release.
The shared `common-original` job must supply every original observation
for the 153 SDK gates.

| Evidence | Required observations | Gates |
| --- | --- | ---: |
| Installed packages | Root and 25 exemplars on Python 3.14 and 3.15, 52 installed cells | 26 |
| Exports | One verified export for each of those 26 packages | 26 |
| Runtime tests | Each exemplar on both supported minors | 50 |
| Coverage | Corresponding measurement for each runtime cell | 50 |
| Transfer | Upload and retrieve the same Root export by artifact ID, then verify the bytes | 1 |

Both installed cells must pass for each installed gate. Missing, failed or
stale evidence blocks the SDK handoff. Keep the original receipts, successful
run ID, attempt, exact artifact ID and logical receipt SHA-256 together.
The tested Root wheel and final source distribution must match the admitted
source. The release workflow checks the manifest and all four assets.

The default `full` profile retains the entire
[Root and platform qualification](root-required-acceptance.md), including
Linux and macOS Root execution, native document fidelity and auxiliary
obligations. The complete collector requires every original gate and the
authenticated, indexed `platform-required-acceptance` artifact set. Its
`candidate-index.json` binds `output/readiness/release-candidate/receipt.json`
and the ordered `platform-required-acceptance-shard-NNNN` archives. Preserve
these and their original API metadata before expiry. A rebuilt archive or
an SDK receipt cannot establish full qualification. The
[5.3.0 limitations](../releases/v5.3.0.md#scope-and-known-limitations)
record the unresolved results from the earlier run.

Preserve `v5.0.0`, `v5.0.1`, `v5.0.2`, `v5.3.0` and all earlier tag identities,
notes, artwork and original evidence. The retained `v5.0.2` tag receives no
retroactive GitHub Release. A fresh authenticated GitHub observation on
2026-11-05 found
[5.0.0](https://github.com/docxology/template/releases/tag/v5.0.0) as the latest
published GitHub Release and no GitHub Release at `v5.0.2`; that historical
observation predates the 2026-12-20 publication of `v5.3.0` recorded below.

Publication is create-only. The workflow checks every release page, including
drafts, and compares the remote annotated tag object with the accepted
checkout before preparing assets. It repeats both checks before draft
creation. The GitHub request omits `target_commitish` because GitHub uses the
existing tag for source, and an explicit older workflow revision can require
additional permissions. The workflow rechecks the annotated ref after
creation and immediately before and after publication. Coordinate tag writes
with the publisher because GitHub performs the ref read and release mutation
as separate operations.

The workflow retains `verified-release-assets-<run>-<attempt>` for 14 days
before creating a draft. It contains the four admitted assets, the exact
release notes, and `custody.json` with the tag object, accepted source commit,
workflow commit, SDK handoff tuple, and notes and manifest digests. The run
summary records the artifact ID, its separate archive digest, and the new
release ID when draft creation succeeds. The workflow uploads only to that
draft ID, then downloads its four assets by numeric asset ID. The installed
receipt, sealed manifest and exact bytes must agree before publication.
The same IDs are checked again before publication and the public downloads
are verified without credentials.

If publishing stops, first establish the current tag and release state.
Retrieve the artifact from the exact workflow run and attempt that completed
admission, sealing and upload. Check its reported ID and archive digest,
the custody record against the original SDK acceptance, and the notes and
four asset hashes. For a draft, use the ID from the original create response
in the run summary. Confirm you are the sole authorized publisher and use Git
to verify the remote tag still points to the admitted tag object. Compare the
uploaded assets with the admitted bytes. Upload only missing names from the
verified bundle. A maintainer can publish that verified draft or
create one if the provider confirms there is no release. Preserve a draft
with ambiguous ownership, unfinished assets or byte mismatches for review. Revalidate the tag,
owned draft and uploaded bytes before publishing and verify the public bytes
and any authorized archive afterwards.

## Retrying a qualification profile

For another qualification attempt, dispatch the entire
[required acceptance workflow](../../.github/workflows/platform-required-acceptance.yml)
with the same profile on the intended final revision. Check the run's head SHA.
Preserve the prior attempt and its failure evidence.

The Linux document store is bound to the commit, run ID and attempt number.
If preparation succeeded, a failed-jobs-only rerun can receive the old
artifact ID while the restarted consumers require the new attempt number.
A refusal at **Verify the exact same-attempt Linux preparation artifact**
then occurs before the affected tests run. Check both the producer's
artifact name and the consumer's original step results before attributing
a failure to the project. Never rename a snapshot or reuse evidence across
attempts. This guidance applies to qualification only. Follow the separate
create-only procedure for an in-flight release.

## External archival consent

This repository's active GitHub release-to-Zenodo integration automatically
archives public GitHub releases ([Zenodo documentation](https://help.zenodo.org/docs/github/archive-software/github-upload/)).
Publishing is therefore external archival, not merely an asset upload. Obtain
explicit authorization for that side effect as well as satisfying every
verification, policy and review gate. Do not disable the hook or consume another
operator's pending approval to force progress; source integration and native
qualification alone do not authorize publication.

## Historical 5.0 release train

The 5.0.2 preparation declared the **5.0.2** release. Its changelog and
release notes record the release intent, and `5.0.2` supersedes `5.0.1` for
rendered-provenance and release-note provenance. **The tag must be cut at a commit
whose tree equals the verified tree**: both publication gates, run on the committed
tree with a clean index before the merge, must pass again at the revision the tag
names. Three tags are named here. The `v5.0.0` tag is cut at
`e932a5d2a4f5c75f354352b43e54039eac9f63cf` (annotated
`9829f410cf1d4edddcefb5374363f11ef366044d`), which is the merge of its
release-train pull request; its in-tree copy of `docs/releases/v5.0.0.md` names
`c5af32a18560ca12267484b182a94b826b47cf47` as the tagged commit, which is false:
that is the `#215` merge, an intermediate release-train merge 44 commits before
the tag. The tag is not moved and not re-cut. The `v5.0.1` tag is cut at
`3617740049de0f146329c5222a62b41494ca2203` (annotated
`c6aae549c334b0ee55a153e5b85c27278b70dd35`), the merge of the release train that
carries the corrected note and the fail-closed release-notes tag-commit check
that refuses that defect; the root release contract passes at that revision, and
so does the repository's required `CI Gate` on the same commit — but its rendered
receipts were stamped two commits upstream, so both publication gates fail on the
tag's own tree, and `5.0.2` supersedes it. That tag is not moved and not re-cut
either. The corrected note in this tree and the check that refuses the defect are
what to read; see [the 5.0.1 notes](../releases/v5.0.1.md) and, for that release,
[the 5.0.2 notes](../releases/v5.0.2.md).

**The hosted required-acceptance lane has not run at the `v5.0.1` revision**, and
ordinary CI is not that lane, so none of the acceptance, handoff or publication
steps below may be treated as satisfied: the tags record released revisions,
not an accepted candidate. Everything downstream of acceptance in this document
therefore remains an outstanding requirement rather than a description of what
happened.

The coordinated release transaction moved the root SDK, all 25 exemplar SDK
requirements and their `[tool.template].platform_version` bindings from the
unpublished 4.5.0 preparation to 5.0.0 while retaining exemplar own versions; the
exemplar `manuscript/config.yaml` publication `platform_version` fields moved with
their tracked publication copies in the same change, and the fifteen exemplars
that track a publication copy were re-rendered and re-receipted, so every
exemplar's rendered provenance binds the released bytes. The same transaction then
moved those bindings from 5.0.0 to 5.0.1, again with the tracked publication copies
re-rendered and the receipts rebound. It then moved them from 5.0.1 to 5.0.2 under
the same rule: the fifteen exemplars that track a publication copy were re-rendered
and re-receipted, and the other ten were rebound to unchanged output bytes. Historical 5.0.2
release guidance is in [the 5.0.2 notes](../releases/v5.0.2.md).
The existing `v4.4.0` tag remains bound to its failed candidate and is not reused.
Final release-intent metadata must be included in the exact revision submitted
for release acceptance.

Earlier unpublished candidate notes remain historical records. The earlier
recorded root release is `3.8.0` / `v3.8.0`; its original publication evidence is
retained in [subsystem history](subsystem-status-history.md). Historical
standalone release entries do not version the root package.

## Tag-only milestones

`v4.3.0` and `v4.4.0` are retained as **tag-only milestones**. Each tag marks a
prepared candidate revision, and each versioned note remains the record of that
preparation, but neither owns a GitHub Release and neither will be backfilled.

This is a recorded disposition, not an outstanding task. Creating a retroactive
release for either tag would publish preparation notes as if they were acceptance
records and would misstate what was verified at the time. `v4.4.0` stays bound to
the candidate that did not pass required acceptance; `v4.3.0` stays bound to its
metadata-preparation revision. Neither tag is moved, deleted or reused, and the
historical publication record retained here remains `3.8.0` / `v3.8.0`; the current
GitHub Release observation is recorded above.

## Preparing and publishing the 5.3.0 SDK

For the metadata preparation in step 1, use
`uv run --no-sync --offline python scripts/maintenance/coordinated_release.py --repo-root . plan --from-version <current> --to-version <next-patch>`.
Patch remains the default. For an explicit minor release, use
`... plan --from-version <current> --to-version <next-minor>.0 --release-kind minor`.
For a semantic minor release, the major stays fixed, the minor increments
once and patch becomes zero. The planner rejects skipped minor versions.

To prepare a calendar edition, explicitly select
`... plan --from-version <current> --to-version YYYY.MM.DD --release-kind calendar`.
Supply a real Gregorian day with a four-digit year from 2000 onward and
two-digit month and day. The planner can move a semantic SDK at major 4
or later to a calendar edition. Once the SDK uses calendar versions, every
subsequent plan must select a strictly later day. The planner never infers
the day from the local clock.

Calendar planning preserves the exact source version. The distribution
gate still requires a canonical Python package identity. For example,
Hatchling 1.32.4 records `2027.01.02` in package metadata but uses
`2027.1.2` in wheel and source archive filenames. A day that requires
this normalization remains blocked for distribution until filename,
retrieval and installed-package checks can verify both representations.
Do not edit the reviewed version or rename built files to bypass a gate.

Each plan binds the selected kind. Check and apply reconstruct the plan,
preserve exemplar versions and third-party locks, and require the same
follow-up evidence. Metadata preparation does not authorize publication.
Review the canonical JSON and its SHA-256. Run `check --plan <plan>`, then run
`apply --plan <plan> --reviewed-sha256 <sha256> --journal <path>` with a fresh
private journal outside the checkout.
The transaction binds package/lock inputs and every canonical manuscript
publication binding. It preserves exemplar own versions and third-party lock
records, and retains exact compensating rollback bytes. Concurrent metadata
writers are unsupported; stale inputs or foreign rollback edits are refused.
Executable version guards and authored documentation must also be reconciled
before the final Source freeze. The command creates no tag, release or acceptance.

1. Finish scoped implementation and independent review. Resolve the intended
   root version, each exemplar's own version/DOI metadata, dependency locks,
   release notes and final changelog wording before expensive acceptance.
2. Generate required publication outputs with their source-owned producers in
   provider dependency order, then freeze the final authored and generated bytes.
   Check all frozen projects in the prepared environment.

   ```bash
   uv run --no-sync --offline python scripts/audit/check_exemplar_configs.py
   uv run --no-sync --offline python scripts/audit/check_publication_outputs.py \
     --all-public --strict --jobs 4 --receipts output/readiness/publication-gate
   uv run --no-sync --offline python -m infrastructure.validation.cli publication-audit \
     --all-public --strict --rendered --format json
   ```

   Strict mode blocks both errors and findings requiring review. Retain one
   publication gate receipt per audited project. Source or output changes
   require fresh evidence. The [installed matrix](../development/installed-wheel-matrix.md)
   retains both Python minors and the exact locked dependency hashes.

3. Once the final `main` commit passes `CI Gate`, set `CI_RUN_ID` to its push run ID and select the SDK profile.

   ```bash
   gh workflow run platform-required-acceptance.yml --repo docxology/template \
     --ref main -f profile=sdk-v1 -f ci_run_id="$CI_RUN_ID"
   ```

   Check that the successful run belongs to this repository and the expected
   SHA. Set `ACCEPTANCE_RUN_ID` to its numeric ID and `ACCEPTANCE_ARTIFACT_ID`
   to the ID of `sdk-release-acceptance-<run>-<attempt>` from that attempt.
   Set `ACCEPTANCE_RECEIPT_SHA256` to the SHA-256 of the logical receipt
   `output/readiness/sdk-release/receipt.json`. The archive digest is a
   separate integrity check. Retain the original artifacts before expiry.

4. Create the annotated `v5.3.0` tag only after SDK qualification succeeds.
   Check that the remote annotated tag dereferences to the accepted SHA.
   Set `RELEASE_TAG=v5.3.0` and `RELEASE_COMMIT` to that SHA. Dispatch the
   reviewed release workflow from `main`. It checks out the fully qualified
   tag ref and verifies the annotated tag, expected commit and SDK handoff
   before it builds any assets. A release runner repair can therefore be
   reviewed and merged while retaining the qualified tag.

   ```bash
   gh workflow run release.yml --repo docxology/template --ref main \
     -f tag="$RELEASE_TAG" -f expected_tag_commit="$RELEASE_COMMIT" \
     -f acceptance_run_id="$ACCEPTANCE_RUN_ID" \
     -f acceptance_artifact_id="$ACCEPTANCE_ARTIFACT_ID" \
     -f acceptance_receipt_sha256="$ACCEPTANCE_RECEIPT_SHA256"
   ```

   A matrix subset, ordinary CI result, later commit or unverified rebuilt wheel
   cannot substitute for this tuple.
5. Verify the public release, downloaded asset hashes, publication identities,
   licenses and URLs. Check that Zenodo archived the same version and tag
   under [software concept DOI 10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351).
   Confirm the new version DOI resolves to the record for that tag before
   reporting archival or refreshing publication records.

### Published v5.3.0 SDK record (2026-12-20)

- Annotated tag `v5.3.0` object `f353e3b3b7b7abb7088ec285ff5c11c7e2ab26da`
  resolves to the signed merge commit
  `bf588f76162b36a49b85047b1ec0847d3cc638a1` of PR #532 (tree
  `ec0c45e062424da11c6ff6b8c4764574b48e443b`). GitHub reports the commit
  signature verified. [CI run 50178072742](https://github.com/docxology/template/actions/runs/50178072742)
  passed 37 jobs and `CI Gate`. [SDK acceptance run 50180756262](https://github.com/docxology/template/actions/runs/50180756262)
  passed all 153 `sdk-v1` gates with artifact `17184824300` and logical receipt
  SHA-256 `13c715f93829b95b06cf861d8a1a3e9149515e0fd859b2f936299e3d43825296`.
- The [GitHub release](https://github.com/docxology/template/releases/tag/v5.3.0)
  was published at `2026-12-20T01:18:22Z` with four verified assets: wheel
  `a772ae6957638d56200b4aa62738b68d7f070a201f66e071d6646d7afac75d9f`,
  source distribution `753b19d0280f405c07cbc155cd31e45364842ae005993b42898bb84ebe161356`,
  asset manifest `8b02ec7c88863ffa680d8324d61f0ae373630baf56727039138e84ece33b9ca2`,
  and overview image `7c83f4ab63497c7e618b865cc67f8c7ee2a399e14a3c1ff044a92b17d8464fef`.
  [Release workflow run 50561377627](https://github.com/docxology/template/actions/runs/50561377627)
  passed every verification step through the admitted-asset recheck; GitHub
  denied draft creation by the Actions credential at the create step. The
  maintainer publisher published the same sealed assets under the GitVault
  repository lease and verified all four public assets afterwards.
- Zenodo archived the release as record `25434716`, version DOI
  [10.5281/zenodo.25434716](https://doi.org/10.5281/zenodo.25434716), under the
  software series DOI [10.5281/zenodo.16903351](https://doi.org/10.5281/zenodo.16903351).
  The record's archive is 188,310,480 bytes with SHA-256
  `74f8d9da62ce7463340c2a24e96286b7c51f6b764a2b854f26a4862b71fd757d`
  (MD5 `3811ab9e0760a18aaae80d52e6bbcebd`), and its 9,863 file entries matched
  the tagged Git archive.
- The release remains an SDK release. Full scientific and stress qualification
  is unresolved in issues [#530](https://github.com/docxology/template/issues/530)
  and [#531](https://github.com/docxology/template/issues/531).

Final changelog metadata describes the intended release. It cannot prove that a
tag, release or external publication exists. No release, tag, or external
publication is created by local verification.
See [`TO-DO.md`](../../TO-DO.md) for the remaining external release action and
[`docs/guides/publication-runbook.md`](../guides/publication-runbook.md) for
provider-specific publishing steps.

## Development checkpoint

Work on the current acceptance adapters may be committed on a development branch
while acceptance remains incomplete. Such a checkpoint preserves reviewed source
and focused regression checks; it is not a candidate acceptance receipt or a
release authorization. Missing evidence remains blocked in the profile
that requires it. Report SDK acceptance, full qualification, GitHub
publication and Zenodo archival separately.

## Inspect the current state

For the full profile, read existing local evidence after preparing the
locked environment. This dashboard cannot authenticate the `sdk-v1` handoff.

```bash
uv run --no-sync --offline python -m infrastructure.reporting.release_readiness \
  --repo-root . --profile candidate --strict --format markdown \
  --readiness-receipt output/readiness/release-candidate/receipt.json
```

Use `--format json` for automation and `--profile released` for the additional
publication requirements. Strict exits are `0` pass, `1` failed, `75` blocked and
`2` unknown. The command launches no acceptance lanes and contacts no provider.
It checks the selected receipt against current local source/artifact bytes;
historical coverage and pipeline summaries remain informational.

A serialized receipt cannot create the live native reader operation required for
full admission. The installed original/reader workflow described in
[`installed-wheel-matrix.md`](../development/installed-wheel-matrix.md) supplies
that operation. A dashboard's blocked state does not replace that workflow or
authorize a tag. Root release, standalone publication and retrieved-asset
verification retain their own outcomes and evidence.

For quick feedback, use the focused checks for the changed subsystem first.
Run the complete selected profile after freezing source and outputs. A
rendered-provenance receipt binds its exemplar's sources, configuration and the
tracked stage implementation under `infrastructure/` and `scripts/`, so editing
either tree invalidates it: re-run that exemplar's producers before the strict
gate instead of relabelling the receipt. Reuse
verified immutable dependency downloads; keep prepared runtimes separate from
accepted results. The CI document action uses `converter` only for ordinary
project cells that need converters, while infrastructure and full acceptance
retain native preparation. Each profile requires its full roster and coverage floors.
