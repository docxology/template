# Repurposing template architectures for research

You can use the full checkout to run and extend a project, or adopt a
specific pattern or package. Use the package's documented dependencies,
tests, and native tools to establish what works in your new environment.

## How to adopt

1. Run the public Code exemplar in a [prepared checkout](guides/startup-and-setup.md)
   to see project tests, analysis, rendering, validation, and copy-out together.

   ```bash
   ./run.sh --pipeline --project templates/template_code_project --mode core
   ```

2. Pick an exemplar from the [generated differentiation map](_generated/exemplar_roster.md).
   Follow the [fork guide](guides/fork-an-exemplar.md) for a source-only copy
   and the new project's own runtime. The selected exemplar's `STANDALONE.md`
   describes intentional dependencies and claim boundaries.
3. For a smaller adoption, start at the package or design below. Trace which
   other packages, dependency groups, fixtures, and native tools it consumes.
   Run the owning contract tests against the adopted version and any adapters
   you replace. See the [optional dependency guide](development/optional-dependencies.md).

## Architectures and entry points

| Pattern | Contract and adoption path |
| --- | --- |
| Declarative stage DAG | The [pipeline definition](../infrastructure/core/pipeline/pipeline.yaml) declares dependencies, arguments, and selection tags. The [DAG engine](../infrastructure/core/pipeline/README.md) validates and orders the definition. For mode selection and individual stage commands, see the [Run Guide](RUN_GUIDE.md). |
| Two layers and thin orchestrators | Put reusable machinery in `infrastructure/` and project algorithms in `src/`. Keep scripts focused on argument parsing, I/O, and calling those APIs. Pair the layout with [project tests and drift checks](architecture/thin-orchestrator-summary.md). |
| Multi-project discovery | Carry the discovery, qualified-name resolution, and tracking rules together. See the [private project boundary](maintenance/private-projects-repo.md) and [generated public roster](_generated/active_projects.md). |
| Multi-format manuscripts | Adopt the shared [rendering package](../infrastructure/rendering/README.md), the [manuscript semantics](guides/manuscript-semantics.md), and the tools needed by the selected [output formats](usage/output-formats.md). |
| Claim and artifact evidence | The [evidence registry](../infrastructure/validation/evidence_registry.py) checks citation and number tokens against available project evidence. Choose the applicable evidence sources and strictness and review claims against their primary sources. |
| Tests against real behavior | Carry both the prohibited-mock-framework gate and the semantic dependency-replacement inventory. See the [testing strategy](architecture/testing-strategy.md) for policy and commands. |
| Integrity and provenance | Use the [provenance package](../infrastructure/provenance/README.md) for source and artifact lineage. The [secure research guide](guides/secure-research-guide.md) covers optional PDF integrity features and their verification. |
| Agent and MCP integration | Keep operation, skill, pipeline, and exemplar inventories connected to their sources. The [capability guide](architecture/capability-surfaces.md) describes the stdio MCP surface and live catalogs. |
| Literature discovery | Adopt the [search and citation modules](modules/literature-search-and-references.md) with backend selection, reviewed corpus custody, and bibliography validation. |
| Candidate evaluation | Start with the [AutoResearch package](../infrastructure/autoresearch/README.md) and its exemplar to see the plan, evidence, selection, and outcome boundaries. |
| Provider publication | Follow the [publication runbook](guides/publication-runbook.md) and verify the tested write and rehearsal options for the selected provider. Root releases follow the [release boundary](maintenance/release-boundary.md). |

## Customize and verify

For a different pipeline selection, use the [extension guide](guides/extending-and-automation.md)
and compare your stage order with the [generated stage table](core/workflow.md#canonical-stage-table-generated).
The default core selection runs local stages. LLM reviews and translations use
explicit live mode. Other opt-in stages require their own selection and inputs.

Use the [migration guide](best-practices/migration-guide.md) when moving an
existing research repository. The [architecture decision tree](architecture/decision-tree.md)
maps new code and contracts to their owning layer.
