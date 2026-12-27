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
| [`checks.py`](checks.py) | Single-repository and fleet audit orchestration |
| [`checks_content.py`](checks_content.py) | File, layout, docs (including `docs.ignored-shipped-paths`), API, placeholder content checks |
| [`checks_runtime.py`](checks_runtime.py) | Tests, CI (including `ci.inherited-workflows` and `ci.actions-enabled`), links, and hygiene checks |
| [`checks_manuscript.py`](checks_manuscript.py) | Manuscript contract (`manuscript.render-formats`), version consistency, `versioning.pyproject-metadata`, `versioning.repository-url`, and `versioning.uv-lock` |
| [`links.py`](links.py) | Relative Markdown link checks |
| [`remote.py`](remote.py) | Optional GitHub Actions workflow-state and repository Actions-permissions checks via `gh` |
| [`formatting.py`](formatting.py) | JSON/Markdown formatters |
| [`stubs.py`](stubs.py) | Non-destructive migration stub writer |

## Commands

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo . --json
uv run python scripts/audit/check_standalone_conformance.py --repo . --strict
uv run python scripts/audit/check_standalone_conformance.py --fleet /Volumes/GitVault/Username/docxology/Public --json
uv run python scripts/audit/check_standalone_conformance.py --repo . --write-stubs
uv run python scripts/audit/check_standalone_conformance.py --print-default-profile
```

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
