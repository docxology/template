# Architecture Decision Records (ADRs)

This directory captures significant architectural decisions made during the development of the Research Project Template.

## What is an ADR?

An Architecture Decision Record is a lightweight document that captures an important architectural choice along with its context and consequences. Once accepted, ADRs are immutable — superseded decisions get a new record.

## Format

Each ADR follows this structure:

- **Title** — Short descriptive name
- **Status** — Proposed / Accepted / Superseded / Deprecated
- **Context** — What forces are at play? What problem are we solving?
- **Decision** — What was decided?
- **Consequences** — Positive and negative outcomes
- **Alternatives Considered** — What else was evaluated?
- **References** — Links to related docs, code, or ADRs

## ADR Index

| # | Title | Status |
|---|-------|--------|
| [000](000-two-layer-architecture.md) | Two-Layer Architecture | Accepted |
| [001](001-thin-orchestrator-pattern.md) | Thin Orchestrator Pattern | Accepted |
| [002](002-declarative-dag-pipeline.md) | Declarative DAG Pipeline | Accepted |
| [003](003-multi-format-rendering-and-toggles.md) | Multi-Format Rendering and Per-Format Toggles | Accepted |
| [004](004-zero-mock-testing-policy.md) | Zero-Mock Testing Policy | Accepted |
| [005](005-decision-memory-and-adversarial-validation.md) | Decision Memory and Adversarial Validation Discipline | Accepted |
| [006](006-independent-publication-verification.md) | Independent publication verification | Proposed |
| [007](007-archive-only-standalone-repositories.md) | Archive-only standalone repositories | Accepted |

> **Note:** ADR 003 was previously withdrawn (its original scope was absorbed into ADR 002); the slot is now reused for the 2026-05-20 multi-format rendering decision.

## Reading Order

Start with **ADR 000** for the two-layer architecture. Read ADR 005 before
ADR 006 to see how the project applies negative controls to published results.

## See Also

- [`docs/architecture/two-layer-architecture.md`](../two-layer-architecture.md) — Detailed architecture guide
- [`docs/architecture/decision-tree.md`](../decision-tree.md) — Code placement decision tree
- [`docs/architecture/thin-orchestrator-summary.md`](../thin-orchestrator-summary.md) — Pattern implementation
