# Core Documentation

This directory explains how to use the Research Project Template, how the
shared infrastructure and projects fit together, and what the pipeline
produces.

| File | Purpose |
| --- | --- |
| [How to Use](how-to-use.md) | Primary navigation guide for all 12 skill levels. |
| [Architecture](architecture.md) | Overview linking to the detailed [architecture documentation](../architecture/README.md). |
| [Workflow](workflow.md) | Development process and pipeline stages. |
| [Literature Data Flow](literature-data-flow.md) | Search, enrichment, bibliography projection, and rendering. |

## Key Conventions

- Use [template_code_project](../../projects/templates/template_code_project/)
  for concrete walkthrough paths and the [generated public roster](../_generated/active_projects.md)
  for the complete public scope. Use the exemplar that owns the workflow for
  feature-specific examples.
- Link to [startup and setup](../guides/startup-and-setup.md) for locked runtime
  preparation and the [run guide](../RUN_GUIDE.md) for dispatcher flags and
  stage selection. Keep generated stage blocks tied to their YAML producer.
- Follow the [documentation evidence contract](../AGENTS.md#review-and-evidence-contract)
  when documenting what a stage validates, produces, or skips.

See the [directory index](README.md) and [API reference](../reference/api-reference.md).
