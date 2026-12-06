# Discovery → Export → Synthesis: A Three-Module Architecture

This note explains how `infrastructure/search/`,
`infrastructure/reference/`, and `infrastructure/llm/` compose into a
single agent-shaped workflow without violating the two-layer
architecture (Layer 1 = generic infrastructure, Layer 2 = project code).

## Constraint Recap

* All business logic lives in `infrastructure/` (generic) or
  `projects/<name>/src/` (domain-specific).
* `scripts/` are thin orchestrators.
* Tests exercise real boundaries with local HTTP servers and temporary
  files. See the [testing guide](../development/testing/testing-guide.md).

The literature workflow could have collapsed into one mega-module. We
deliberately split it into **three** along orthogonal dependency lines:

```mermaid
flowchart TB
    subgraph L1 [Layer 1 - Infrastructure - reusable across projects]
        SEARCH["infrastructure/search/literature<br/>network · dedup · cache · enrichment"]
        REF["infrastructure/reference/citation<br/>BibTeX read · write · convert"]
        LLM["infrastructure/llm<br/>Ollama wrapper · prompts · validation"]
    end

    subgraph L2 [Layer 2 - Project-specific orchestration]
        SRC["projects/&lt;name&gt;/src<br/>config · pipeline · synthesis · report"]
    end

    subgraph SCRIPTS [Thin orchestrators - I/O only]
        SCR["projects/&lt;name&gt;/scripts<br/>run_search_pipeline.py · y_figures · z_variables"]
    end

    SEARCH -- "Paper" --> SRC
    REF   -- "BibEntry · .bib" --> SRC
    LLM   -- "(prompt) → str" --> SRC
    SRC   --> SCR

    SEARCH -.contracts.-> REF
    SRC   -- "paper_to_bibentry()" --> REF

    classDef l1 fill:#1e3a8a,stroke:#0f172a,color:#fff
    classDef l2 fill:#0f766e,stroke:#0f172a,color:#fff
    classDef sc fill:#7c2d12,stroke:#0f172a,color:#fff
    class SEARCH,REF,LLM l1
    class SRC l2
    class SCR sc
```

## Why Three Modules

### 1. Ownership

Search adapters own provider requests and normalize results into `Paper`
records. Citation utilities convert those records to BibTeX. Project code
chooses the material to synthesize and supplies prompts to the LLM client.

### 2. Test boundaries

* Search backend tests use real local HTTP servers.
* Citation parsing and formatting can run entirely offline. Reference
  verification supports cache-only checks and explicit live lookups.
* Ollama integration tests are marked `requires_ollama`. See the
  [optional dependency guide](../development/optional-dependencies.md) for setup.

### 3. Dependencies

[`pyproject.toml`](../../pyproject.toml) declares `defusedxml` for provider XML
and `pypdf` for PDF text extraction as base dependencies. Ollama integration
uses `requests`, available in the checkout's `llm` dependency group and the
installed distribution's `llm` extra.

## Boundaries

### `Paper` is the canonical record

The search layer normalizes records into `Paper`. The project converts
them into `BibEntry` values for the bibliography and selects fields such
as abstracts or full text for synthesis prompts. Manuscripts cite the
exported bibliography keys.

### `BibDatabase` is the export contract

Citation keys are the public API across module boundaries: once a
`BibEntry` is in a `BibDatabase`, the manuscript references it by
`citation_key`. The Paper that produced it is gone.

### Errors are values, not exceptions

`SearchResult.errors: dict[str, str]` and `FetchResult.status` make
partial successes visible. The calling project decides which results are
required to proceed.

## Layer-2 Responsibility

A project that uses these modules (e.g.
[`projects/templates/template_search_project/`](../../projects/templates/template_search_project/))
owns:

1. The query (`config.yaml` or env-driven).
2. The choice of backends and enrichment level.
3. The prompts fed to `llm/`.
4. The figures / manuscript glue.

The infrastructure modules contain none of this. They are reusable across
any project that wants the search → bib → LLM shape.

## Anti-Patterns

These would re-couple the modules and undo the split:

* ❌ A `LiteratureClient.to_bibtex()` method calling
  `infrastructure.reference.citation` directly.
* ❌ A `paper_to_bibentry()` that fires off an enrichment fetch when the
  abstract is missing.
* ❌ An LLM prompt embedded in `search/literature/`.
* ❌ A `SearchResult` stored as BibTeX text.

Keep composition policy in the project's `src/` code. Project scripts
pass inputs to that code and write the resulting artifacts.

## See Also

* [`docs/architecture/two-layer-architecture.md`](two-layer-architecture.md)
* [`docs/architecture/thin-orchestrator-summary.md`](thin-orchestrator-summary.md)
* [`docs/core/literature-data-flow.md`](../core/literature-data-flow.md)
