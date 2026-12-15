# `infrastructure/search/literature/`

Multi-source literature search with failure-isolated aggregation,
DOI/arXiv-aware deduplication, deterministic JSON caching, and abstract
/ fulltext enrichment.

```mermaid
flowchart LR
    Q[SearchQuery] --> CLIENT[LiteratureClient]
    CLIENT --> ARXIV[ArxivBackend]
    CLIENT --> CROSSREF[CrossrefBackend]
    CLIENT --> LOCAL[LocalBackend]
    CLIENT --> PAPERCLIP[PaperclipBackend]
    ARXIV --> MERGE{{merge_papers}}
    CROSSREF --> MERGE
    LOCAL --> MERGE
    PAPERCLIP --> MERGE
    MERGE --> RES[SearchResult]
    RES --> ABS[AbstractFetcher]
    RES --> FULL[FulltextFetcher]
    ABS --> ENRICHED[Enriched papers]
    FULL --> ENRICHED
    CACHE[(SearchCache)] -. read/write .- CLIENT

    classDef api fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef agg fill:#0f766e,stroke:#0f172a,color:#fff
    classDef ext fill:#7c2d12,stroke:#0f172a,color:#fff
    class Q,RES,ENRICHED api
    class CLIENT,MERGE,ABS,FULL,CACHE agg
    class ARXIV,CROSSREF,LOCAL,PAPERCLIP ext
```

## Files

| File | Role |
|---|---|
| `models.py` | `Paper`, `SearchQuery`, `SearchResult`, `merge_papers` |
| `base.py`, `http_client.py` | `SearchBackend` ABC, `BackendError`, and the `HttpClient` protocol/`UrllibHttpClient` |
| `arxiv_backend.py`, `crossref_backend.py`, `local_backend.py`, `paperclip_backend.py` | The 4 concrete backends (re-exported by the `backends/` package) |
| `client.py` | `LiteratureClient` aggregator |
| `cache.py` | `SearchCache` JSON-file cache |
| `fulltext.py` | `AbstractFetcher`, `FulltextFetcher`, `enrich_papers`, `write_corpus` |
| `cli.py` | `search` / `to-bibtex` subcommands |

## Quick reference

```python
from infrastructure.search.literature import (
    LiteratureClient,
    SearchQuery,
    ArxivBackend,
    CrossrefBackend,
    LocalBackend,
    PaperclipBackend,
    AbstractFetcher,
    FulltextFetcher,
    SearchCache,
)
```

For agent-oriented API examples see [SKILL.md](SKILL.md); for invariants
and editing rules see the parent module's
[`AGENTS.md`](../AGENTS.md).

<!-- foam-orphan-nav:start (hand-maintained: links sub-docs so they are reachable; no generator refreshes or validates this block) -->

## Directory & sub-document map

Navigation links to in-tree documents (keeps them discoverable):

- [Literature backends package](backends/AGENTS.md)
- [infrastructure/search/literature/backends/](backends/README.md)

<!-- foam-orphan-nav:end -->

### Unpaid HTTP access challenges

Recognized browser access challenges retain their original HTTP body, status,
headers and process receipt and remain unavailable (`LiteratureBlocked`). The
HTML recognizer requires either the Radware CAPTCHA markers or the complete
Client Challenge title, fixed challenge script route, `noscript` section and
JavaScript instructions. It does not execute challenge scripts. Other HTML and
malformed PDF responses still fail PDF extraction; DOI, license, candidate and
deadline checks are unchanged. A blocked access attempt can proceed through the
existing bounded full-text candidate route, and cannot satisfy full-text itself.

HTTP error attempts retain optional error_response_headers DATA for Retry-After and X-RateLimit-Limit, Remaining, Credits-Used and Reset only. Each fixed field is observed with a bounded numeric/date value, absent, or unavailable with a value-free reason; duplicate, invalid and oversized values are never echoed. A single valid Retry-After number or HTTP date schedules a retry only when the wait fits the existing worker deadline. Without that guidance, HTTP 429 responses from api.crossref.org use waits of 25 and 50 seconds. Other retryable failures keep the two and four second waits. The worker blocks after at most three attempts. Rate-limit observations alone never determine the retry schedule. Arbitrary headers, cookies, credentials and HTTP error bodies are not added to this record.
