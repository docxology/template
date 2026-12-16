# Appendices

## Appendix: Comparative Tool Matrix {#appendix-matrix}

**Y** means full native support, **P** means partial or plugin-based support, and **N** means absent. The numbers in P1, P2 and P3 refer to the notes below the tables.
See the [comparative feature matrix in the Results section](04_results.md#comparative-feature-analysis) for a colour-coded heatmap of both tables.

\begin{table}[h]
\caption{Support for 14 capabilities across ten tools, grouped into two tables of five tools each.}
\label{tab:comparative-matrix}
\end{table}

| Capability | `template/` | Snakemake | Nextflow | CWL | Quarto |
|:---------------------------------|:------------:|:--------------:|:------------:|:------:|:---------:|
| Pipeline orchestration | Y | Y | Y | Y | P |
| Manuscript rendering | Y | N | N | N | Y |
| Testing enforcement | Y | N | N | N | N |
| Coverage thresholds | Y | N | N | N | N |
| Cryptographic provenance | Y | N | P1 | N | N |
| Steganographic watermarking | Y | N | N | N | N |
| Multi-project management | Y | N | N | N | N |
| AI-agent documentation | Y | N | N | N | N |
| Agentic skill protocol (SKILL.md / MCP) | Y | N | N | N | N |
| Interactive TUI | Y | N | N | N | N |
| Zero-mock policy | Y | N | N | N | N |
| Container support | P | Y | Y | Y | N |
| Distributed execution | N | Y | Y | Y | N |
| Multi-language (R/Julia) | N | Y | N | Y | Y |

| Capability | Jupyter Book | R Markdown | DVC | Overleaf | OpenAI Prism |
|:-------------------------------|:--------------:|:---------------:|:------:|:-----------:|:---------------:|
| Pipeline orchestration | N | N | Y | N | N |
| Manuscript rendering | Y | Y | N | Y | Y |
| Testing enforcement | N | N | N | N | N |
| Coverage thresholds | N | N | N | N | N |
| Cryptographic provenance | N | N | P2 | N | N |
| Steganographic watermarking | N | N | N | N | N |
| Multi-project management | N | N | N | P | P |
| AI-agent documentation | N | N | N | P | P |
| Agentic skill protocol (SKILL.md / MCP) | N | N | N | N | N |
| Interactive TUI | N | N | N | N | N |
| Zero-mock policy | N | N | N | N | N |
| Container support | N | N | N | N | N |
| Distributed execution | N | N | P3 | N | N |
| Multi-language (R/Julia) | Y | Y | Y | N | N |

Note 1. Nextflow records lineage at the workflow level. A citation graph for each rendered document falls outside that scope.

Note 2. DVC provides content-addressed versioning for data artifacts via its object store.

Note 3. DVC integrates with remote storage (S3, GCS, Azure) but does not natively orchestrate distributed compute.

This matrix is a versioned manuscript snapshot, not a continuously updated product survey. A future refresh should re-check every external capability against current primary documentation before changing a cell.
