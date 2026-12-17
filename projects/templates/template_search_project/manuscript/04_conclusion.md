# Conclusion {#sec:conclusion}

The offline example separates discovery, citation management and optional synthesis. A reviewer can repeat the search over the bundled corpus, inspect the resulting BibTeX database and compare its identifiers with the references in the manuscript.

The small `data/corpus.json` fixture contains records for testing this workflow [@boyd2004convex; @nocedal2006numerical; @nesterov2013gradient; @kingma2014adam; @reddi2018convergence; @peng2011reproducible]. Drawing scientific conclusions from a search would require a documented selection method and an assessment of the underlying studies.

For a live review, preserve the configuration, software revision, query results and selected records. A provider can update its index between two requests. A saved result lets another reader check the selection even after the index changes.
