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
