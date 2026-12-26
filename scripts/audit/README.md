# scripts/audit/

Audit and quality-gate scripts for documentation, filepath, drift, and git-guard checks.

## Scripts

| Script | One-liner |
|--------|-----------|
| `lint_docs.py` | Documentation lint (mermaid, cross-links, consistency) |
| `audit_documentation.py` | Advisory RedTeam docs audit |
| `check_backlog.py` | Root/public future-work backlog contract |
| `check_claim_bindings.py` | Complete public claim-binding inventory and source-pin contract |
| `check_public_template_contract.py` | Roster-wide required markers and non-vacuous source/test scope |
| `check_standalone_conformance.py` | Machine-checkable standalone-repo conformance audit (single repo or `--fleet`, JSON, exemptions, `--write-stubs`) |
| `verify_no_mocks.py` | Lexical mock-framework gate; `--inventory` reports monkeypatch stand-ins |
| `audit_filepaths.py` | Filepath audit |
| `check_template_drift.py` | Template drift check |
| `check_doc_module_refs.py` | Resolves every `infrastructure.*` dotted path in docs/, README.md, and AGENTS.md to a real module |
| `check_tracked_projects.py` | Confidentiality guard |
| `check_tracked_fonds.py` | Fonds git guard |
| `check_tracked_rules.py` | Rules git guard |
| `check_tracked_tools.py` | Tools git guard |
| `check_tracked_all.py` | All-resource git guard |
| `check_tracked_generated_artifacts.py` | Generated-artifact git-index hygiene |
| `check_tracked_secrets.py` | High-confidence tracked-blob credential scan |
| `check_staged_secrets.py` | High-confidence staged A/C/M/R index-blob scan |
| `check_mirror_symlinks.py` | Managed-symlink mirror-shape guard (`projects/<lifecycle>/` holds managed symlinks only) |
| `check_publication_outputs.py` | Sharded, parallel publication-output gate over the per-project audit (`--project`, `--all-public`, `--changed`, `--shard`, `--strict`, `--jobs`, `--receipts`); errors are blocking, `--strict` also fails `review_required`, and `--receipts` writes one JSON receipt per project |
| `check_release_versions.py` | Root tag/notes/artwork and per-exemplar intended-versus-published version identity |
| `check_exemplar_configs.py` | Per-exemplar config blocks, SDK pin/source, platform version and generated-copy consistency |
| `copy_exemplar.py` | Copy/update a canonical exemplar, including fork SDK source and author identity |

## Usage

```bash
uv run python scripts/audit/lint_docs.py
uv run python scripts/audit/check_template_drift.py --strict
uv run python scripts/audit/check_backlog.py
uv run python scripts/audit/check_claim_bindings.py
uv run python scripts/audit/check_publication_outputs.py --changed --jobs 4
uv run python scripts/audit/check_publication_outputs.py --all-public --strict --jobs 4 --receipts output/readiness/publication-receipts
uv run python scripts/audit/check_public_template_contract.py --strict
uv run python scripts/audit/check_standalone_conformance.py --repo /path/to/repo --json
uv run python scripts/audit/check_standalone_conformance.py --fleet /path/to/checkouts --json
uv run python scripts/audit/check_doc_module_refs.py
uv run python scripts/audit/check_tracked_all.py
uv run python scripts/audit/check_tracked_secrets.py
uv run python scripts/audit/check_staged_secrets.py
uv run python scripts/audit/verify_no_mocks.py
uv run python scripts/audit/verify_no_mocks.py --inventory
```

## Notes

- None of these run in the default pipeline — invoke directly.
- Bootstrap uses `parents[2]` from `scripts/audit/` to reach repo root.
- `check_tracked_all.py` is run in pre-push and CI; it applies the project,
  fonds, rules, and tools confidentiality guards together.
- The default no-mocks exit 0 means no prohibited framework imports/calls were
  found. CI additionally runs inventory mode with a zero semantic dependency-
  replacement ceiling; environment isolation is reported but permitted.
