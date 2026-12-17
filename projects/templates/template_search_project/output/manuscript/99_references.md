# References {#sec:references}

The project keeps two curated bibliographies. The [standard bibliography](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/manuscript/references.bib) supports the offline demonstration. The [deep-search bibliography](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/manuscript/references_deep.bib) preserves the records examined in [@sec:supplemental_s1].

A new search writes a separate database under `output/bibliography/`. During manuscript preparation the project checks records with matching keys, preserves the curated entries and writes additional citations to `generated_search.bib`. Conflicting metadata stops the build. The renderer reads the combined set of bibliography files in the prepared manuscript directory.

Follow the [rendering guide](https://github.com/docxology/template/blob/main/projects/templates/template_search_project/docs/rendering_pipeline.md) to compose an additional supplement from a new deep search. The archived example remains available for comparison.
