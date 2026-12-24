# Retrieval and De-duplication

Retrieval dispatches the configured query across {{N_ENGINES}} independent literature
engines ({{ENGINE_LIST}}). Each engine is an isolated adapter exposing a uniform
`search(query) -> list[Record]` interface; engines that are keyless — arXiv, OpenAlex
[@priem2022openalex], Crossref [@hendricks2020crossref], PubMed/Entrez
[@sayers2022entrez], SovietRxiv / RussiaRxiv, ChinaRxiv, Europe PMC, and bioRxiv/medRxiv —
need no credentials, while Semantic Scholar [@kinney2023semantic] uses a key when present.
SovietRxiv is a translated archive of Soviet-era scientific preprints sourced from
Math-Net.Ru and CyberLeninka [@sovietrxiv]; ChinaRxiv serves translated Chinese preprints
from ChinaXiv via the same unified API. Both retain original-language PDFs alongside each
translation, and their polite rate-limit pool (300/min vs 30/min anonymous) is activated
by an optional `X-API-Email` header. Europe PMC is a keyless biomedical aggregator
covering PubMed, PMC, patents, and preprints in a single search call. bioRxiv/medRxiv
share one unified date-window + cursor API; unlike the other engines it is not a
free-text search endpoint, so the adapter walks the date window page by page and
keeps only records whose title and abstract match every query term client-side.
Optional full-text resolution queries Unpaywall
[@piwowar2018state] for open-access locations. **Multiple dispatch degrades gracefully**:
an engine that is disabled in the configuration, lacks a required key, or cannot reach
the network returns a *skipped* status, and the run completes from the remaining engines
plus the committed offline corpus.

## Engine Details

Each engine adapter follows a uniform contract: a module-level API URL constant, a pure
`_parse_*` parser function, and a `search_*` entry point with pagination, retry, and
graceful error handling. All functions accept an injectable `base_url` parameter for
hermetic testing with `pytest-httpserver` — no engine hardcodes its URL inside the
function body.

| Engine | Rate limit | Pagination | Auth |
| --- | --- | --- | --- |
| arXiv | 3s between requests | 100/page, offset | Keyless |
| Semantic Scholar | 1 req/s (unauth.) | 100/page, offset | Optional key |
| OpenAlex | Polite pool (mailto) | 200/page, cursor | Keyless |
| Crossref | Polite pool (mailto) | 1,000/page, offset | Keyless |
| PubMed | NCBI usage policy | retstart/retmax | Keyless |
| SovietRxiv | 30/min (300/min polite) | 1–100/page, cursor | `X-API-Email` |
| ChinaRxiv | 30/min (300/min polite) | 1–100/page, cursor | `X-API-Email` |
| Europe PMC | about 10 req/s (undocumented hard limit) | Up to 1,000/page | Keyless |
| bioRxiv/medRxiv | No documented limit | 100/page fixed, cursor | Keyless |

Every new search writes `output/data/retrieval_report.json`, a timestamp-free report
that records each attempted, skipped, or failed source with fetched, new-record, and
duplicate counts. A zero-result response is therefore distinguishable from a disabled
adapter or an HTTP failure. The committed corpus predates that report contract, so this
paper intentionally does not reconstruct source-specific counts from the merged corpus.

## Canonical Identifier Hierarchy

The pipeline ranks identifiers as DOI $>$ PMID $>$ arXiv ID $>$ Semantic Scholar
ID $>$ OpenAlex ID, with a stable digest of the normalized title as a fallback.
It strips DOI resolver prefixes and ignores case. For duplicate keys it keeps
the record with the largest number of populated optional fields. Identifier
counts were {{DOI_COUNT}} for DOI, {{OPENALEX_ID_COUNT}} for OpenAlex and
{{ARXIV_ID_COUNT}} for arXiv. The fixture contains {{RETRIEVED_CORPUS_SIZE}} records.
The union of search phases contains {{PHASE_CORPUS_SIZE}} unique records. Of the
{{ANALYZED_CORPUS_SIZE}} records in the separate bibliometric analysis,
{{TEMPORAL_TOTAL_PAPERS}} date from {{YEAR_START}} to {{YEAR_END}}.

## Relevance Filtering

After deduplication, we match any keyword ({{KEYWORDS_RELEVANCE}}) in titles
or abstracts, ignoring case. An empty list skips this step. The search applies
its configured year cutoff. The bibliometric series starts in {{YEAR_START}}.
