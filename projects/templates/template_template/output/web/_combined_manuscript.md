```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-0-start-->
```

```{=latex}
\thispagestyle{empty}
\setlength{\parskip}{0pt}
\setlength{\itemsep}{0pt}
\begin{samepage}
\scriptsize
```

```{=latex}
\section*{BEGINNING OF TRANSMISSION}\label{beginning-of-transmission}
```

**State:** unpublished / pending pairing

**Pairing:** pending — unresolved:
- ✗ GitHub release URL: `pending`
- ✗ PDF SHA-256: `pending`

```{=latex}
\subsubsection*{Release metadata}
```

| Field | Value |
| --- | --- |
| Title | A template/ approach to Reproducible Generative Research |
| Version | 2.0.0 |
| Concept DOI | 10.5281/zenodo.20419007 |
| GitHub | docxology/template_template |
| Zenodo | [https://zenodo.org/records/20419007](https://zenodo.org/records/20419007) |
| SHA-256 | pending |
| SHA-512 | pending |

```{=latex}
\subsubsection*{How to verify}
```

- Scan **Integrity** QR and compare the embedded SHA-256 prefix to the table above.
- Scan **Zenodo** / **GitHub** QR codes and confirm they resolve to this release pairing.
- Full hashes and structured fields: `../data/transmission_manifest.json`.

![Integrity QR strip](../figures/transmission_integrity_strip.png){width=98%}

Structured manifest: `../data/transmission_manifest.json`

![Publication pairing flow](../figures/transmission_pairing.png){width=35%}

**Stego:** off | overlays text | barcodes on | XMP on | manifest on → `./secure_run.sh`

```{=latex}
\end{samepage}
\newpage
```


<!-- BEGINNING OF TRANSMISSION -->

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-0-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-1-start-->
```

# Abstract

When software changes, the same measurement can go stale in a figure, a table and the sentence that explains them. We use the repository that builds this paper as a case study in keeping those representations consistent. The analysis reads the source tree and pipeline configuration, writes a machine-readable inventory and supplies values for the manuscript. Of 31 infrastructure directories, 28 are importable packages under the project's counting rule. We show how to reproduce this distinction, trace a published count to its inputs and check the resulting documents. The case study measures the structure of a software release. Independent reproduction of a scientific result requires a separate test of the underlying analysis.

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-1-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-2-start-->
```

# Introduction

Suppose a team adds a directory of configuration files to a research repository. The directory count rises while the number of Python packages stays the same. A plot that counts directories and a sentence that calls them all packages now disagree, even if the software runs successfully.

## The Gap

This distinction between successful execution and agreement with a recorded result matters in practice. Pimentel et al. [@pimentel2019jupyter] studied a corpus of 1.4 million Jupyter notebooks. Among the valid notebooks in their execution study, 24.11% ran without errors and 4.03% reproduced the recorded results.

The research compendium brings code, data and narrative together [@gentleman2007research]. We ask how a reader can trace a statement in such a compendium back to a specific source revision. We examine six concerns in `template/`.

- Order the analysis steps and require tests to pass.
- Render the same manuscript in several formats.
- Record the origin of an artifact and use a cryptographic hash to check its contents.
- Keep each project's inputs and outputs separate in a shared repository.
- Document identifiers, metadata and licenses for reuse under the FAIR principles for research software [@barker2022fair4rs].
- Give software agents explicit instructions about the files and commands each project uses.

## Reproducing a count

From the root of a prepared `docxology/template` checkout, run the analysis for this paper.

```sh
uv run python scripts/pipeline/stage_02_analysis.py \
  --project templates/template_template
```

Open `output/data/metrics.json` under `projects/templates/template_template`. Compare `module_count` and `importable_package_count` with the two counts in `output/manuscript/00_abstract.md`. To check the distinction independently, inspect `infrastructure/config` and `infrastructure/core`. Both contribute to the directory count. Only the latter contains the package marker `__init__.py`.

The [methods](03a_architecture.md#methods) describe the build. The [results](04_results.md#results) show the inventory, and the [module reference](06_infrastructure_modules.md#infrastructure-module-reference) explains what each package does.

## Scope

The project measurements cover the following public exemplars. The analysis reads their published directory names from the repository's public project registry.

`templates/template_active_inference`, `templates/template_advanced_literature_review`, `templates/template_autopoiesis`, `templates/template_autoresearch_project`, `templates/template_autoscientists`, `templates/template_code_project`, `templates/template_data_descriptor`, `templates/template_eda_notebook`, `templates/template_experiment_tree`, `templates/template_formal`, `templates/template_gold_refinement`, `templates/template_literature_meta_analysis`, `templates/template_madlib`, `templates/template_methods_paper`, `templates/template_newspaper`, `templates/template_pitch_deck`, `templates/template_pools_rules_tools`, `templates/template_prose_project`, `templates/template_redacted_report`, `templates/template_registered_report`, `templates/template_search_project`, `templates/template_sia`, `templates/template_storybook`, `templates/template_template`, `templates/template_textbook`

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-2-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-3-start-->
```

# Methods

## Measuring the repository

The project keeps its analysis in `src/`, its tests in `tests/` and its narrative in `manuscript/`. The shared infrastructure runs the analysis and converts the manuscript into documents. To repeat a measurement, record the source revision and use its dependency lockfile. Keep the analysis output with the rendered copy so another reader can check which values the build used [@gentleman2007research].

The inventory first enumerates the immediate directories under `infrastructure/`, skipping names that start with a dot or underscore. It then checks each directory for `__init__.py`. Adding a configuration directory increases the first count. Adding the package marker increases the second. The [package list](06_infrastructure_modules.md#infrastructure-module-reference) makes the second count independently checkable.

## From analysis to a document

The pipeline declares 17 stages in `infrastructure/core/pipeline/pipeline.yaml`. The runner selects 10 stages for a default full run and 8 for core mode. Dependencies determine the execution order. Core mode skips stages tagged for language models.

The analysis writes the inventory to JSON and fills the manuscript's named fields in a separate output directory. Each of the four figures has a panel manifest that tells the slide renderer how to split a large image. The plotting code uses a 16 point reference size for primary labels and a resolution of 200 dots per inch.

## Checking the result

The configured coverage floors are 60% for infrastructure and 90% for this project. To establish actual coverage, run the tests on the recorded revision and inspect the coverage report. Then compare the JSON counts to the abstract and check the labels on the rendered figures. A passing test of the counting rule alone cannot detect a clipped label.

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-3-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-4-start-->
```

# Results

## Multi-Project Pipeline Execution

The table counts test functions in three example projects. All three use the same 8 core stages. One parameterized function can supply several test cases, so a test runner may report a larger number.

| Project | Test functions |
|:-------------|---------------:|
| Code | 260 |
| Prose | 165 |
| AutoResearch | 313 |

## Reading the inventory

The architecture diagram [@fig:template-architecture] connects the infrastructure inventory to the projects that use it. The letters A, R and S mark the presence of agent instructions, a README and a skill guide.

![Shared infrastructure and the projects that use it.](../output/figures/architecture_overview.png){#fig:template-architecture data-slide-manifest="../output/figures/architecture_overview.panels.json"}

The stage diagram [@fig:template-pipeline-flow] shows which tags a reader can use to select a subset of stages. The file counts in [@fig:template-module-inventory] help locate large packages for closer inspection.

![Pipeline stages in declaration order with their selection tags.](../output/figures/pipeline_stages.png){#fig:template-pipeline-flow data-slide-manifest="../output/figures/pipeline_stages.panels.json"}

![Infrastructure directories ranked by Python file count.](../output/figures/module_inventory.png){#fig:template-module-inventory data-slide-manifest="../output/figures/module_inventory.panels.json" height="210mm" style="height: auto !important;"}

## Comparative Feature Analysis

The heatmap [@fig:template-comparative-matrix] compares 14 capabilities across ten tools. Yellow marks partial support or a feature supplied by a plugin. For instance, workflow lineage can identify the job that produced a data file while leaving the connection to a published sentence unspecified. The [appendix tables](08f_appendix_matrix.md#appendix-matrix) give the ratings and explain these distinctions.

![Green indicates native support, yellow partial support and red an absent capability.](../output/figures/comparative_feature_matrix.png){#fig:template-comparative-matrix data-slide-manifest="../output/figures/comparative_feature_matrix.panels.json"}

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-4-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-5-start-->
```

# Discussion

## Comparison to Existing Tools

The [comparative matrix](08f_appendix_matrix.md#appendix-matrix) records which capabilities each tool provides. Consider a workflow that computes a result on a cluster and publishes it in a paper. Nextflow can schedule the computation and record workflow lineage [@ditommaso2017nextflow]. DVC can track the resulting data by content [@iterative2024dvc]. Quarto can render a document that describes the result [@allaire2024quarto]. A reader still needs to know which data file supplied the value in a particular sentence.

In this example, the metric name links the sentence to a field in the analysis output. The definition of that field lives in the source. A change to the counting rule can affect every document that uses it. Reviewing the definition alongside the [results](04_results.md#results) helps distinguish a change in the software from a change in how we measured it.

## The Zero-Mock Tradeoff

The project tests exercise the metrics script in a temporary project and inspect its output files. This catches errors in path handling and data exchange that an isolated calculation could miss. Running the document converters adds dependencies and work. A focused check can compare the count with the filesystem first. A publication run must also check the rendered pages, where a long identifier can obscure an adjacent value.

## Security and Provenance

A cryptographic digest lets a reader compare a file with a trusted reference copy. A visible watermark serves a different purpose. The secure configuration illustrates the effect of opacity with a subtle mark at 0.02 and a strong mark at 0.30. Neither the digest nor the mark establishes that the analysis used an appropriate definition.

## Conclusion

The review at RDA Virtual Plenary 24 [@honeyman2024fair4rs] considered how to make reproducibility explicit in research software guidance. Work on practical guidance for the 17 FAIR4RS principles [@resa2024actionable] raises a useful question for this case study. What can a reader verify with the released materials? Here a reader can inspect a package marker, rerun the inventory and compare the reported counts. Applying the same approach to a scientific claim requires specifying the observation, the computation and the expected agreement for that claim.

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-5-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-6-start-->
```

# Infrastructure Module Reference

The inventory counts 1403 Python files under 31 immediate subdirectories of `infrastructure/`. Discovery skips names starting with a dot or underscore. The 28 directories with an `__init__.py` file form the package list below. Each count includes Python files in nested directories. The count measures the size of the source tree in files and gives no estimate of execution time.

## Planning and running a study

### `infrastructure.project` (127 files)

Discovers project workspaces and checks their layout.

### `infrastructure.research` (3 files)

Defines research stages and their expected outputs.

### `infrastructure.methods` (10 files)

Connects the manuscript's methods to an ordered plan of executable stages.

### `infrastructure.core` (206 files)

Reads pipeline settings, logs events and records checkpoints.

### `infrastructure.orchestration` (14 files)

Connects the interactive menus to the commands that run each stage.

### `infrastructure.doctor` (14 files)

Diagnoses checkout problems and supports reversible repairs.

## Sources and analysis

### `infrastructure.fonds` (6 files)

Manages curated collections of datasets, references and evidence.

### `infrastructure.search` (77 files)

Queries literature indexes, local collections and scientific databases.

### `infrastructure.reference` (16 files)

Parses citations and converts bibliographic records.

### `infrastructure.scientific` (4 files)

Checks numerical stability and measures function performance.

### `infrastructure.autoresearch` (11 files)

Checks whether a project is ready for automated research runs.

### `infrastructure.sia` (10 files)

Validates task layouts and records metrics across iterative experiments.

## Writing and review

### `infrastructure.documentation` (23 files)

Maintains figure registries, glossaries and API indexes.

### `infrastructure.prose` (9 files)

Analyzes readability and processes Markdown.

### `infrastructure.llm` (57 files)

Prepares prompts and runs optional review and translation tasks.

### `infrastructure.skills` (8 files)

Reads `SKILL.md` descriptors and builds a registry of available skills.

### `infrastructure.tools` (6 files)

Registers tools that projects can invoke.

## Checking the evidence

### `infrastructure.formal_contracts` (5 files)

Checks manuscript blocks against declared evidence requirements.

### `infrastructure.rules` (6 files)

Checks project transitions and the rules for running pipeline stages.

### `infrastructure.benchmark` (4 files)

Scores benchmark runs and compares results against acceptance criteria.

### `infrastructure.provenance` (9 files)

Records which sources and runs produced an artifact and which claims it supports.

### `infrastructure.validation` (91 files)

Checks Markdown, rendered documents and artifact integrity.

### `infrastructure.reporting` (437 files)

Reads test and coverage results and checks publication evidence.

## Rendering and distribution

### `infrastructure.metadata` (3 files)

Normalizes repository addresses and prepares publication metadata.

### `infrastructure.rendering` (135 files)

Converts manuscript sources into documents, web pages and slides.

### `infrastructure.steganography` (15 files)

Produces optional watermarks and file digests.

### `infrastructure.transmission` (6 files)

Creates and checks the pages that identify a rendered release.

### `infrastructure.publishing` (91 files)

Formats citations, prepares release bundles and connects to archives.

## Supporting directories

The inventory also includes `infrastructure/config` for shared settings, `infrastructure/docker` for container builds and `infrastructure/logrotate.d` for log rotation. These directories account for the difference between the two counts in the abstract.

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-6-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-7-start-->
```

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

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-7-end-->
```



---



```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-8-start-->
```

```{=latex}
% transmission-end-bookend
\clearpage
\thispagestyle{empty}
\setlength{\parskip}{0pt}
\setlength{\itemsep}{0pt}
\begin{samepage}
\scriptsize
```

```{=latex}
\section*{END OF TRANSMISSION}\label{end-of-transmission}
```

**Release:** v2.0.0 · DOI `10.5281/zenodo.20419007` · SHA-256 `pending…` · pairing pending

![Integrity QR strip](../figures/transmission_integrity_strip.png){width=88%}

**Prior:** `v1.0.8` · `10.5281/zenodo.20932076` · `b9bc5cf3…` · `v2.0.0` · `10.5281/zenodo.24987671` · `ca30ec30…`

```{=latex}
\end{samepage}
```


<!-- END OF TRANSMISSION -->

```{=html}
<!--template-web-source-2d6eaf7df192edca76138ee6215b6f97c4bc2974414b8d72f41ca98108c5204c-8-end-->
```
