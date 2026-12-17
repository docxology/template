# AGENTS.md — Internal evaluation implementation

Follow the [workspace rules](../../AGENTS.md) and the
[script guidance](../AGENTS.md). Keep response construction, grading,
artifact reads, aggregation and review output in their owning modules.
Full runs and existing-workspace modes have different effects. Preserve the
compare-only and baseline-only paths without regenerating fixtures.
Use the targeted tests listed in the [workspace guide](../../README.md).
