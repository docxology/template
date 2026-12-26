# standalone_conformance — Quick Reference

Machine-checkable conformance audit for standalone docxology repositories.

**Quick Reference:** [Checklist](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md) |
[Migration guide](https://github.com/docxology/template/blob/main/docs/guides/standalone-repo-conformance.md) |
[CLI](https://github.com/docxology/template/blob/main/scripts/audit/check_standalone_conformance.py)

## Modules

| Module | Purpose |
| --- | --- |
| [`models.py`](models.py) | Report schema, `Check` / `ExemptionRecord`, status and score helpers |
| [`profile.py`](profile.py) | Default public/private profiles, YAML profile merge, exemptions |
| [`metadata.py`](metadata.py) | Metadata readers for version, citation, codemeta, Zenodo, changelog, manuscript config, tracked Markdown |
| [`checks.py`](checks.py) | Single-repository and fleet audit orchestration |
| [`checks_content.py`](checks_content.py) | File, layout, docs, API, placeholder content checks |
| [`checks_runtime.py`](checks_runtime.py) | Tests, CI, links, and hygiene checks |
| [`checks_manuscript.py`](checks_manuscript.py) | Manuscript contract and version-consistency rules |
| [`links.py`](links.py) | Relative Markdown link checks |
| [`remote.py`](remote.py) | Optional GitHub Actions workflow-state checks via `gh` |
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
