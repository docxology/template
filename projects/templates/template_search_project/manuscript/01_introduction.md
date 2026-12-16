# Introduction {#sec:introduction}

Reproducible computational research demands that every claim be traceable back to a stable artifact — code, data, and citations alike [@peng2011reproducible]. Manual literature curation is a well-known bottleneck in such workflows: a graduate student writing a related-work section may spend hours searching arXiv, Crossref, and Google Scholar; copying citations into a `.bib` file by hand; and tracking which papers they have actually read. Three failure modes recur:

1. **Style drift** — hand-edited `.bib` files accumulate formatting inconsistencies that hide real semantic conflicts in version-control diffs.
2. **Stale state** — the bibliography, the reading list, and the manuscript prose drift apart as the project evolves; the citation key in the manuscript no longer matches the entry in `.bib`, or the entry no longer matches the actual paper.
3. **Lost context** — abstracts and full text are read once during search, then discarded; six months later the same paper has to be re-skimmed to recall its contribution.

`template_search_project` exists to demonstrate one disciplined solution. The pipeline outputs are summarised in [@sec:methodology] (overview figure at the start of that section):

* [Search](../../../../infrastructure/search/) combines results across providers. It uses identifiers to detect duplicates and stores responses by query.
* The [reference module](../../../../infrastructure/reference/) reads and writes BibTeX records for the manuscript.
* The [synthesis module](../src/template_search_project/pipeline/synthesis.py) prepares prompts and assembles a reading report when a language model is available.

A reader can trace a citation from a search result to a bibliography entry and then to the rendered document. The worked example [@sec:supplemental_s1] shows why the title alone can be misleading.
