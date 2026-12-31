# infrastructure/project/standalone_conformance/ — Standalone Repository Conformance

Machine-checkable conformance audit for standalone `docxology/*` repositories
(public and private variants). It implements the contract documented in
[`docs/reference/standalone-repo-checklist.md`](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md)
and is run by the thin CLI
[`scripts/audit/check_standalone_conformance.py`](https://github.com/docxology/template/blob/main/scripts/audit/check_standalone_conformance.py).

## Modules

| Module | Role |
| --- | --- |
| `models.py` | Stable report schema (`docxology-standalone-conformance/v1`), `Check`, `ExemptionRecord`, status and score helpers |
| `profile.py` | Default public/private profiles, `compliance_profile.yaml` merge, exemption parsing and expiry |
| `metadata.py` | Read-only readers for `pyproject.toml`, `package.json`, `VERSION`, `CITATION.cff`, `codemeta.json`, `.zenodo.json`, `CHANGELOG.md`, package `__version__`, manuscript config, and tracked Markdown discovery |
| `published_sidecars.py` | Offline checks of the last published edition on exported mirrors |
| `checks.py` | Repository orchestration: profile, exemption application, single-repo and fleet audits |
| `checks_content.py` | File, layout, docs (including `docs.ignored-shipped-paths`), API, and placeholder content checks |
| `checks_runtime.py` | Tests, CI (workflows, pins, locked uv, `ci.inherited-workflows`, `ci.actions-enabled`, remote state), links, and hygiene checks |
| `checks_manuscript.py` | `docs/manuscript/` schema/source/placeholder/bibliography checks, `manuscript.render-formats`, and version-consistency checks across all metadata sources including `versioning.pyproject-metadata`, `versioning.repository-url`, and `versioning.uv-lock` |
| `links.py` | Relative Markdown link checker (broken, escaping, root-relative, placeholder, generated-only targets) |
| `remote.py` | Optional `gh api` workflow-state and repository Actions-permissions checks (disabled workflow detection, `enabled=true`) and remote slug parsing |
| `formatting.py` | Deterministic JSON dump, Markdown report, fleet report, and stub summary formatting |
| `stubs.py` | Non-destructive stub writer for migration (`--write-stubs`; never overwrites existing paths) |

## Rules

- Offline by default: `--check-gh` is the only network-touching option.
- Never execute project code; audit metadata, tracked files, and workflow text only.
- Required failures make `ok=false` and exit 1; recommended findings are warnings unless `--strict`.
- Declared exemptions require a non-empty reason; expired or malformed exemptions fail `exemptions.valid`.
- Private visibility drops the public `CITATION.cff` requirement; `manuscript.not_planned` and `ci.local_only` require non-empty reasons.
- `docs.ignored-shipped-paths` (required): tracked Markdown that uses ship/track/commit/bundle/distribute wording to claim an inline-code path is shipped fails when that path is gitignored and untracked.
- `ci.inherited-workflows` (required): inherited auto-close-on-open issue workflows (issues opened trigger, `issues: write`, `issues.update` closing) fail and require removal after provenance review.
- `ci.actions-enabled` (required with `--check-gh`, skipped offline/local-only): repository-level GitHub Actions permissions must report `enabled=true`; workflow-level disabled states remain `ci.workflow-enabled`.
- `versioning.pyproject-metadata` (recommended): when `[project]` exists, validate license and `[project.urls]` http(s) metadata.
- `versioning.repository-url` (required when comparable GitHub URLs exist): `CITATION.cff` `repository-code` and `pyproject.toml` `Repository`/`Source` URLs must match the GitHub origin/profile `repository_url`; `Homepage`/`Upstream` are ignored.
- `versioning.uv-lock` (recommended): `pyproject.toml` with `[project]` warns when `uv.lock` is missing; when present, verifies with `uv lock --check --offline`.
- `manuscript.render-formats` (required): a non-empty `render.formats` mapping whose values are all `false` fails.
- CI template: [`docs/reference/standalone-ci-template.yml`](https://github.com/docxology/template/blob/main/docs/reference/standalone-ci-template.yml); archive-only policy: [`ADR 007`](https://github.com/docxology/template/blob/main/docs/architecture/adrs/007-archive-only-standalone-repositories.md).

- Keep the Markdown inventory local to one `audit_repo` call. Empty Git indexes and missing Git checkouts have different discovery semantics.
- `--require-calver` enables `versioning.calver` and checks any declared `publication.intended_version` through `versioning.intended`. Preserve the default SemVer route.
- `--respect-mirror-publications` recognizes exported historical CodeMeta and Zenodo under the [release identity contract](../release_versions.py). Permit a historical citation only for a planned CalVer on a public exemplar with two matching sidecars, a dated prior release, matching creator and DOI records, an exact export, publication inventory and guide. The local audit cannot authenticate a publisher. Preserve the normal current-citation requirement elsewhere.

## Usage

```bash
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --require-calver --json
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --json
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --json
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --write-stubs
```

## Tests

- `tests/infra_tests/project/test_standalone_conformance_fleet.py` — inventory reuse, calendar dates, hidden repository discovery and publication evidence.
- `tests/infra_tests/project/test_standalone_conformance.py` — rule-level positive and negative controls with real `tmp_path` repositories.
- `tests/infra_tests/project/test_standalone_conformance_runtime.py` — runtime checks: CI workflows, `ci.inherited-workflows`, `ci.actions-enabled`, `docs.ignored-shipped-paths`, links, and hygiene.
- `tests/infra_tests/project/test_standalone_conformance_repository.py` — repository metadata and manuscript checks: versions, `versioning.pyproject-metadata`, `versioning.repository-url`, `versioning.uv-lock`, and `manuscript.render-formats`.
- `tests/infra_tests/audit/test_check_standalone_conformance_cli.py` — subprocess CLI contract for exit codes, JSON output, fleet mode, and stubs.

## See Also

- [`README.md`](README.md)
- [`../AGENTS.md`](../AGENTS.md)
- [`docs/reference/standalone-repo-checklist.md`](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md)
- [`docs/guides/standalone-repo-conformance.md`](https://github.com/docxology/template/blob/main/docs/guides/standalone-repo-conformance.md)
- [`docs/reference/standalone-ci-template.yml`](https://github.com/docxology/template/blob/main/docs/reference/standalone-ci-template.yml)
- [`docs/architecture/adrs/007-archive-only-standalone-repositories.md`](https://github.com/docxology/template/blob/main/docs/architecture/adrs/007-archive-only-standalone-repositories.md)
