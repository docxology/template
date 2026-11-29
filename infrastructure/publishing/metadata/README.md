# Metadata pipeline family

Stage orchestration, export builders, and config-driven publication metadata
for the publishing pipeline.

```python
from infrastructure.publishing.metadata import metadata_stage, metadata_export

metadata_stage.run_metadata_package(...)
metadata_export.write_metadata_files(config, out_dir)
```

Import the nested `metadata.*` modules directly. The package exports
`extract_publication_metadata`, `calculate_metadata_complexity_score`, and the
other public metadata functions directly from their implementation modules.
See [`AGENTS.md`](AGENTS.md).

## Separate manuscript and software DOIs

Keep the paper or preprint DOI in `publication.doi`. Set
`publication.software_doi` to the software DOI for `CITATION.cff` and
`codemeta.json`, or set it to `null` to omit both software identifiers
until a DOI is assigned. The DOI of a distinct paper is recorded as a
supplement relation in `.zenodo.json`. Zenodo assigns the software
deposit's own DOI.

Omitting `publication.software_doi` retains the legacy DOI and Zenodo
version relation.
