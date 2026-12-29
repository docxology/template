# Repository standard

The root distributes the research SDK and hosts the canonical exemplars.
[Standalone repositories](reference/standalone-repo-checklist.md) own their
manuscripts and development versions. A published exemplar keeps its archived
edition, DOI and source binding when a new development version is planned.

Use a real calendar date in `YYYY.MM.DD` form for the next development line.
A same-day revision can add a numeric component where the package manager
supports it. Check the version against package metadata, citations, the
manuscript and the changelog before release. Never repoint a tag or assign
a prior DOI to a new deposit. SDK transitions must update consumer bindings
together through the [release process](maintenance/release-boundary.md).

Follow [the verification guide](verification.md) for the root. Keep generic
code under `infrastructure/`, orchestration under `scripts/`, and project
logic in its own project. Generated evidence stays with the producer that
can reproduce it. Keep credentials, private projects and local jobs outside
the public source tree.
