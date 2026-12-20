# ADR 006 — Independent publication verification

## Status

Proposed

## Context

A citation graph can change while its summary statistics stay the same.
A rendered equation can lose a minus sign. Two visually identical PDFs
can send a reader to different pages. In each case a successful process
and an accurate file checksum still leave a scientific question unanswered.
The verifier needs evidence about the inputs, their use and the reader's
experience of the result.

## Decision

Keep the checks in the installed SDK and give each layer a specific job.

1. [Record the analysis](../../../infrastructure/core/analysis_file_observation.py)
   at the file operations that actually finish. Retain the inputs read,
   the ordered writes, the responsible source locations and the original
   process results. A failed command cannot supply a successful result.
2. [Trace publication inputs](../../../infrastructure/reporting/native_execution_lineage.py)
   from those observations. Require the rendered value or figure to use the
   observed data. For a citation plot, that includes the graph itself.
3. [Verify each publication format](../../guides/native-format-acceptance.md)
   against the authored source and the actual output. Keep typography,
   pixels and destinations separate. An instrumented copy can identify
   occurrences. The unmodified edition supplies the visual reference.
4. [Repeat the checks in the installed reader](../../../infrastructure/reporting/native_oracle_phase_reader.py)
   using the retained originals. Keep producer and reader observations
   separate. Bind them to the same source, project selection and run.

Allow focused diagnostics to report their own measurements. Only the
complete workflow can combine original evidence for qualification.
The [Root report](../../maintenance/root-required-acceptance.md) can
therefore explain a timeout even when a publication job fails.

## Consequences

### Benefits

Maintainers can reproduce a bad data dependency or a single rendering
defect without rebuilding every project. Adding a format requires a
source inventory, observations, deliberate mutations and reader checks.
Batching disjoint controls preserves a separate result for each affected
occurrence.

### Costs

The reader needs the original evidence and its own execution budget.
Every format needs real positive and negative fixtures. A new writer can
leave an unresolved obligation until its checks exist. Keep that state
visible in both the local diagnostic and the full result.

## Alternatives Considered

- Comparing screenshots alone misses redirects and changed data hidden by
  rounding. Keep the input and destination checks.
- Reusing a producer verdict saves time but leaves the reader unable to
  detect an omitted occurrence. Limit reuse to verified, unchanged inputs
  inside the individual operation.
- Combining successful jobs from different attempts loses the link to a
  single build. Use previous results for diagnosis and timing comparisons.
