# Results {#sec:results}

**Recorded query.** The search for *{{CONFIG_QUERY}}* returned {{RESULT_NUM_PAPERS}} distinct records from {{CONFIG_SOURCES}}. Of these, {{RESULT_WITH_DOI}} have a DOI and {{RESULT_WITH_ABSTRACT}} have an abstract. The source breakdown is {{RESULT_PER_SOURCE}}. The recorded error field is `{{RESULT_ERRORS}}`.

**Optional deep search.** The configuration lists {{DEEP_KEYWORD_COUNT}} keywords ({{DEEP_KEYWORDS_JOINED}}). The recorded result after deduplication is `{{DEEP_UNIQUE_PAPERS}}`. The default offline run leaves this stage disabled. The archived examples in [@sec:supplemental_s1] come from a separate search.

When `sources: [local]` is used, this section reports fixture execution only. It must not be read as a claim about empirical literature coverage; a live-provider run requires source-level provenance and a separately reviewed claim boundary.

The diagnostic figures generated for this run are catalogued in [@sec:methodology]: [@fig:papers_per_source] surfaces per-backend coverage, [@fig:year_histogram] surfaces the temporal distribution, and [@fig:score_distribution] surfaces the relevance-score profile. The full determinism contract for each stage is itemised in [@tbl:determinism] of [@sec:reproducibility].

## Checking the counts

Open `output/search/results.json` and compare the identifiers with those in the exported bibliography. Two results can share an author, a year or even a title. Inspect the DOI or arXiv identifier before deciding whether to combine them. The recorded query and field counts are available in `output/data/manuscript_variables.json`.

## Output artefacts

The search writes a reusable corpus to `output/corpus.json`, a bibliography to `output/bibliography/references.bib` and a reading report to `output/reading_report.md`. The manuscript includes additional citation keys through `generated_search.bib`. A model can add reading notes when synthesis is enabled. The default offline run requires no model.
