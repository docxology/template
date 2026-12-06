# Literature Data Flow

A literature search produces candidate records. Manuscript rendering consumes
a prepared bibliography and the citations in the manuscript. The
[Search exemplar](../../projects/templates/template_search_project/README.md)
shows how the two stages connect while preserving the authored bibliography.

## Stages

```mermaid
flowchart TB
    QUERY["SearchQuery"] --> CLIENT["LiteratureClient"]
    CLIENT --> SOURCES["Configured backends"]
    SOURCES --> RESULTS["Deduplicated SearchResult"]
    RESULTS --> CANDIDATES["Candidate corpus and BibTeX"]
    RESULTS -.-> ENRICH["Optional abstract and full-text retrieval"]
    ENRICH --> CANDIDATES
    ENRICH -.-> NOTES["Optional LLM reading notes"]
    CANDIDATES --> PROJECTION["Generated bibliography projection"]
    CURATED["Authored manuscript and bibliography"] --> PROJECTION
    PROJECTION --> RENDER["Hydrated manuscript and renderer"]
```

[`LiteratureClient`](../../infrastructure/search/literature/client.py) queries
configured backends, records per-source failures, merges papers, and applies
the query's year and result limits. The [search module guide](../modules/literature-search-and-references.md)
describes the backend and cache controls.

The Search exemplar defaults to its checked-in local fixture. From a
[prepared checkout](../guides/startup-and-setup.md), run its standalone
search step without a model:

```bash
uv run --no-sync --offline python \
  projects/templates/template_search_project/scripts/run_search_pipeline.py --no-llm
```

The fixture exercises the workflow. Use the [bounded retrieval lane](../../projects/templates/template_search_project/docs/unpaid-acceptance.md)
and retain provider provenance for claims about a real search.

## On-disk layout

Paths in this table are relative to the exemplar root. The
[project configuration](../../projects/templates/template_search_project/manuscript/config.yaml)
owns the defaults.

| Producer | Outputs |
| --- | --- |
| Standard search step | `output/search/results.json`, `output/corpus.json`, `output/bibliography/references.bib`, `output/reading_report.md`, and `output/run_summary.json` |
| Optional enrichment and synthesis | Retrieval material under `output/cache/`, `output/enrichment_log.json` when fetches are recorded, and notes under `output/llm/` when a configured model produces them |
| Manuscript hydration | Copies the authored bibliography from `manuscript/` and adds `output/manuscript/generated_search.bib` and `output/bibliography_projection.json` |
| PDF renderer | When PDF is enabled, generates the combined PDF under `output/pdf/` |

The [bibliography projector](../../projects/templates/template_search_project/src/template_search_project/publish/bibliography.py)
adds generated keys alongside curated entries and rejects identity conflicts.
Review retrieval results and check primary sources before citing a candidate.
For a new project, export candidate BibTeX to a working file, then merge the
reviewed entries into the authored bibliography under version control.

## Stage idempotency

`SearchCache` replays cached query results. Use `--no-cache` to bypass cache
reads after changing backends, corpus contents, or retrieval context. Use a
reviewed, versioned corpus with `LocalBackend` when the input must be replayed
later. Abstract and full-text caches are working data. Record source identity,
model identity, prompts, parameters, and input and output hashes for any
synthesis used in research, and compare actual runs before claiming repeatability.

## Failure surfaces

- Inspect `SearchResult.errors` and the per-source counts. The literature CLI's
  `search` command returns a failure status on backend errors unless you select
  `--tolerate-errors`. The `to-bibtex` command annotates partial results in a
  BibTeX comment and still returns success.
- The exemplar's fetchers record retrieval or extraction failure in
  `output/enrichment_log.json` when enrichment runs. A cached PDF can have
  failed text extraction.
- Check bibliography validation, indexed metadata, and the adjacent manuscript
  claim as separate review steps. Use the [literature workflow guide](../guides/literature-workflow-guide.md)
  for the review commands.
