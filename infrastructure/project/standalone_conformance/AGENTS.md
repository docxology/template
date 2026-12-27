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
| `checks.py` | Repository orchestration: profile, exemption application, single-repo and fleet audits |
| `checks_content.py` | File, layout, docs, API, and placeholder content checks |
| `checks_runtime.py` | Tests, CI (workflows, pins, locked uv, remote state), links, and hygiene checks |
| `checks_manuscript.py` | `docs/manuscript/` schema/source/placeholder/bibliography checks and version-consistency checks across all metadata sources |
| `links.py` | Relative Markdown link checker (broken, escaping, root-relative, placeholder, generated-only targets) |
| `remote.py` | Optional `gh api` workflow-state check (disabled workflow detection) and remote slug parsing |
| `formatting.py` | Deterministic JSON dump, Markdown report, fleet report, and stub summary formatting |
| `stubs.py` | Non-destructive stub writer for migration (`--write-stubs`; never overwrites existing paths) |

## Rules

- Offline by default: `--check-gh` is the only network-touching option.
- Never execute project code; audit metadata, tracked files, and workflow text only.
- Required failures make `ok=false` and exit 1; recommended findings are warnings unless `--strict`.
- Declared exemptions require a non-empty reason; expired or malformed exemptions fail `exemptions.valid`.
- Private visibility drops the public `CITATION.cff` requirement; `manuscript.not_planned` and `ci.local_only` require non-empty reasons.

## Usage

```bash
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --json
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --json
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --write-stubs
```

## Tests

- `tests/infra_tests/project/test_standalone_conformance.py` — rule-level positive and negative controls with real `tmp_path` repositories.
- `tests/infra_tests/audit/test_check_standalone_conformance_cli.py` — subprocess CLI contract for exit codes, JSON output, fleet mode, and stubs.

## See Also

- [`README.md`](README.md)
- [`../AGENTS.md`](../AGENTS.md)
- [`docs/reference/standalone-repo-checklist.md`](https://github.com/docxology/template/blob/main/docs/reference/standalone-repo-checklist.md)
- [`docs/guides/standalone-repo-conformance.md`](https://github.com/docxology/template/blob/main/docs/guides/standalone-repo-conformance.md)
