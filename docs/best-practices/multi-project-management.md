# Multi-Project Management

Use qualified names when several projects share a Template checkout. A
qualified name includes the lifecycle folder, for example
`templates/template_code_project` or `working/my_project`.

## Typed-subfolder project lifecycle

| Local path | Purpose | Included in default discovery? |
| --- | --- | --- |
| `projects/templates/` | Tracked public exemplars | Yes |
| `projects/active/` | Optional private projects placed in the active set | When present |
| `projects/working/` | Private work in progress | Explicit targets |
| `projects/ongoing/` | Long-lived private work | Explicit targets |
| `projects/archive/` | Historical private work | Explicit targets |

The [generated public roster](../_generated/active_projects.md) follows the
canonical public scope. The menu also uses local runtime discovery. Keep
private projects in the external sidecar and manage lifecycle changes at
their canonical private path. The [private projects guide](../maintenance/private-projects-repo.md)
covers configuring the sidecar, previewing links, and reviewing promotion.

## Select the projects to run

From a [prepared checkout](../guides/startup-and-setup.md), list the default
discovery set:

```bash
./run.sh list-projects
```

Target a working project explicitly:

```bash
./run.sh pipeline --project working/my_project --mode core
```

For a rendered format only, use
`scripts/pipeline/stage_03_render.py --project working/my_project` after
preparing the existing analysis artifacts. Follow [pipeline controls](../operational/pipeline-control.md)
when selecting stages, managing checkpoints, or running multiple targets.
The [run guide](../RUN_GUIDE.md#multi-project-support) describes default
and explicit batch selection.

## Maintain project environments

Keep each project's dependencies and lock at the owning project. Put only
shared SDK dependencies in the Root runtime, and follow the
[Python runtime guide](../maintenance/python-runtime-support.md) when
changing compatibility declarations.

Stages 01 and 02 use a nominated project `.venv` when present. Otherwise
they use the prepared caller interpreter. An unusable nominated runtime
blocks the stage. Stage 01 verifies the exact project lock versions for the
core test runner and exact workspace versions for missing runner packages.
See the [test runner contract](../../infrastructure/core/testing/README.md)
and the selected project's preparation instructions.

Run each local project test directory in its own pytest process. The public
matrix already does this for the generated public scope:

```bash
uv run --no-sync --offline python scripts/pipeline/stage_01_test.py \
  --project-only --all-projects --public-projects
```

This uses the ordinary project test profile. Release checks and capability-
specific verifiers have their own scopes and preparation.

## Share and update project code

Keep general stage and validation logic in `infrastructure/`. Keep analysis,
manuscript, and domain tests in the project that owns them. Start a new project
with the [exemplar fork procedure](../guides/fork-an-exemplar.md), then adapt
its source and configuration under review.

Review upstream changes to the shared SDK and stage definitions before
propagating them. Use the [migration guide](migration-guide.md) to preserve
local customizations and prior evidence. Confirm each affected project still
produces the configured outputs. Copies of final deliverables use the same
qualified name under root `output/`.
