# Local-only template exemplars

Some directories under `projects/templates/` may exist on disk but are **not**
part of `PUBLIC_PROJECT_NAMES`, CI, or git tracking. They are listed in
`LOCAL_ONLY_TEMPLATE_NAMES` in [`infrastructure/project/public_scope.py`](../../infrastructure/project/public_scope.py).

## Current scope

`LOCAL_ONLY_TEMPLATE_NAMES` is empty in the reviewed source.
[`PUBLIC_PROJECT_NAMES`](../../infrastructure/project/public_scope.py) defines
the public CI roster. The [generated roster](../_generated/active_projects.md)
lists those exemplars. Verify each exemplar's publication in its release or
deposit records, following the [release boundary](release-boundary.md).

`template_autoscientists` was promoted to the public set on 2026-06-03.

## Promoting an exemplar to the public set

1. Add its qualified name to `PUBLIC_PROJECT_NAMES` in `public_scope.py`.
2. Add a `.gitignore` negation for `projects/templates/<name>` (mirror the tracked public exemplars).
3. Regenerate the [active project list](../_generated/active_projects.md) with `uv run --no-sync python scripts/docgen/active_projects.py`. Run `uv run --no-sync python scripts/docgen/exemplar_roster.py` to update the companion roster and README. Run the [public capability and configuration checks](../../.github/workflows/ci.yml).
4. Follow the [publication runbook](../guides/publication-runbook.md) for any approved release or deposit.

Remove the name from `LOCAL_ONLY_TEMPLATE_NAMES` when promotion is complete.
