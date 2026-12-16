# Discussion

## Comparison to Existing Tools

The [comparative matrix](08f_appendix_matrix.md#appendix-matrix) records which capabilities each tool provides. Consider a workflow that computes a result on a cluster and publishes it in a paper. Nextflow can schedule the computation and record workflow lineage [@ditommaso2017nextflow]. DVC can track the resulting data by content [@iterative2024dvc]. Quarto can render a document that describes the result [@allaire2024quarto]. A reader still needs to know which data file supplied the value in a particular sentence.

In this example, the metric name links the sentence to a field in the analysis output. The definition of that field lives in the source. A change to the counting rule can affect every document that uses it. Reviewing the definition alongside the [results](04_results.md#results) helps distinguish a change in the software from a change in how we measured it.

## The Zero-Mock Tradeoff

The project tests exercise the metrics script in a temporary project and inspect its output files. This catches errors in path handling and data exchange that an isolated calculation could miss. Running the document converters adds dependencies and work. A focused check can compare the count with the filesystem first. A publication run must also check the rendered pages, where a long identifier can obscure an adjacent value.

## Security and Provenance

A cryptographic digest lets a reader compare a file with a trusted reference copy. A visible watermark serves a different purpose. The secure configuration illustrates the effect of opacity with a subtle mark at 0.02 and a strong mark at 0.30. Neither the digest nor the mark establishes that the analysis used an appropriate definition.

## Conclusion

The review at RDA Virtual Plenary 24 [@honeyman2024fair4rs] considered how to make reproducibility explicit in research software guidance. Work on practical guidance for the 17 FAIR4RS principles [@resa2024actionable] raises a useful question for this case study. What can a reader verify with the released materials? Here a reader can inspect a package marker, rerun the inventory and compare the reported counts. Applying the same approach to a scientific claim requires specifying the observation, the computation and the expected agreement for that claim.
