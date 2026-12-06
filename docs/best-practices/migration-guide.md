# Migration Guide

Move an existing research project into the template's two-layer structure in
a separate branch or copy. Keep the original revision, input data, outputs,
and release records available for comparison and recovery. See
[backup and recovery](backup-recovery.md).

## Choose the destination

1. Prepare a full checkout using [Startup and Setup](../guides/startup-and-setup.md).
   Root scripts depend on the shared SDK, configuration, and lockfiles.
2. Choose a public exemplar from the [examples showcase](../usage/examples-showcase.md)
   and use the [fork guide](../guides/fork-an-exemplar.md) to copy its sources
   and establish a new project identity. Use an external private checkout or
   sidecar for confidential work.
3. Map existing components to the owning layer before copying them.

| Existing component | New home |
| --- | --- |
| Domain algorithms and scientific calculations | Project `src/` and behavior tests in `tests/` |
| Data loading and generation commands | Thin scripts in project `scripts/` calling the tested APIs |
| Reusable pipeline or validation behavior | Shared infrastructure when the implementation is project-agnostic |
| Paper, citations, and formatting | `manuscript/`, including curated `.bib` files and `config.yaml` |
| Versioned input data and fixtures | Project-owned data and test paths, subject to their license and tracking policy |
| Generated figures, tables, and manuscript variables | Project `output/`, with producers and provenance recorded |

## Adapt source and configuration

- **Flat Python or script project.** Move domain behavior into the project
  package, adjust imports to the installed package, and preserve useful tests.
  Use the [flat-structure migration guide](../architecture/migration-from-flat.md)
  for placement decisions.
- **Existing manuscript.** Preserve citation identity and reference intent.
  Convert section ordering, figures, and cross-references using the
  [manuscript semantics guide](../guides/manuscript-semantics.md). Compare the
  final headings, bibliography, figures, and tables against the original.
- **Notebook project.** Keep exploratory notebooks or outputs under project
  ownership and move reusable analysis functions into tested source. The
  [EDA Notebook exemplar](../../projects/templates/template_eda_notebook/README.md)
  shows a notebook backed by project code.
- **Existing Template fork.** Compare and integrate the reviewed upstream
  changes on a migration branch. Keep local customizations, the current SDK
  and gates, and the applicable ignore rules. Use the [local agent state guide](../../.agents/state/README.md)
  before moving agent setup. Keep private state out of the committed source.

Use the project's `pyproject.toml` for package identity and dependencies.
Use [manuscript configuration](../usage/examples.md) for the title,
authors, enabled formats, and new publication metadata. Maintain the
distinction between a new identity and a previously published version.
Check [runtime support](../maintenance/python-runtime-support.md) when
resolving a new project lock.

## Validate before switching over

From a prepared Template root, use the [fork validation steps](../guides/fork-an-exemplar.md#validate-the-fork)
to prepare and test the new project. Then run the qualified name for the copy:

```bash
./run.sh pipeline --project working/my_project --mode core
```

Check the migrated tests, analysis records, and validation reports. Compare
data counts, computed values, figure scales, and citation resolution against
the original revision. Explain expected differences and investigate unexplained
ones. Preserve original released files and receipts and use
[publication verification](../guides/publication-runbook.md) for new releases.

## Recover a prior version

If validation fails, retain the results and investigate on the migration
branch. Open the original revision or restore the previous backup in a
separate location. Compare changes before copying recovered files back.
The source, input, dependency, and output records for the earlier revision
remain the reference for validating the restored project.
