# Template API and integration index

Use this index to find the source and owner for each supported interface.

| Surface | What it covers | Start here |
| --- | --- | --- |
| Project and manuscript CLI | `run.sh` selects project or standalone manuscript work. For scripted project runs, the Python orchestrator selects pipeline mode and stages. The run guide documents the prerequisites, outputs and exit codes. | [Prepared runner guide](../RUN_GUIDE.md) · [Python orchestrator](../../scripts/runner/execute_pipeline.py) |
| Infrastructure Python packages | The generated symbol reference follows the infrastructure packages' export declarations. Module guides explain expected inputs, outputs and operating boundaries. | [Infrastructure API reference](../reference/api-reference.md) · [Module guides](../modules/modules-guide.md) |
| Exemplar Python code | Each exemplar owns its project-side computation and tests. Inspect those interfaces in the selected project. | [Project API reference](../reference/api-project-modules.md) · [Public exemplar roster](../_generated/active_projects.md) |
| Pipeline stages and artifacts | The declarative pipeline defines stage order and mode membership. The standalone manuscript contract describes the inputs to rendering and validation and the provenance that those stages retain. | [Pipeline declaration](../../infrastructure/core/pipeline/pipeline.yaml) · [Standalone manuscript contract](../guides/manuscript-semantics.md#standalone-manuscript-contract) |
| Agent operation discovery | The operation manifest lists agent-facing modules and subcommands. The capability guide explains the discovery and admission boundaries. | [Operation manifest](../../.agents/operations_manifest.json) · [Capability surfaces](../architecture/capability-surfaces.md) |
| MCP stdio | The opt-in server exposes operation, pipeline and skill discovery, plus invocation of registered infrastructure CLI modules. Pipeline description accepts `mode`, `view` and `project`. CLI invocation returns `exit_code`, `stdout` and `stderr` and applies the server's operation admission policy. | [MCP transport and admission](../architecture/capability-surfaces.md#mcp-server-runtime-surface) · [Server implementation](../../infrastructure/mcp_server.py) |

The [infrastructure package root](../../infrastructure/__init__.py) lazily
resolves names listed in its `__all__`. Import module-specific functions from
their owning subpackages. The [module map](../modules/modules-guide.md) connects
those packages to their maintenance guides.

External service configuration belongs with the module that consumes it.
See the [search module](../../infrastructure/search/README.md) and
[publishing module](../modules/guides/publishing-module.md) for their
provider and credential requirements.
