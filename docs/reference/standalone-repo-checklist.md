# Standalone repository conformance checklist

This is the machine-checkable checklist for standalone `docxology/*`
repositories, aligned with `docxology/template` and the public reference
standard [`docxology/template_docxology_public`](https://github.com/docxology/template_docxology_public).
The executable implementation lives in
[`infrastructure.project.standalone_conformance`](../../infrastructure/project/standalone_conformance/AGENTS.md)
and the thin CLI
[`scripts/audit/check_standalone_conformance.py`](../../scripts/audit/check_standalone_conformance.py).

The default profile is available as JSON (valid YAML) with
`--print-default-profile`, and the full machine-readable result is emitted with
`--json`.

## Required vs optional by visibility

| Artifact | Public | Private | Notes |
| --- | --- | --- | --- |
| `README.md` | Required | Required | Must mention `docs/`, tests, license; public adds citation |
| `LICENSE` | Required | Required | OSI-approved; `NOTICE.md`/`COPYING`/`LICENSE.*` accepted when no `LICENSE` |
| `CITATION.cff` | Required | Skipped | CFF 1.2.0 fields: `cff-version`, `title`, `authors`, `license` or `license-url`, `repository-code`, `version`, `date-released` (see the planned CalVer rule below) |
| `CHANGELOG.md` | Required | Required | Keep a Changelog; newest versioned heading matches primary version; `Unreleased` recommended |
| `AGENTS.md` | Required | Required | Working rules; guardrails for secrets, force-push, tags, generated artifacts recommended |
| `CONTRIBUTING.md` | Required | Required | Setup, checks, review and release expectations |
| `pyproject.toml` | Required | Recommended | PEP 621 `[project].version`; `package.json`, `VERSION`, and manuscript `paper.version` are also read |
| `codemeta.json` | Recommended | Recommended | If present, its `version` must match |
| `compliance_profile.yaml` | Recommended | Recommended | Declares profile overrides, exemptions, or not-planned policies |
| `run.sh` | Recommended | Recommended | Convenience check entry point |
| `docs/README.md`, `docs/documentation-index.md`, `docs/repository-standard.md`, `docs/verification.md` | Required | Required | Documentation front door, index, inherited standard, verification commands |
| `docs/guides/*.md` | Required (≥2) | Required (≥2) | Task-oriented guides excluding `README.md` |
| `docs/releases/*.md` | Recommended | Recommended | Release notes |
| `docs/api/` | Required | Required | `README.md` required; `index.md` and `AGENTS.md` recommended; placeholder-only content fails |
| `docs/manuscript/` | Required | Required | `README.md`, `config.yaml`, `references.bib`, valid sources, no unresolved placeholders; or `manuscript.not_planned` with a reason |
| `tests/` | Required | Required | At least one non-empty test file (`test_*.py`, `*_test.py`, JS/TS `.test.*`/`.spec.*`); Bun `test/` accepted |
| `.github/workflows/` | Required | Required | At least one workflow running tests; pinned Actions and locked `uv` are recommended (required when `ci.require_pinned_actions` is true); or `ci.local_only` with a reason |

`tests/` may be replaced by a Bun-standard `test/` directory carrying real test
files. Tests outside `tests/` (root or `scripts/test_*.py`) are reported as a
recommended finding.

## Machine-checkable rules

| Section | Check IDs | Required behavior |
| --- | --- | --- |
| profile | `profile.valid`, `profile.visibility` | `compliance_profile.yaml` must be a valid YAML mapping; visibility is `public` or `private` |
| files | `files.required.<path>`, `files.recommended.<path>` | Required files exist and are non-empty; `LICENSE` may resolve via `NOTICE.md`/`COPYING`/`LICENSE.*`; recommended files warn |
| layout | `dirs.required.<path>` | Required directories exist; `docs/manuscript` skipped when not planned; `.github/workflows` skipped for local-only CI |
| docs | `readme.*`, `docs.guides`, `docs.releases`, `agents.guardrails`, `docs.ignored-shipped-paths` | README mentions docs/tests/license(/citation); ≥2 guides; guardrails recommended; tracked Markdown claiming via ship/track/commit/bundle/distribute wording that an inline-code path is shipped fails when that path is gitignored and untracked |
| api | `api.docs`, `api.placeholder`, `api.index`, `api.agents` | API docs exist and are substantive (no TODO/TBD/placeholder/lorem ipsum); generated index and AGENTS recommended |
| manuscript | `manuscript.location`, `manuscript.path-convention`, `manuscript.config-parse`, `manuscript.paper.title`, `manuscript.paper.version`, `manuscript.authors`, `manuscript.files`, `manuscript.sources`, `manuscript.placeholders`, `manuscript.bibliography`, `manuscript.publication`, `manuscript.publication.release-status`, `manuscript.dir-field`, `manuscript.figures`, `manuscript.render-formats` | Sources live under `docs/manuscript/`; listed files exist inside it; no `{{token}}`/`<<TOKEN>>`; BibTeX contains `@`; legacy root `manuscript/` flagged; `manuscript_dir` and `release_status` recommended; a non-empty `render.formats` mapping whose values are all `false` fails |
| tests | `tests.suite`, `tests.location` | At least `tests.minimum_test_files` non-empty tests; stray tests recommended finding |
| ci | `ci.workflows`, `ci.runs-tests`, `ci.checks-manuscript`, `ci.pinned-actions`, `ci.locked-uv`, `ci.workflow-enabled`, `ci.actions-enabled`, `ci.inherited-workflows`, `ci.local-only` | Workflow exists and invokes tests; checks manuscript/version/API/compliance recommended; SHA-pinned Actions and `uv sync --locked`/`--frozen` and pinned `uvx` recommended; disabled workflows detected with `--check-gh`; inherited auto-close-on-open issue workflows (issues opened trigger, `issues: write`, `issues.update` closing) fail and require removal after provenance review; repository-level GitHub Actions permissions must report `enabled=true` with `--check-gh` (skipped offline/local-only), while disabled workflow states remain `ci.workflow-enabled` |
| versioning | `versioning.primary`, `versioning.format`, `versioning.pyproject`, `versioning.pyproject-metadata`, `versioning.repository-url`, `versioning.uv-lock`, `versioning.package-json`, `versioning.version-file`, `versioning.manuscript`, `versioning.citation`, `versioning.citation.fields`, `versioning.codemeta`, `versioning.zenodo`, `versioning.package`, `versioning.changelog`, `versioning.changelog.unreleased` | One primary version (SemVer `X.Y.Z` or CalVer `YYYY.MM.DD[.N]`); every present source must agree; citation fields required for public; `[project]` license and `[project.urls]` http(s) metadata recommended; when comparable GitHub URLs exist (required), `CITATION.cff` `repository-code` and `pyproject.toml` Repository/Source URLs must match the GitHub origin/profile `repository_url` (Homepage/Upstream ignored); `pyproject.toml` with `[project]` warns when `uv.lock` is missing and verifies a present lockfile with `uv lock --check --offline` |
| links | `links.relative`, `links.generated` | Tracked Markdown relative links resolve, stay inside the repo, and are not root-relative or placeholder targets; missing `output/` targets are generated-only warnings |
| hygiene | `hygiene.local-paths`, `exemptions.valid` | Machine-local `/Users/<name>/` or `/home/<name>/` paths are recommended warnings; exemptions must be valid and unexpired |

### API documentation content

Each Markdown page checked under `docs/api/` needs a body and at least
40 non-whitespace characters. A blank index fails even if the README is
complete. Unfinished notes such as `TODO` and `TBD`, stub phrases, and
unresolved result tokens fail `api.placeholder`.

A link to `TODO.md` can point readers to a backlog. The label and title
still count as documentation. Identifiers such as `placeholder_overview`,
descriptions of a placeholder option and synthetic placeholders, and
code examples of left shifts are valid. To describe the literal `{{TOKEN}}`
syntax, use inline code and name the notation or the values it represents.
Bare tokens and unfinished notes still fail, even when a note is emphasized.
The manuscript and relative link checks run independently.

## Version consistency rules

The primary version is chosen in this order: `pyproject.toml` `[project].version`,
`package.json` `version`, `VERSION`, then `docs/manuscript/config.yaml`
`paper.version`. By default, every other present source must normalize to that value.

- package `__version__` in `src/<package>/__init__.py`
- `CITATION.cff` `version`
- `codemeta.json` `version`
- `.zenodo.json` `version`
- `docs/manuscript/config.yaml` `paper.version`
- newest versioned `CHANGELOG.md` heading (excluding Unreleased)

For a nonstandard license outside the SPDX list, CFF 1.2.0 supports a
top-level `license-url` in place of `license`. Link directly to the license
text. The offline audit checks the URL syntax and the schemes in the
[CFF schema](https://github.com/citation-file-format/citation-file-format/blob/1.2.0/schema.json)
without fetching the document. Omit `license` entirely when using this
alternative. An empty field does not qualify.

For planned calendar versions, use the exact first version heading
`## [2026.12.29] (planned)`, substituting the primary `YYYY.MM.DD[.N]`
version. Keep this heading outside examples and HTML comments. A public
`CITATION.cff` may omit only `date-released` when its version agrees and
the software has no DOI, release claim or second heading for that version.
Keep historical releases under their own headings. At publication, replace
`(planned)` with the actual release date and set `date-released` in the
citation. Published editions and SemVer versions still require the field.

Normalization strips surrounding whitespace and a leading `v`. Only the
explicit `--respect-mirror-publications` policy allows a different released
version on an unreleased Template mirror. The package, manuscript, intended
version and changelog must still agree on the development version.

The auditor can recognize exported `codemeta.json` and `.zenodo.json` for
`publication.last_published_version` when the mirror, export and DOI records
agree. On a public Template exemplar with the planned CalVer heading above,
`CITATION.cff` can identify that same released edition only when both JSON
records qualify. Its actual `date-released` is required and cannot be later
than the planned date. A released CalVer must precede the development
version, including its revision. Keep the historical version, release date
and DOI identities together. Software DOI identifiers must refer to the
concept or the cited version. A preferred article citation and references
can have their own DOIs.
The export, publication inventory and generated
`STANDALONE.md` must agree with the cited records.

Keep public citation and publication YAML unambiguous. Duplicate identity
keys, including conflicting values inherited through YAML merges, fail
validation. Unrelated rendering defaults can still use YAML merges.

A standalone installation may have removed the bundled SDK from its two
inventories and moved its manuscript under `docs/manuscript/`. When these
changes are already recorded in Git, the maintainer can opt in to the
[publication history check](../../infrastructure/project/standalone_conformance/publication_history.py).
Keep the original inventory digests. Review the four existing commit IDs
and track them in a separate `.template-publication-history.json` record
with exactly these fields.

| Field | Required evidence |
| --- | --- |
| `schema_version` | `template-publication-history/1` |
| `release` | Commit of the published `v<edition>` tag, preserving the edition's original spelling |
| `publisher` | Ancestor of the installation change containing the complete publisher export |
| `projection` | Direct child that removed exactly the `_template_resources/` inventory entries |
| `guide` | Most recent committed installation guide whose publication block maps the original manuscript link to `docs/manuscript/config.yaml` |

Use full 40-character Git commit IDs. Retain the release tag and history in
the audit checkout. The auditor reads local Git objects with lazy fetching
disabled. A shallow checkout or missing tag cannot establish this exception.
The three release sidecars must match the tag and publisher bytes. The
auditor checks every original managed file and mode, compares both derived
inventories with their retained Git blobs and requires the entire current
guide to match its declared commit. Only the manuscript path may change
inside its generated publication block. A revised guide needs a renewed
review. This evidence does not change the installation projection or grant
release authority.

An older export may have used the metadata modification date as the
software publication date. Before correcting it, review the actual GitHub
release, the linked Zenodo version record and the original tag. Keep the
existing inventories. An approved correction can use a separate
[`template-release-evidence/1` profile](../../infrastructure/project/standalone_conformance/edition_evidence.py).
The tracked `.template-release-evidence.json` has these fields.

- `schema_version` identifies this profile. `release`, `publisher`,
  `projection` and `guide` identify the tagged commit, original publisher
  export, latest committed inventories and current standalone guide.
- `github` records the exact `tag_name`, `html_url` and UTC `published_at`.
- `zenodo` records `doi`, `version`, `publication_date` and the related
  identifier for that GitHub release under `release`. Preserve a year-only
  deposit date. The software date comes from the GitHub release.

This profile verifies the complete publisher and installed inventories.
They may be the same commit. Both must retain all bundled SDK entries.
The current CodeMeta and Zenodo descriptors must match the publisher.
Only the later `date-released` line in the exported citation may change,
and the corrected date must agree with the GitHub release and the tag.
This profile cannot be combined with the resource removal profile.

For repositories requiring a complete new installation inventory, set
`installation` to `reindexed` and retain the previous inventory commit as
`projection`. The additional proof file must be covered by the new
inventory. Verify the complete new snapshot at its own commit. A staged
change alone cannot prove this case. Preserve the original publisher and
all prior installation entries, including bundled SDK hashes.

Treat this as an offline consistency check. The mirror controls the files
and their hashes. Verify the original export and deposit independently
before relying on the publication identity.

## Machine-readable profile and exemptions

`compliance_profile.yaml` in a target repository is merged over the default
profile. Example:

```yaml
# compliance_profile.yaml
visibility: public                # public (default) or private
required_files: [...]             # optional full override of the default list
required_directories: [...]
recommended_files: [...]
manuscript:
  root: docs/manuscript
  config: docs/manuscript/config.yaml
  bibliography: docs/manuscript/references.bib
  not_planned: false              # true requires not_planned_reason
  not_planned_reason: ""
api_docs:
  directory: docs/api
  readme: docs/api/README.md
  generated_index: docs/api/index.md
  agents: docs/api/AGENTS.md
ci:
  local_only: false               # true requires local_only_reason and skips workflow checks
  local_only_reason: ""
  require_pinned_actions: false   # true promotes ci.pinned-actions to required
links:
  exclude: ["docs/_generated/"]
  generated_prefixes: ["output/"]
exemptions:
  - id: files.required.LICENSE
    reason: "License documented in NOTICE.md (zoas parity)"
    expires: "2027-01-01"         # optional; expired exemptions fail exemptions.valid
```

Exemption IDs match a check ID exactly or use a trailing `*` prefix (for
example `files.recommended.*`). Every exemption needs a non-empty reason; an
expired or malformed exemption remains a failure through `exemptions.valid`.
Exempted failing checks report `status: "skip"` with the reason and original
detail retained.

## Legacy exceptions made declarative

- **License in `NOTICE.md`** (for example `zoas`): the checker accepts
  `NOTICE.md` containing license terms; an explicit `files.required.LICENSE`
  exemption records the rationale.
- **Data-only repository without CI** (for example `anchors`): set
  `ci.local_only: true` with a non-empty `local_only_reason`; CI checks become
  `skip` rather than failures.
- **Scaffold without a manuscript** (for example a new software package): set
  `manuscript.not_planned: true` with a non-empty `not_planned_reason`; the
  manuscript files/directory checks become `skip`.
- **Private repository**: run with `--visibility private` or set
  `visibility: private`; `CITATION.cff` and its public citation checks are
  skipped while docs, manuscript, tests, versioning, and CI still apply.
- **Non-Python stacks**: override `required_files` in the profile and document
  the equivalent manifest (for example `package.json`); the checker still reads
  every present version source.
- **npm calendar versions**. [npm](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/#version)
  follows [SemVer](https://semver.org/spec/v2.0.0.html), which disallows leading
  zeroes in numeric components. Keep the canonical date (for example
  `2027.01.02`) in pyproject.toml, the changelog, citation and manuscript.
  Put `2027.1.2` in package.json. To require this mapping in the checker,
  declare both fields in `compliance_profile.yaml`.

  ```yaml
  versioning:
    scheme: calver
    package_json_format: npm
  ```

  This profile supports one version per day. Use a commit SHA to distinguish
  builds on the same day. A missing package, different date or additional
  component fails validation. Other profiles retain literal version matching.

## Running the audit

Single repository:

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --json --output output/conformance.json
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --strict
```

Fleet directory of checkouts directly under one base:

```bash
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --json
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --json --output output/fleet-conformance.json
```

Use `--require-calver` to check a planned development version against a real
calendar date in `YYYY.MM.DD[.N]` form. Generic audits still accept semantic
versions. See [version consistency rules](#version-consistency-rules) for the
`--respect-mirror-publications` exception and the
[auditor documentation](../../infrastructure/project/standalone_conformance/README.md).

Optional remote workflow state (requires authenticated `gh` and a GitHub origin
or `repository_url` in the profile):

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --check-gh
```

`--check-gh` adds online-only checks: `ci.workflow-enabled` (disabled workflow
states) and `ci.actions-enabled` (repository Actions permissions must report
`enabled=true`). Offline/local-only runs skip `ci.actions-enabled` rather than
failing it.

Exit codes: `0` all required checks passed (with `--strict`, no recommended
warnings); `1` required failures (or warnings under `--strict`); `2` invalid
usage or `--as-of`. An empty fleet is never a vacuous pass (`ok: false`).

## Published CI template

[`standalone-ci-template.yml`](standalone-ci-template.yml) is the published
workflow template for standalone repositories. It defines the checkout,
locked `uv` setup, test run, and conformance audit steps with SHA-pinned
Actions; copy it into a target repository's `.github/workflows/` and replace
the SHA placeholders and path selectors with the repository's own values rather
than pinning mutable tags.

### No-CI / Actions enablement / branch protection checklist

- Enable GitHub Actions at the repository level and set Actions permissions so
  workflows may run; verify with `--check-gh` so `ci.actions-enabled` reports
  `enabled=true`.
- Require SHA-pinned third-party Actions (`owner/action@<40-hex-sha>`), not
  mutable tags or branches.
- Require status checks and pull-request review on the default branch; do not
  grant admin bypass for routine changes.
- If a repository genuinely has no CI, declare `ci.local_only: true` with a
  non-empty `local_only_reason` and document the manual verification commands
  in `docs/verification.md`.
- Report Actions budget blocks (spending limits, quota failures) explicitly
  rather than hiding them, masking them as local-only, or disabling the
  conformance gate.

## Archive-only repositories

Archived repositories still satisfy the retained-rights and documentation
metadata contract. Follow
[`ADR 007 — archive-only standalone repositories`](../architecture/adrs/007-archive-only-standalone-repositories.md):
declare `ci.local_only: true` with a reason and `manuscript.not_planned: true`
with a reason in `compliance_profile.yaml`, retain the required license/rights
and documentation metadata (`LICENSE`, `README.md`, `CITATION.cff` where
required, provenance/rights records), and have the repository owner archive the
repository on GitHub once the archive state is recorded.

## Migration and adoption

See the phased migration guide
[`docs/guides/standalone-repo-conformance.md`](../guides/standalone-repo-conformance.md)
for the audit-first rollout, non-destructive stub generation
(`--write-stubs`/`--fix`), CI wiring, and fleet-batch workflow.

## See Also

- [`docs/guides/standalone-repo-conformance.md`](../guides/standalone-repo-conformance.md)
- [`scripts/audit/README.md`](../../scripts/audit/README.md)
- [`infrastructure/project/standalone_conformance/AGENTS.md`](../../infrastructure/project/standalone_conformance/AGENTS.md)
- [`docs/reference/standalone-ci-template.yml`](standalone-ci-template.yml)
- [`ADR 007 — archive-only standalone repositories`](../architecture/adrs/007-archive-only-standalone-repositories.md)
- [`docxology/template_docxology_public`](https://github.com/docxology/template_docxology_public)
