# architecture/ - Architecture Documentation

> **System design and implementation** details

**Quick Reference:** [Two-Layer Architecture](two-layer-architecture.md) | [Thin Orchestrator](thin-orchestrator-summary.md) | [Decision Tree](decision-tree.md)

## Purpose

Layer 1 provides the reusable pipeline and tools. Layer 2 holds independent
research projects. The [Code exemplar](../../projects/templates/template_code_project/)
shows how the layers connect in a public project. See the
[public exemplar roster](../_generated/active_projects.md) for the tracked
projects and the [project layout guide](../../projects/README.md) for
local discovery and lifecycle paths.

## Contents

| File | Purpose | Audience |
|------|---------|----------|
| [`AGENTS.md`](AGENTS.md) | Technical guide for this directory | Maintainers, agents |
| [`discovery-export-synthesis.md`](discovery-export-synthesis.md) | Discovery → Export → Synthesis three-module architecture | Developers, architects |
| [`adrs/`](adrs/) | Architecture decision records (ADR 000–005) | Maintainers |
| [`two-layer-architecture.md`](two-layer-architecture.md) | two-layer architecture guide | Developers, architects |
| [`thin-orchestrator-summary.md`](thin-orchestrator-summary.md) | Thin orchestrator pattern implementation | Developers |
| [`decision-tree.md`](decision-tree.md) | Decision tree for code placement | Developers |
| [`migration-from-flat.md`](migration-from-flat.md) | Migration from a flat repo layout | Maintainers |
| [`testing-strategy.md`](testing-strategy.md) | Testing strategy and coverage | Developers |
| [`capability-surfaces.md`](capability-surfaces.md) | The agent-operable contract: discover, invoke, compose, verify | AI agents, developers |

## Quick Navigation

### Understanding the Architecture
1. Read [`../core/architecture.md`](../core/architecture.md) - System overview
2. Study [`two-layer-architecture.md`](two-layer-architecture.md) - architecture guide
3. Learn [`thin-orchestrator-summary.md`](thin-orchestrator-summary.md) - Pattern details
4. See the [generated pipeline stages](../core/workflow.md#canonical-stage-table-generated)
   and [run guide](../RUN_GUIDE.md) for execution order and commands.

### Making Design Decisions
→ Use [`decision-tree.md`](decision-tree.md) - Code placement guide

## Related Documentation

- **[`../core/architecture.md`](../core/architecture.md)** - System architecture overview
- **[`../core/workflow.md`](../core/workflow.md)** - Development workflow
- **[`../development/`](../development/)** - Development and contribution guides

## See Also

- [`../documentation-index.md`](../documentation-index.md) - documentation index
- [`../README.md`](../README.md) - Documentation hub overview
