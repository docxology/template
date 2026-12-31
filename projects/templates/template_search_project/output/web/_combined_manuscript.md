```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-0-start-->
```

# Abstract {#sec:abstract}

A search can return two works with the same title. How can a reader tell which one a paper cites? This example follows a query through retrieval, deduplication and bibliography export. In the recorded run, the query *reproducible research optimization* used local and returned 6 distinct records. Of these, 4 had a DOI and 6 had an abstract. The default demonstration uses a fixed local corpus so that a reader can repeat it offline.

An optional deep search accepts multiple keywords and retrieves up to 100 records per keyword. The supplement [@sec:supplemental_s1] uses archived results to show how comparing years and identifiers can prevent a mistaken merge. The results [@sec:results] describe the current run separately.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-0-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-1-start-->
```

# Introduction {#sec:introduction}

Reproducible computational research demands that every claim be traceable back to a stable artifact — code, data, and citations alike [@peng2011reproducible]. Manual literature curation is a well-known bottleneck in such workflows: a graduate student writing a related-work section may spend hours searching arXiv, Crossref, and Google Scholar; copying citations into a `.bib` file by hand; and tracking which papers they have actually read. Three failure modes recur:

1. **Style drift** — hand-edited `.bib` files accumulate formatting inconsistencies that hide real semantic conflicts in version-control diffs.
2. **Stale state** — the bibliography, the reading list, and the manuscript prose drift apart as the project evolves; the citation key in the manuscript no longer matches the entry in `.bib`, or the entry no longer matches the actual paper.
3. **Lost context** — abstracts and full text are read once during search, then discarded; six months later the same paper has to be re-skimmed to recall its contribution.

`template_search_project` exists to demonstrate one disciplined solution. The pipeline outputs are summarised in [@sec:methodology] (overview figure at the start of that section):

* The search module combines results across providers. It uses identifiers to detect duplicates and stores responses by query.
* The reference module reads and writes BibTeX records for the manuscript.
* The reporting module assembles the reading report. When a language model is enabled, the synthesis module supplies optional notes.

A reader can trace a citation from a search result to a bibliography entry and then to the rendered document. The worked example [@sec:supplemental_s1] shows why the title alone can be misleading.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-1-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-2-start-->
```

# Methodology {#sec:methodology}

Two distinct workflows run on top of `infrastructure/search/literature` and `infrastructure/reference/citation`:

* The standard pipeline searches one query, optionally retrieves more metadata and assigns a unique key to each result. It writes the selected records to `output/corpus.json` and exports `output/bibliography/references.bib`. The reading report can include summaries when synthesis is enabled.
* Deep search repeats retrieval for each keyword and combines the results. It keeps per-keyword records under `output/deep_search/`. With unified export enabled, the deduplicated bibliography goes to `output/bibliography/references_deep.bib`.

The standard pipeline is described first in this section; the deep-search workflow is documented in [@sec:deep_search]. Diagnostic figures for the latest pipeline run appear at the end of this section.

## Search

The search stage is intentionally faithful to the standard literature-search pattern documented in foundational optimisation textbooks [@boyd2004convex; @nocedal2006numerical] — a deterministic query, capped result count, and explicit failure isolation between sources — so reviewers familiar with those references can reason about the workflow without learning new abstractions.

A `SearchQuery` is constructed from `config.search`:

```python
SearchQuery(
    text=config.search.query,
    max_results=config.search.max_results,
    year_min=config.search.year_min,
    year_max=config.search.year_max,
)
```

A `LiteratureClient` is constructed with the configured backends. Each backend produces a normalised `Paper` record; the aggregator deduplicates by DOI → arXiv id → normalised (title, year), keeping the highest-scored copy and filling missing fields from the loser.

Per-backend errors are recorded into `SearchResult.errors` rather than raised. A network outage in one backend never breaks the workflow; partial coverage is reported by the final stage.

## Cache

`SearchCache` writes one JSON file per query, named by a 16-character SHA-256 prefix of the canonical query identity. Identical queries (modulo whitespace and case) share a cache entry. Cache files are pretty-printed JSON, version-control-friendly, and contain a `_cached_at` timestamp for optional TTL enforcement.

## Enrichment

Two fetchers populate fields the search backends did not supply:

* `AbstractFetcher` — currently fetches arXiv abstracts via the export API, writes them to `<safe_id>.txt` under the configured cache directory, and re-uses them on subsequent runs.
* `FulltextFetcher` — downloads PDFs (arXiv URL, `paper.pdf_url`, or a caller-supplied override), writes the bytes verbatim to `<safe_id>.pdf`, and extracts text via `pypdf` to `<safe_id>.txt`. Without `pypdf` the PDF is still cached, and the fetcher returns `status="error"` with an informative message; the rest of the pipeline continues.

Both fetchers stamp `paper.abstract` / `paper.fulltext` in place, so downstream stages see enriched records without re-loading.

## Export

For every paper, `paper_to_bibentry()` produces a `BibEntry` whose:

* citation key follows the exemplar's `<author><year><title-word>` convention with stop-word filtering and unicode folding;
* entry type is routed by `venue_type` (journal → `@article`, conference → `@inproceedings`, book → `@book`, preprint → `@article`, etc.);
* fields are emitted in the order observed in `references.bib`: title, author, journal/booktitle, year, volume, number, pages, publisher, edition, isbn, doi, url, abstract, keywords.

A `BibDatabase` collects these entries and `write_bibfile` renders them in the project's house format: 2-space indent, trailing-comma rule, `pages={N--M}`, verbatim DOIs/years, bare unicode.

## Synthesis

Two LLM passes produce the reading report (see `src/pipeline/synthesis.py`):

* **Per-paper synthesis** — `build_paper_block(paper, citation_key, max_fulltext=4000)` renders the paper as a markdown block; `synthesise_per_paper` formats `PROMPT_PER_PAPER` and calls the injected `llm` callable. The prompt requests five sections: CONTRIBUTION, METHOD, EVIDENCE, LIMITATION, TAGS, plus a citation-key reference.
* **Corpus synthesis** — `build_corpus_block` concatenates every paper into a single citation-keyed block; `synthesise_corpus` formats `PROMPT_CORPUS`, which asks for 3–7 thematic clusters, methodological agreements / disagreements (≥ 2 papers each), and three open questions that the corpus does not answer.

Both functions return a `SynthesisResult(kind, prompt, text, paper_id)` record so the prompt is recoverable for reproducibility. The synthesis layer takes a callable `llm: (str) -> str` so tests pass a deterministic local function (no Ollama dependency) and runtime callers pass a thin adapter around `infrastructure.llm.LLMClient`. Determinism in production runs is enforced by `OllamaClientConfig(seed=42, temperature=0.0)`.

The deep-search workflow uses a richer prompt (`src/search/deep_search.py::DEEP_PROMPT`) with seven sections (CONTRIBUTION / METHOD / EVIDENCE / LIMITATIONS / CONNECTIONS / SIGNIFICANCE / TAGS) and a much larger `max_fulltext` budget (400000 characters by default).

## Report

`src/analysis/report.py::write_reading_report` assembles a markdown file with:

* Topic, result count, year filter, and any backend errors at the top.
* A per-source count table.
* One-line summaries for every paper.
* The corpus synthesis (if present).
* All per-paper notes (if present).

Use the bracketed keys in the reading report to locate the corresponding entries in `output/bibliography/references.bib`.

## Diagnostic figures

`scripts/y_generate_search_figures.py` (a thin orchestrator over `src/publish/figures.py`) writes three diagnostic plots into `output/figures/` from `output/search/results.json`. Each figure uses Matplotlib's `Agg` backend so the pipeline runs headlessly in CI; the colour palette is colourblind-safe (Wong, *Nature Methods* 2011).

[@fig:papers_per_source] reports the per-backend contribution counts before deduplication, surfacing which sources actually returned coverage for the configured query. The bar values are read directly from `SearchResult.per_source_counts` (set by `LiteratureClient` *before* the DOI / arXiv-id / title merge step), so a backend that returned five papers all duplicating arXiv hits still scores five here.

![Per-source paper counts read from `SearchResult.per_source_counts` (pre-deduplication contribution per backend). The numeric label above each bar reports the raw count; the y-axis spans `[0, max + headroom]`. Bar order follows `project_config.search.sources`. Empty runs render `(no results)` centred. Generated by `src/publish/figures.py::plot_papers_per_source`.](../figures/papers_per_source.png){#fig:papers_per_source}

[@fig:year_histogram] shows the publication-year distribution *after* the merge step (one bar per unique paper, not per backend hit) — useful for spotting backend coverage gaps in older / newer literature. Papers with no `year` field are dropped silently from the histogram (they remain in the corpus).

![Publication-year histogram of the deduplicated paper roster. One bin per year (no smoothing); the x-axis spans the observed `[min(year), max(year)]` from `result.papers`. Papers with `year is None` are dropped; the y-axis is per-year paper count. Generated by `src/publish/figures.py::plot_year_histogram`.](../figures/year_histogram.png){#fig:year_histogram}

[@fig:score_distribution] shows the per-paper relevance scores returned by the backends, ranked descending. The offline `LocalBackend` sets `Paper.score` to the fraction of query terms found in a paper’s searchable title, abstract, keywords, or author text. This is a lexical match score, not a calibrated relevance probability. A backend that leaves `Paper.score` at its default `0.0` produces a zero-length bar while retaining the paper’s y-axis tick.

![Per-paper backend-reported relevance scores ranked descending (highest at top). Each horizontal bar is one `Paper.score`; long y-tick titles are truncated with an ellipsis. `LocalBackend` scores are query-term match fractions; an unspecified score defaults to `0.0` and yields a zero-length bar. Generated by `src/publish/figures.py::plot_score_distribution`.](../figures/score_distribution.png){#fig:score_distribution}

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-2-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-3-start-->
```

# Results {#sec:results}

**Recorded query.** The search for *reproducible research optimization* returned 6 distinct records from local. Of these, 4 have a DOI and 6 have an abstract. The source breakdown is local=6. The recorded error field is `none`.

**Optional deep search.** The configuration lists 3 keywords (convex optimization; stochastic gradient descent; reproducible research). The recorded result after deduplication is `<deep-search not run>`. The default offline run leaves this stage disabled. The archived examples in [@sec:supplemental_s1] come from a separate search.

When `sources: [local]` is used, this section reports fixture execution only. It must not be read as a claim about empirical literature coverage; a live-provider run requires source-level provenance and a separately reviewed claim boundary.

The diagnostic figures generated for this run are catalogued in [@sec:methodology]: [@fig:papers_per_source] surfaces per-backend coverage, [@fig:year_histogram] surfaces the temporal distribution, and [@fig:score_distribution] surfaces the relevance-score profile. The full determinism contract for each stage is itemised in [@tbl:determinism] of [@sec:reproducibility].

## Checking the counts

Open `output/search/results.json` and compare the identifiers with those in the exported bibliography. Two results can share an author, a year or even a title. Inspect the DOI or arXiv identifier before deciding whether to combine them. The recorded query and field counts are available in `output/data/manuscript_variables.json`.

## Output artefacts

The search writes a reusable corpus to `output/corpus.json`, a bibliography to `output/bibliography/references.bib` and a reading report to `output/reading_report.md`. The manuscript includes additional citation keys through `generated_search.bib`. A model can add reading notes when synthesis is enabled. The default offline run requires no model.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-3-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-4-start-->
```

# Conclusion {#sec:conclusion}

The offline example separates discovery, citation management and optional synthesis. A reviewer can repeat the search over the bundled corpus, inspect the resulting BibTeX database and compare its identifiers with the references in the manuscript.

The small `data/corpus.json` fixture contains records for testing this workflow [@boyd2004convex; @nocedal2006numerical; @nesterov2013gradient; @kingma2014adam; @reddi2018convergence; @peng2011reproducible]. Drawing scientific conclusions from a search would require a documented selection method and an assessment of the underlying studies.

For a live review, preserve the configuration, software revision, query results and selected records. A provider can update its index between two requests. A saved result lets another reader check the selection even after the index changes.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-4-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-5-start-->
```

# Pipeline Internals {#sec:pipeline_internals}

This supplemental section documents the data structures and on-disk artifacts the pipeline produces, for readers who want to extend or audit it.

## Data structures

The Mermaid class diagram in this subsection shows the high-level record relationships through the pipeline. Field-level details are documented in `infrastructure/search/literature/models.py` ([source on GitHub](https://github.com/docxology/template/tree/main/infrastructure/search/literature)) and `src/pipeline/pipeline.py` ([source on GitHub](https://github.com/docxology/template/tree/main/projects/templates/template_search_project/src)).

```mermaid
classDiagram
    class SearchQuery
    class Paper
    class SearchResult
    class BibEntry
    class BibDatabase
    class LiteratureRunArtifacts
    class ManuscriptVariables
    class SynthesisResult

    SearchResult --> SearchQuery
    SearchResult --> "*" Paper
    LiteratureRunArtifacts --> SearchResult
    LiteratureRunArtifacts --> "*" BibEntry : via paper_to_bibentry
    BibDatabase --> "*" BibEntry
```

## On-disk layout

The project keeps committed input data in `data/`, regeneratable outputs in `output/`, and the manuscript source in `manuscript/`. The Mermaid flowchart in this subsection illustrates every artefact the standard pipeline writes:

* `data/corpus.json` — the bundled offline corpus, CI-safe default for `LocalBackend`.
* `output/search/results.json` — raw `SearchResult` JSON from the latest run.
* `output/search/cache/search_<hash>.json` — deterministic `SearchCache` files.
* `output/cache/abs/<safe_id>.txt` — one cached abstract per paper.
* `output/cache/pdf/<safe_id>.{pdf,txt}` — PDF bytes plus extracted text.
* `output/llm/synthesis.md` — corpus-level LLM synthesis (when enabled).
* `output/llm/per_paper/<safe_id>.md` — one per-paper note per paper (when enabled).
* `output/figures/papers_per_source.png`, `year_histogram.png`, `score_distribution.png` — diagnostic figures.
* `output/data/manuscript_variables.json` — substitution table consumed by the resolver.
* `output/corpus.json` — enriched corpus, written in `LocalBackend`-compatible format so it can re-seed a deterministic future run.
* `output/enrichment_log.json` — one entry per fetcher per paper.
* `output/reading_report.md` — final markdown reading report.
* `output/run_summary.json` — one-line metadata for the run.
* `output/bibliography/references.bib` contains the generated BibTeX records.

```mermaid
flowchart TB
    P["projects/templates/template_search_project/"]
    P --> DAT["data/<br/>committed"]
    P --> OUT["output/<br/>generated files"]
    P --> MAN["manuscript/"]

    DAT --> CORP_IN[corpus.json<br/>bundled offline corpus<br/>CI-safe default]

    OUT --> SR["search/"]
    OUT --> CC["cache/"]
    OUT --> LD["llm/"]
    OUT --> FIG["figures/"]
    OUT --> DD["data/"]
    OUT --> CORP_OUT[corpus.json<br/>enriched · LocalBackend-compatible]
    OUT --> ELOG[enrichment_log.json<br/>per-fetch status]
    OUT --> RR[reading_report.md]
    OUT --> RS[run_summary.json]

    SR --> SR_R[results.json<br/>SearchResult]
    SR --> SR_C["cache/search_HASH.json<br/>deterministic SearchCache"]

    CC --> CC_A["abs/SAFE_ID.txt"]
    CC --> CC_P["pdf/SAFE_ID.pdf and .txt"]

    LD --> LD_S[synthesis.md]
    LD --> LD_PP["per_paper/SAFE_ID.md"]

    FIG --> F1[papers_per_source.png]
    FIG --> F2[year_histogram.png]
    FIG --> F3[score_distribution.png]

    DD --> MV[manuscript_variables.json]

    MAN --> CURATED[Curated bibliographies]
    OUT --> BIB[bibliography/references.bib]

    classDef dir fill:#0f172a,stroke:#0f172a,color:#fff
    classDef gen fill:#0f766e,stroke:#0f172a,color:#fff
    classDef src fill:#1e3a8a,stroke:#0f172a,color:#fff
    class P,DAT,OUT,MAN,SR,CC,LD,FIG,DD dir
    class CORP_OUT,ELOG,RR,RS,SR_R,SR_C,CC_A,CC_P,LD_S,LD_PP,F1,F2,F3,MV,BIB gen
    class CORP_IN,CURATED src
```

## Citation-key collision handling

A bibliography key combines an author name, a publication year and a word from the title. Two chapters in the supplement [@sec:supplemental_s1] share the same first choice of key. The standard search keeps the first key and tries letter suffixes in order, beginning with `a` and `b`. It considers suffixes up to three letters long before falling back to a numeric counter.

The pipeline records the final key for each paper and uses that mapping for both the bibliography and the reading report. Deep search assigns keys across all keywords after deduplication [@sec:deep_search].

## Failure isolation

* **A backend is unreachable.** `LiteratureClient` records the message into `result.errors[name]` and continues. The reading report surfaces these errors in a callout block at the top.
* **An abstract fetch fails.** The fetcher records `status="error"` in `enrichment_log.json` and the paper keeps its existing (possibly empty) abstract.
* **A PDF fetch fails or `pypdf` is missing.** Same pattern — the PDF, if downloaded, is still cached on disk. The reading report does not reference the missing fulltext.
* **The LLM is unreachable or unconfigured.** `scripts/run_search_pipeline.py` logs a warning and skips the synthesis stage entirely — `output/llm/` is left empty and the reading report omits both the per-paper-notes and cross-corpus sections. No placeholder text is ever written into the archive, so a missing LLM is observable from the absence of those sections rather than from a fake "(LLM unavailable)" string.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-5-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-6-start-->
```

# Reproducibility {#sec:reproducibility}

To repeat a computation, a reader needs the inputs as well as the code [@peng2011reproducible]. The default search reads the bundled `data/corpus.json`. Abstract fetching, full text retrieval and language model synthesis are disabled. This makes it possible to repeat the query without a network connection.

## Checking a second run

Use two clean copies of the same revision with the recorded dependencies. From the repository root in each copy, run the standard search.

```sh
uv run python projects/templates/template_search_project/scripts/run_search_pipeline.py
```

Compare the selected identifiers in `output/search/results.json`, then the citation keys and fields in `output/bibliography/references.bib`. If the records agree but a chart differs, check the plotting environment. [@tbl:determinism] lists the inputs to check at each step.

| Stage | What to preserve | What can change |
|---|---|---|
| Cached search | Query and response | Cache expiry |
| Live search | Provider and retrieval time | Index contents |
| Deduplication | Identifiers and input order | Metadata quality |
| Citation keys | Titles and ordering | Collision suffixes |
| BibTeX export | Records and writer version | Field formatting |
| Abstract retrieval | Cached abstracts | Provider updates |
| Full text | PDF and extractor version | Extracted text |
| Synthesis | Prompt, model and seed | Generated wording |
| Figures | Data and plotting environment | Layout and fonts |

: Conditions for repeating the same search and presentation steps. {#tbl:determinism}

## Switching to live search

Select the desired providers under `project_config.search.sources`. Record the exact query, time, provider responses and errors with the run. To study a change in the deduplication rule, apply both rules to the same saved responses. Repeating the live query could also change the input set and obscure the effect of the rule.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-6-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-7-start-->
```

# Deep Search {#sec:deep_search}

The deep-search workflow extends the standard literature pipeline along three axes: **breadth** (multi-keyword fan-out), **depth** (full enrichment of every paper, abstract + PDF fulltext), and **archival quality** (per-paper multi-section LLM reading notes saved as standalone markdown). It is invoked from the same configuration file but a separate orchestrator script.

## Configuration

The `deep_search:` block in `manuscript/config.yaml` controls the run. The most-used knobs:

* `keywords` — list of free-text queries (each becomes one `SearchQuery`).
* `max_results_per_keyword` — per-keyword cap (100 by default; honoured by the aggregator after dedup).
* `sources` — backend list, same vocabulary as the standard pipeline (`arxiv`, `crossref`, `local`, `paperclip`).
* `fetch_abstracts` / `fetch_fulltext` — when both are `true`, every returned paper has its abstract fetched (arXiv export API) and (where a PDF URL is available) its fulltext extracted via `pypdf`. Cached on disk under `output/cache/abs/` and `output/cache/pdf/`.
* `llm_per_paper` — when `true` and Ollama is reachable, each paper gets a multi-section markdown reading note generated by the local LLM. When `false`, or when the LLM stack is genuinely unreachable at runtime, the per-paper note is written with only the abstract / fulltext-excerpt sections; the synthesis section is omitted entirely (no placeholder text). The composer's Supplemental S1 also drops the per-paper synthesis subsection in that case rather than emitting empty rows.
* `write_unified_bibtex` enables the combined bibliography. The configuration selects its destination through `unified_bibtex_path`.

## Pipeline shape

The project reads the keyword list and search limits from `manuscript/config.yaml`. Each keyword produces a query. After optional enrichment, the project combines the results, removes duplicates and assigns citation keys. The unified bibliography is written to `output/bibliography/references_deep.bib` when enabled.

```mermaid
flowchart TB
    CFG[deep_search block of config.yaml]
    CFG --> KW{{For each keyword}}
    KW --> SEARCH[SearchQuery · max_results_per_keyword]
    SEARCH --> CLIENT[LiteratureClient<br/>aggregates arxiv · crossref · local · paperclip]
    CLIENT --> ENRICH[AbstractFetcher + FulltextFetcher<br/>cached on disk]
    ENRICH --> KEYS[paper_to_bibentry<br/>collision-free keys]
    KEYS --> LLMQ{LLM per-paper?}
    LLMQ -- yes --> LLM[Ollama LLMClient<br/>DEEP_PROMPT · 7 sections]
    LLMQ -- no --> SKIP[skip synthesis · no placeholder]
    LLM --> NOTE[output/deep_search/&lt;slug&gt;/per_paper/&lt;safe_id&gt;.md]
    SKIP --> NOTE
    NOTE --> KR[KeywordResult]

    KR --> AGG[merge_papers across all keywords]
    AGG --> BIB[unified BibTeX<br/>references_deep.bib]
    AGG --> AJSON[aggregate.json]
    AGG --> AMD[aggregate_report.md]

    classDef cfg fill:#0f172a,stroke:#0f172a,color:#fff
    classDef proc fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef llm fill:#7c2d12,stroke:#0f172a,color:#fff
    classDef out fill:#0f766e,stroke:#0f172a,color:#fff
    class CFG,KW,LLMQ cfg
    class SEARCH,CLIENT,ENRICH,KEYS,KR,AGG proc
    class LLM,SKIP llm
    class NOTE,BIB,AJSON,AMD out
```

## Reading a generated note

When a language model is enabled, the prompt asks for the contribution, method, evidence, limitations, connections to other work, significance for the query and subject tags. A useful check is to compare the claim with the cited experiment or proof. The note should also identify what the evidence leaves open.

The prompt limits comparisons to works named in the input. A reviewer can check that constraint against the original passages. When synthesis is disabled, the retrieved records remain available for manual reading.

## On-disk layout

A successful deep-search run writes the following artefacts (paths shown relative to the project root); a Mermaid tree in this subsection depicts the same hierarchy:

* `output/deep_search/aggregate.json` — every unique paper across keywords.
* `output/deep_search/aggregate_report.md` — cross-keyword markdown summary.
* `output/deep_search/run_summary.json` — one-line metadata for the run.
* `output/deep_search/<keyword_slug>/papers.json` — enriched per-keyword paper list.
* `output/deep_search/<keyword_slug>/reading_report.md` — per-keyword markdown summary.
* `output/deep_search/<keyword_slug>/per_paper/<safe_id>.md` — one reading note per paper.
* `output/bibliography/references_deep.bib` holds the optional unified export.

```mermaid
flowchart TB
    P["projects/templates/template_search_project/"]
    P --> OUT["output/deep_search/"]
    P --> BIB[output/bibliography/references_deep.bib]

    OUT --> AGG[aggregate.json<br/>every unique paper]
    OUT --> AMD[aggregate_report.md<br/>cross-keyword summary]
    OUT --> RS[run_summary.json<br/>one-line metadata]
    OUT --> KW1["&lt;keyword_slug_1&gt;/"]
    OUT --> KW2["&lt;keyword_slug_2&gt;/"]
    OUT --> KW3["&lt;keyword_slug_3&gt;/"]

    KW1 --> KW1_P[papers.json]
    KW1 --> KW1_R[reading_report.md]
    KW1 --> KW1_PP["per_paper/<br/>SAFE_ID.md per paper"]

    classDef d fill:#0f172a,stroke:#0f172a,color:#fff
    classDef f fill:#0f766e,stroke:#0f172a,color:#fff
    classDef bib fill:#1e3a8a,stroke:#0f172a,color:#fff
    class P,OUT,KW1,KW2,KW3,KW1_PP d
    class AGG,AMD,RS,KW1_P,KW1_R f
    class BIB bib
```

## Determinism

Three caches make this workflow replayable:

1. `SearchCache` (`output/search/cache/search_<hash>.json`) — keyed on canonical query identity per keyword.
2. Abstract cache (`output/cache/abs/<safe_id>.txt`).
3. Fulltext cache (`output/cache/pdf/<safe_id>.{pdf,txt}`).
4. LLM seed (`project_config.deep_search.llm_seed: 42`) + temperature (`0.0`).

Commit any subset of these caches to version control to freeze a run.

## Paperclip backend

The [Paperclip backend](https://paperclip.gxl.ai) is optional.

1. Open the Search project directory under `projects/templates/`.
2. Copy `.env.example` to `.env` if you do not already have that file.
   Set `PAPERCLIP_API_KEY` in `.env` and keep the file out of Git.
3. Add `paperclip` to `project_config.deep_search.sources`.

The orchestrator scripts auto-load `.env` via the lightweight
`src.dotenv` module before constructing the backend list. The
`PaperclipBackend` adapter mirrors the wire protocol of the official
`gxl_paperclip` Python SDK: `POST /papers` with an `X-API-Key` header
and a JSON-RPC `tools/call` envelope. We support both the modern
`structuredContent.papers` response shape and the older text-only
`content[].text` shape (best-effort regex extraction).

Failure-isolation: any per-backend error (including a method-rejection response
the production endpoint may return during migration) is captured into
`SearchResult.errors[paperclip]` and the run continues. See
`output/deep_search/<keyword>/papers.json` and the aggregate
`run_summary.json` for the recorded errors.

## CLI

```bash
# Run with everything from config.yaml (assumes project_config.deep_search.enabled: true)
uv run python projects/templates/template_search_project/scripts/run_deep_search.py

# Force-enable without touching config.yaml
uv run python projects/templates/template_search_project/scripts/run_deep_search.py --enable

# Override keyword list at the command line
uv run python projects/templates/template_search_project/scripts/run_deep_search.py \
    --enable --keyword "convex optimization" --keyword "stochastic gradient descent"

# Skip LLM stage even when config enables it
uv run python projects/templates/template_search_project/scripts/run_deep_search.py --enable --no-llm

# Bypass cache (writes still happen)
uv run python projects/templates/template_search_project/scripts/run_deep_search.py --enable --no-cache

# Local-corpus mode (offline · CI-friendly)
uv run python projects/templates/template_search_project/scripts/run_deep_search.py \
    --enable --corpus projects/templates/template_search_project/data/corpus.json
```

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-7-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-8-start-->
```

\newpage

# Supplemental S1. Checking a search result {#sec:supplemental_s1}

A repeated title can hide two different publications. Consider the first two entries for each keyword in the [archived search tables](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/docs/deep_search_snapshot.md). We use the recorded order so the selection can be repeated without rerunning a search.

## Which records belong together?

**Convex optimization.** The chapters on convex optimization problems [@anon2004convex] and convex functions [@anon2004convexa] share a publication year. Their distinct chapter identifiers let us cite them separately.

**Stochastic gradient descent.** A record about speech disambiguation [@gwozdz2018stochastic] and one titled *Stochastic gradient descent* [@wang2018stochastic] match the same query. The shared phrase alone tells us little about which record a reader needs.

**Reproducible research.** Two records for *Introducing Reproducible Research* name the same author [@gandrud2018introducing; @gandrud2020introducing]. Their years, page ranges and ISBNs differ. Merging by title would lose the distinction between the editions.

## Repeat the check

Look up the two Gandrud entries in the [curated bibliography](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/manuscript/references_deep.bib). Compare the year and ISBN fields, then follow the DOI links in the archived tables. Record which edition supplied the passage you intend to cite. The keyword search found both records. Choosing the edition requires checking the source.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-8-end-->
```



---



```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-9-start-->
```

# References {#sec:references}

The project keeps two curated bibliographies. The [standard bibliography](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/manuscript/references.bib) supports the offline demonstration. The [deep-search bibliography](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/manuscript/references_deep.bib) preserves the records examined in [@sec:supplemental_s1].

A new search writes a separate database under `output/bibliography/`. During manuscript preparation the project checks records with matching keys, preserves the curated entries and writes additional citations to `generated_search.bib`. Conflicting metadata stops the build. The renderer reads the combined set of bibliography files in the prepared manuscript directory.

Follow the [rendering guide](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/docs/rendering_pipeline.md) to compose an additional supplement from a new deep search. The archived example remains available for comparison.

```{=html}
<!--template-web-source-5d202bb16e277f5af5632d8d30c32ff3b30260206096432d1dd0d7b079c7b17f-9-end-->
```
