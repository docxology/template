# Orchestration Module

> Pipeline CLI, interactive project selection, and dispatch to the project executor.

**Quick Reference:** [Modules Guide](../modules-guide.md) | [Pipeline Reference](../../core/architecture.md) | [Code Review Checklist](../../development/code-review-checklist.md)

## Checkout commands

Prepare the checkout with the [setup guide](../../guides/startup-and-setup.md).
From its root, run the Code exemplar or inspect the CLI.

```bash
./run.sh --pipeline --project templates/template_code_project --mode core
uv run --no-sync --offline python -m infrastructure.orchestration --help
```

The shell wrapper translates the flat `--pipeline` flag to the Python
CLI's `pipeline` subcommand and dispatches through the prepared Root
interpreter. See the [run guide](../../RUN_GUIDE.md) for details.

## Installed command

[`pyproject.toml`](../../../pyproject.toml) exposes the same Python CLI as
`research-template`. In an activated installed environment, inspect the
command with `research-template --help` or `research-template schema`.
For commands that use checkout files, put `--repo-root /path/to/checkout`
before the subcommand to select the source explicitly. See the
[installed-wheel guide](../../development/installed-wheel-matrix.md) for
qualification of wheel execution.

## Canonical reference

See the owning package for API and command details.

- [`infrastructure/orchestration/SKILL.md`](../../../infrastructure/orchestration/SKILL.md) — agent-facing capability summary (single source of truth).
- [`infrastructure/orchestration/README.md`](../../../infrastructure/orchestration/README.md) — module purpose, public API, and usage.
