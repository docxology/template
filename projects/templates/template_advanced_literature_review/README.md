# Reproducible Multi-Phase Literature-Review Pipeline

A public pipeline exemplar that implements multi-phase search, provenance-aware
filtering, corpus description, and optional model-backed analysis. It is a
reproducibility template, not a completed empirical domain review.

![Multi-phase literature-review corpus summary generated from the committed synthetic fixture run](output/figures/field_summary.png)

## Overview

The exemplar demonstrates a **three-phase search strategy** that combines:

1. **Phase-based query refinement**: Sequential phases targeting different aspects of a domain
2. **Deterministic filtering**: Publication year, citation count, venue quality filters
3. **LLM-based content filtering**: Abstract classification for study type and relevance
4. **Cross-phase validation**: Citation analysis and configured overlap checks

The committed default run uses a synthetic fixture corpus. Live retrieval,
full-text assessment, and optional LLM stages must be enabled explicitly and are
reported as pending when they did not run. The methods are informed by
systematic-review reporting practice, but the repository does not claim a
completed systematic review without live retrieval, a documented protocol, and
domain-expert assessment.

The additional bounded unpaid phase-provenance, screening, classification and
licensed full-text acceptance lane is documented in [unpaid acceptance](docs/unpaid-acceptance.md).

## When to use this template

Use this template when one review question needs distinct retrieval phases,
phase-specific filters, and explicit cross-phase provenance. For a single-term
review without phased comparison, start from `template_literature_meta_analysis`
instead. See `STANDALONE.md` for the fork checklist and template-integrity gates.

## Publication and rendering

This exemplar is an explicit public draft: its publication status and repository
identity come from `manuscript/config.yaml`, while the committed offline replay
and claim ledger provide the reproducible evidence boundary. Run it in the
[template monorepo](https://github.com/docxology/template) with:

```bash
uv run python scripts/pipeline/stage_01_test.py \
  --project templates/template_advanced_literature_review --project-only
uv run python scripts/pipeline/stage_03_render.py \
  --project templates/template_advanced_literature_review
```

Do not present a DOI or published-platform status until one is recorded in the
project config and the generated publication records are refreshed.

## Features

### Multi-Phase Search Architecture
- **Phase 1**: Foundational literature discovery with broad queries
- **Phase 2**: Technology-specific or method-specific focused search
- **Phase 3**: Detailed analysis of specific phenomena or applications
- Cross-phase deduplication with provenance tracking

### Intelligent Filtering
- **Deterministic filters**: Year ranges, citation thresholds, venue patterns
- **LLM classification**: Study type (observational/theoretical/review), content relevance
- **Quality gates**: Configured phase checks with explicit fixture/live status

### Advanced Analytics
- Phase overlap analysis (Jaccard similarity)
- Cross-phase citation validation
- Temporal evolution tracking across phases
- Knowledge graph extraction with phase-aware hypothesis scoring

### Reproducible Pipeline
- Configuration-driven template variables
- Automated figure generation
- PDF manuscript rendering
- Contract tests for phase filtering, provenance, local HTTP integration, and configuration

## Quick Start

1. **Configure your domain** in `manuscript/config.yaml`:
   ```yaml
   project_config:
     search_phases:
       phase_1_foundation:
         queries: ["your domain terms"]
         engines: {arxiv: true, openalex: true}
         deterministic_filters: {min_year: 2015}
   ```

2. **Prepare the project and its fixture**:
   Use the explicit SDK/Meta-wheel
   [standalone environment](STANDALONE.md#standalone-environment) for an
   independent checkout, or the
   [shared run surface](https://github.com/docxology/template/blob/main/projects/README.md#run-surface)
   for a canonical checkout. The default lane replays a **synthetic** exoplanet
   fixture. From the prepared project root, follow the
   [single corpus/replay recipe](STANDALONE.md#multi-phase-corpus).
   A clean export omits `output/`, so generate its missing local fixture
   explicitly; never overwrite an actual live corpus to satisfy this step.
   Missing data is not silently replaced with live search.

   Live retrieval is a separate authorized opt-in from that prepared project
   root; it requires actual provider preparation and retained provenance:

   ```bash
   .venv/bin/python scripts/01_multi_phase_search.py --live
   ```

3. **Execute analysis from the same prepared project root**:
   ```bash
   .venv/bin/python scripts/02_meta_analysis_pipeline.py
   .venv/bin/python scripts/04_generate_figures.py
   .venv/bin/python scripts/05_inject_variables.py
   ```

4. **Render manuscript** from the template repository root:
   ```bash
   uv run --no-sync --offline python scripts/pipeline/stage_03_render.py --project templates/template_advanced_literature_review
   ```

The first fixture replay prints `output/data/phase_metadata.json`; it checks the
phase machinery over synthetic records, not retrieval freshness or empirical
astronomy. Rendering uses the separate prepared monorepo
[dispatch/tool contract](https://github.com/docxology/template/blob/main/docs/RUN_GUIDE.md).

## Configuration

The template is configured through `manuscript/config.yaml`:

### Search Phases
Each phase defines:
- **Query sets**: Multiple search terms targeting different aspects
- **Engine selection**: Which databases to query (arXiv, OpenAlex, etc.)
- **Result limits**: Papers per query and total phase limits
- **Dependencies**: Which previous phases this phase builds upon

### LLM Filters
Content-based filtering using local LLM:
- **Study type classification**: Observational vs theoretical vs review
- **Content relevance**: Domain-specific abstract analysis
- **Quality screening**: Method-specific inclusion criteria

### Analysis Configuration
- **Sampling rates**: LLM processing fraction for large corpora
- **Hypothesis definitions**: Domain-specific research questions
- **Subfield taxonomies**: Keyword-based paper classification

## Example: Exoplanet Atmospheric Composition

The default configuration demonstrates a three-phase pipeline over a synthetic
fixture corpus for exoplanet-atmosphere research:

1. **Foundation Phase**: General atmospheric studies (2010+, 5+ citations)
2. **JWST Phase**: James Webb Space Telescope observations (2020+, new field)
3. **Molecular Phase**: Specific atmospheric molecule detections (2015+)

LLM filters are configured but not implied to have executed in the fixture run;
their status is carried into the generated evidence and manuscript variables.

## Architecture

```
template_advanced_literature_review/
├── scripts/
│   ├── 01_multi_phase_search.py     # Multi-phase search orchestrator
│   ├── 02_meta_analysis_pipeline.py # Phase-aware analysis
│   └── ...
├── src/
│   ├── literature/                  # Search engine interfaces
│   ├── multi_phase/                 # Phase filtering and provenance
│   ├── analysis/                    # Bibliometric analysis
│   ├── knowledge_graph/             # LLM-based extraction
│   └── manuscript/variables/        # Template variable injection
├── manuscript/
│   ├── config.yaml                  # Complete configuration
│   ├── 00_abstract.md              # Multi-phase aware abstract
│   └── ...
└── tests/                           # Comprehensive test suite
```

## Extending the Template

### Adding New Phases
1. Define phase in `config.yaml` under `search_phases`
2. Specify queries, engines, and filters
3. Add LLM filters if needed
4. Update manuscript variables for new phase metrics

### Custom LLM Filters
```yaml
llm_filters:
  custom_filter:
    name: "Custom Classification"
    prompt: "Classify this abstract: {abstract}"
    apply_to_phases: ["phase_1"]
    keep_values: ["relevant"]
```

### Domain Adaptation
1. Replace search queries with domain terms
2. Update deterministic filters (years, venues, citations)
3. Modify hypothesis definitions
4. Adapt manuscript templates and variable extractors

## Dependencies

- Python 3.14+ (see `pyproject.toml`)
- Access to the configured retrieval providers; supply credentials when a provider requires them
- Optional local LLM server for model-backed filtering when explicitly enabled
- Standard scientific Python stack (pandas, matplotlib, networkx)

For executable SDK/Meta preparation, use
[STANDALONE.md](STANDALONE.md#standalone-environment), not a sibling source path
or an assumed PyPI release. Initial third-party dependency preparation may need
package access or a prepared cache.

Provider ordering is **Literature Meta's intended 0.2.0 → its actual
committed-source provider wheel → Advanced's intended 0.2.0 consumer**.
Prepare the genuine SDK version declared in `pyproject.toml`, qualify Meta's
own source, and bind the resulting provider to its real source commit and
artifact digest before installing it for Advanced. A version string, sibling
checkout, or local wheel import is not a provider publication/adoption receipt.
Advanced must consume the declared `template-literature-meta-analysis==0.2.0`
package, not copied shared modules; retain provider and consumer acceptance
separately. Both intended versions remain pending until their owners actually
publish them; Meta's historical DOI identities are not a new release.

## Citation

<!-- PUBLISHING-STATUS:START (generated by infrastructure.publishing.status_report) -->
**A Reproducible Multi-Phase Literature-Review Pipeline for Exoplanet Atmospheres** · intended v0.2.0 (unreleased) · CC-BY-4.0 · Daniel Ari Friedman

Intended release: v0.2.0 — unreleased.
No prior published release is recorded; repository links identify source only.

Repository: [docxology/template_advanced_literature_review](https://github.com/docxology/template_advanced_literature_review)

Publishing surface — 21 platforms, 0 published for the intended release:

| Platform | Tier | Status | Reference | Credentials |
| --- | --- | --- | --- | --- |
| zenodo | first-class | ⚪ available | — | `ZENODO_API_TOKEN` |
| github | first-class | ⚪ available | [docxology/template_advanced_literature_review](https://github.com/docxology/template_advanced_literature_review) | `GITHUB_TOKEN` |
| arxiv | first-class | ⚪ available | — | — |
| pypi | first-class | ⚪ available | — | `PYPI_TOKEN`, `TESTPYPI_TOKEN` |
| ipfs_pinata | first-class | ⚪ available | — | `PINATA_JWT` |
| ipfs_web3storage | first-class | ⚪ available | — | `WEB3_STORAGE_TOKEN` |
| software_heritage | first-class | ⚪ available | — | — |
| github_pages | first-class | ⚪ available | [docxology/template_advanced_literature_review](https://github.com/docxology/template_advanced_literature_review) | `GITHUB_TOKEN` |
| cloudflare_pages | first-class | ⚪ available | — | `CLOUDFLARE_API_TOKEN` |
| netlify | first-class | ⚪ available | — | `NETLIFY_AUTH_TOKEN` |
| huggingface_hub | first-class | ⚪ available | — | `HUGGINGFACE_TOKEN`, `HF_TOKEN` |
| osf | first-class | ⚪ available | — | `OSF_TOKEN` |
| alphaxiv | first-class | ⚪ available | — | `ALPHAXIV_API_KEY`, `ALPHAXIV_TOKEN` |
| amazon_kdp | documented | 🟡 planned | — | `AMAZON_KDP_EMAIL`, `AMAZON_KDP_PASSWORD` |
| google_play_books | documented | 🟡 planned | — | `GOOGLE_PLAY_BOOKS_SERVICE_ACCOUNT_JSON` |
| gumroad | documented | 🟡 planned | — | `GUMROAD_ACCESS_TOKEN` |
| leanpub | documented | 🟡 planned | — | `LEANPUB_API_KEY` |
| lulu | documented | 🟡 planned | — | `LULU_CLIENT_KEY`, `LULU_CLIENT_SECRET` |
| draft2digital | documented | 🟡 planned | — | `DRAFT2DIGITAL_API_TOKEN` |
| stripe | documented | 🟡 planned | — | `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` |
| ingramspark | documented | 🟡 planned | — | `INGRAMSPARK_CLIENT_ID`, `INGRAMSPARK_CLIENT_SECRET` |

_Keywords: exoplanet atmospheres, literature review pipeline, systematic-review reporting, multi-phase search, LLM filtering, James Webb Space Telescope, atmospheric composition, transit spectroscopy, bibliometrics, cross-validation._

_Status legend: ✅ published (durable identifier recorded in `config.yaml`) · 🔵 reserved (identifier reserved but not yet registered by final publication) · ⚪ available (adapter implemented and locally verifiable) · 🟡 planned. This block is generated. To update it, edit `manuscript/config.yaml`. From the `docxology/template` checkout, run `uv run python -m infrastructure.publishing.status_report --project "/path/to/project" --write`. Replace `/path/to/project` with the absolute path to the standalone checkout or a directory relative to Template, such as `projects/templates/<name>` for a bundled project._
<!-- PUBLISHING-STATUS:END -->

```bibtex
@software{advanced_literature_review_template,
  title = {Advanced Multi-Phase Literature Review Template},
  author = {Friedman, Daniel Ari},
  year = {2026},
  url = {https://github.com/docxology/template_advanced_literature_review},
  license = {CC-BY-4.0}
}
```

## License

CC-BY-4.0, granted by this exemplar's own [`LICENSE`](LICENSE) and declared in
[`CITATION.cff`](CITATION.cff) (`license:`), [`pyproject.toml`](pyproject.toml)
(`[project] license`), and [`manuscript/config.yaml`](manuscript/config.yaml)
(`metadata.license`), from which the `codemeta.json` and `.zenodo.json` sidecars
are generated. The template monorepo's own root `LICENSE` is Apache-2.0 and does
not govern this project's content.


## Optional hardening

Default CI builds this template's wheel and runs focused behavioral tests. Further
hardening can add provider-wheel compatibility and reproducible live connector retrieval. The complete suites and native/provider acceptance remain opt-in;
see [functional CI and hardening](../../../docs/development/ci.md) for commands
and the evidence each lane establishes.
