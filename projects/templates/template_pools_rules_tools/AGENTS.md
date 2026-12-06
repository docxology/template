# AGENTS.md — template_pools_rules_tools

Decision memory and verifier hardening follow [`docs/rules/memory_and_decision_records.md`](https://github.com/docxology/template/blob/main/docs/rules/memory_and_decision_records.md).

Meta-project demonstrating fonds, tools, and rules integration. Public exemplar
in `projects/templates/`. Nearest-child `AGENTS.md` files take precedence
for directory-specific rules.

---

## Purpose

Ground truth for integration and figure counts lives in
`output/data/manuscript_variables.json`; configuration is owned by
`manuscript/config.yaml`. Content-figure counts derive from
`src/template_pools_rules_tools/figures/figure_support.py::INTEGRATION_FIGURE_SPECS`, while the separately declared
`COVER_FIGURE_FILENAMES` contract covers layout-only cover art.

This exemplar shows how a project reads from the three top-level resource
directories:

- **`fonds/templates/`** — passive data pools (bibliography, contacts, datasets)
- **`rules/templates/`** — governance rule sets (soft guidelines + strong schemas)
- **`tools/templates/`** — executable tool entry points

All resource directories are read-only from this project's perspective. Never
write back to `fonds/`, `rules/`, or `tools/` from project code.

`src/template_pools_rules_tools/resource_paths.py` owns source/export/installed
resource selection and fail-closed bundle admission. `setup.py` is a thin build
orchestrator. Installed wheels carry all declared public resource bytes under
`template_pools_rules_tools/_template_resources/`; preserve this parity and
reject private folders, credential files, and symlink ancestors when packaging.

---

## Layer Contract

| Surface | Rule |
|---|---|
| `src/` | Pure readers and validators — no `infrastructure` imports |
| `scripts/` | Thin orchestrators; call pure domain APIs and the declared installed SDK publication/hydration adapters |
| `tests/` | Real files and explicit capability boundaries; exploratory reader skips/fallbacks do not establish complete exported-resource acceptance |
| `manuscript/` | Self-contained prose sections referencing the integration |

---

## Key Source Modules

| Module | Role |
|---|---|
| `src/template_pools_rules_tools/tools/type_defs.py` | All TypedDict definitions — edit here first |
| `src/template_pools_rules_tools/tools/fonds_reader.py` | Reads `fonds/templates/template_bibliography`, `template_contacts`, `template_datasets` |
| `src/template_pools_rules_tools/rules/rules_applier.py` | Loads `rules/templates/template_project_rules` and `template_manuscript_rules` |
| `src/template_pools_rules_tools/rules/strong_rule_evaluator.py` | Semantic evaluation of strong rule YAML against a runtime context dict |
| `src/template_pools_rules_tools/tools/resource_schema.py` | Fail-closed shared-resource schema receipts |
| `src/template_pools_rules_tools/tools/tools_invoker.py` | Discovers `tools/templates/template_code_executor` and other tool manifests |
| `src/template_pools_rules_tools/tools/integration.py` | Orchestrates all three into a combined demo result dict |
| `src/template_pools_rules_tools/figures/manuscript_variables.py` | Generates `{{UPPERCASE_KEY}}` manuscript variables from a live integration run |
| `src/template_pools_rules_tools/figures/figure_support.py` | Figure themes, `INTEGRATION_FIGURE_SPECS`, and `COVER_FIGURE_FILENAMES` |
| `src/template_pools_rules_tools/figures/figures.py` / `src/template_pools_rules_tools/figures/cover_figure.py` / `src/template_pools_rules_tools/figures/rule_hierarchy_figure.py` | Figure façade and renderers |

## Public Types

Declare result shapes in `src/template_pools_rules_tools/tools/type_defs.py`.
Use concrete types in public signatures and narrow unvalidated YAML values
from `object`. Update the TypedDict, its producer, affected consumers, and the
corresponding tests when adding fields. Maintain explicit `__all__` exports
and the package re-exports. Keep the filename `type_defs.py` to avoid shadowing
Python's `types` module when source paths are added to `sys.path`.

Convert `ToolEntry.path` to a string at JSON boundaries and preserve the
empty-file defaults for `yaml.safe_load`.

---

## Commands

Run from the repository root:

```bash
# Tests
uv run pytest projects/templates/template_pools_rules_tools/tests/ -v \
    --cov=projects/templates/template_pools_rules_tools/src \
    --cov-fail-under=90

# Types
uv run mypy projects/templates/template_pools_rules_tools/src \
    --config-file projects/templates/template_pools_rules_tools/pyproject.toml

# Scripts
uv run python projects/templates/template_pools_rules_tools/scripts/01_validate_sources.py
uv run python projects/templates/template_pools_rules_tools/scripts/02_run_integration.py
uv run python projects/templates/template_pools_rules_tools/scripts/03_generate_manuscript.py
uv run python projects/templates/template_pools_rules_tools/scripts/04_validate_strong_rules.py
uv run python projects/templates/template_pools_rules_tools/scripts/05_generate_figures.py
uv run python projects/templates/template_pools_rules_tools/scripts/z_generate_manuscript_variables.py
```

---

## Resilience Policy

Individual reader APIs can return `None` or empty collections for absent
optional exploratory paths. Preserve warning logs and returned diagnostics such
as `RuleSetResult.warnings` where the API exposes them. Complete standalone
packaging and adoption require every declared public resource and reject missing,
private or symlinked members. Preserve the real resource-packaging negative
controls. Verify packaging and consumption with the complete bundle tests.

---

## References

- [`STANDALONE.md`](STANDALONE.md) — install and run this exemplar independently
- `fonds/AGENTS.md` — fond conventions
- `rules/AGENTS.md` — rule conventions
- `tools/AGENTS.md` — tool conventions
- `projects/AGENTS.md` — project lifecycle rules

## Agent skill

A Hermes/agentskills.io-compatible skill for this exemplar lives at
[`.agents/skills/template-pools-rules-tools/SKILL.md`](.agents/skills/template-pools-rules-tools/SKILL.md).
Load it when working inside this template to get when-to-use guidance,
quick reference commands, and pitfalls.
