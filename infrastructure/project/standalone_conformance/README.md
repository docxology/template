# standalone_conformance — Quick Reference

Machine-checkable conformance audit for standalone docxology repositories.

**Quick Reference:** [Checklist](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md) |
[Migration guide](https://github.com/docxology/template/blob/main/docs/guides/standalone-repo-conformance.md) |
[CI template](https://github.com/docxology/template/blob/main/docs/reference/standalone-ci-template.yml) |
[Archive-only ADR](https://github.com/docxology/template/blob/main/docs/architecture/adrs/007-archive-only-standalone-repositories.md) |
[CLI](https://github.com/docxology/template/blob/main/scripts/audit/check_standalone_conformance.py)

## Modules

| Module | Purpose |
| --- | --- |
| [`models.py`](models.py) | Report schema, `Check` / `ExemptionRecord`, status and score helpers |
| [`profile.py`](profile.py) | Default public/private profiles, YAML profile merge, exemptions |
| [`metadata.py`](metadata.py) | Metadata readers for version, citation, codemeta, Zenodo, changelog, manuscript config, tracked Markdown |
| [`published_sidecars.py`](published_sidecars.py) | Offline checks of the last published edition on exported mirrors |
| [`checks.py`](checks.py) | Single-repository and fleet audit orchestration |
| [`checks_content.py`](checks_content.py) | File, layout, docs (including `docs.ignored-shipped-paths`), API, placeholder content checks |
| [`checks_runtime.py`](checks_runtime.py) | Tests, CI (including `ci.inherited-workflows` and `ci.actions-enabled`), links, and hygiene checks |
| [`checks_repository.py`](checks_repository.py) | Repository metadata, lockfile, rendering, and shipped-path checks |
| [`checks_manuscript.py`](checks_manuscript.py) | Manuscript contract (`manuscript.render-formats`), version consistency, `versioning.pyproject-metadata`, `versioning.repository-url`, and `versioning.uv-lock` |
| [`edition_evidence.py`](edition_evidence.py) | Reviewed correction to the software release date in a historical export |
| [`publication_history.py`](publication_history.py) | Verification of a resource-only projection of a publisher's frozen mirror inventory |
| [`links.py`](links.py) | Relative Markdown link checks |
| [`remote.py`](remote.py) | Optional GitHub Actions workflow-state and repository Actions-permissions checks via `gh` |
| [`formatting.py`](formatting.py) | JSON/Markdown formatters |
| [`stubs.py`](stubs.py) | Non-destructive migration stub writer |

## Commands

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo . --json
uv run python scripts/audit/check_standalone_conformance.py --repo . --strict
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --require-calver --json
uv run python scripts/audit/check_standalone_conformance.py --repo . --write-stubs
uv run python scripts/audit/check_standalone_conformance.py --print-default-profile
```

### Fleet and release policies

Fleet discovery includes a real Git checkout named `.github` and skips other
hidden directories and symlinks. Each audit reads one filtered Markdown
inventory for links, local paths and shipped file claims. A successful Git
query with zero results means there are no tracked Markdown files. Standalone
source directories outside their own Git checkout use filesystem discovery.

The [planned CalVer rule](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md#version-consistency-rules)
applies to both audit scopes. The citation must parse as YAML and match the
primary version. A software DOI, an existing release for the same edition or
a conflicting publication record keeps the public date requirement in force.
A DOI in a cited reference belongs to that work.

Both `--repo` and `--fleet` accept these options independently.

- `--require-calver` checks a real calendar date in `YYYY.MM.DD` form with an
  optional numeric revision, such as `2026.12.29.1`. It checks each supported
  source package's literal `__version__`, the manuscript edition, any declared
  intended release version, and present version sidecars against the primary
  version. The default still supports SemVer.
- A repository with a calendar version in pyproject.toml can explicitly set
  `versioning.scheme` to `calver` and `versioning.package_json_format` to
  `npm` in its profile. Then `2027.01.02` requires exactly `2027.1.2` in
  package.json. Missing manifests, duplicate keys, invalid format declarations
  and fourth components fail this check.
  The citation, changelog and manuscript keep the padded date.
- `--respect-mirror-publications` recognizes historical `.zenodo.json` and
  `codemeta.json` versions for unreleased exemplars with an aligned intended
  version. The mirror's origin, schema-2 export identity, sidecar digests,
  last published version, concept DOI and version record must agree.
  A matching detail in the report identifies the exported DOI edition.
  On a public Template exemplar with an exact planned CalVer heading, a
  complete software `CITATION.cff` may cite the same edition as both JSON
  records. Check the repository, release version, concept DOI, creator list,
  title and license across those records. A valid release date must be no later
  than the planned date. A released CalVer must precede the planned revision.
  The export, all three sidecars and `STANDALONE.md` must match the destination
  inventory. The guide must name this repository, the same published version,
  concept DOI and deposited version record. Its frozen pending version may
  reflect a SemVer plan newer than the SemVer deposit, even after development
  switches to CalVer. Otherwise the guide must show the current plan.
  Software DOI identifiers must name the concept or the deposited version.
  Separate bibliographic references and preferred article citations can
  have other DOIs. The verifier rejects conflicting YAML keys in publication
  data and creator records, including collisions introduced by a merge.
  Other citations must match the package version.
  The mirror controls all local evidence, including the inventory. Verify the
  export against its original source and the deposit against an independent
  release record before publication.

The Python API accepts `require_calver=True` and
`respect_mirror_publications=True` on both `audit_repo` and `audit_fleet`.

`ci.runs-tests` looks for a test command in `jobs.*.steps[].run`. For example,
`uv run --with pytest pytest` counts. Installation, step names, printed commands,
help, version queries and pytest collection alone leave this check unsatisfied.
The offline check recognizes simple shell commands without executing scripts,
expanding variables or following custom wrappers.

### Optional remote checks

`--check-gh` enables `ci.workflow-enabled` (disabled workflow states) and
`ci.actions-enabled` (repository Actions permissions must report
`enabled=true`). Offline and local-only runs skip the online-only checks.

### Published CI template and archive-only policy

The workflow template is
[`docs/reference/standalone-ci-template.yml`](https://github.com/docxology/template/blob/main/docs/reference/standalone-ci-template.yml).
Archive-only repositories follow
[`ADR 007`](https://github.com/docxology/template/blob/main/docs/architecture/adrs/007-archive-only-standalone-repositories.md).

## Exit codes

- `0` — all required checks passed (with `--strict`, no recommended warnings).
- `1` — required failures (or warnings under `--strict`).
- `2` — invalid CLI usage or `--as-of` value.

## Report schemas

- Single repository: `docxology-standalone-conformance/v1`
- Fleet: `docxology-standalone-conformance-fleet/v1`

## See Also

- [`AGENTS.md`](AGENTS.md)
- [`../README.md`](../README.md)
