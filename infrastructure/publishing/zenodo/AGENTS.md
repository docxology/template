# `infrastructure/publishing/zenodo/`

Zenodo [REST Deposit API](https://developers.zenodo.org/) client and publish workflow.

## Module graph

| File | Role |
| --- | --- |
| `config.py` | `ZenodoConfig` — sandbox/production/base_url |
| `models.py` | `DepositionResult` — deposition ID, bucket URL, DOI fields and inherited filename/ID pairs. `PublishResult` — DOI and deposition ID |
| `client.py` | `ZenodoClient` — create, upload, publish, resolve DOI, new version |
| `publish.py` | `publish_to_zenodo()`, `publish_new_version_to_zenodo()`, `reserve_zenodo_deposition()`, `publish_reserved_deposition_to_zenodo()`, `patch_deposition_description()` |

## Public API

```python
from infrastructure.publishing.zenodo import (
    ZenodoClient,
    ZenodoConfig,
    DepositionResult,
    PublishResult,
    publish_to_zenodo,
    publish_new_version_to_zenodo,
    reserve_zenodo_deposition,
    publish_reserved_deposition_to_zenodo,
    patch_deposition_description,
)
```

Reserve-first orchestration (write concept/version DOI to config, re-render, upload) lives in
[`release_workflow_zenodo.py`](../release/release_workflow_zenodo.py); see
[`docs/guides/publishing-guide.md`](https://github.com/docxology/template/blob/main/docs/guides/publishing-guide.md).

### `DepositionResult.from_zenodo_body`

```python
DepositionResult.from_zenodo_body(body: dict[str, Any]) -> DepositionResult
```

Parses Zenodo deposition JSON (`metadata.prereserve_doi`, `conceptrecid`, `conceptdoi`) into a typed result. Used by `ZenodoClient.create_deposition` and `create_new_version`.

### `ZenodoClient`

- `create_deposition(metadata: dict | None = None) -> DepositionResult`
- `upload_file(bucket_url: str, file_path: Path, *, object_key: str | None = None) -> None`
- `publish(deposition_id: str) -> str` — returns DOI
- `resolve_deposition_id_from_doi(doi: str) -> str`
- `create_new_version(deposition_id: str) -> DepositionResult`
- `get_deposition(deposition_id: str) -> dict`
- `draft_inventory(draft: DepositionResult) -> dict[str, str]` — verified filenames and file IDs on the unpublished draft
- `delete_deposition_file(deposition_id: str, file_id: str) -> None`
- `clear_deposition_files(deposition_id: str) -> list[str]` — removes inherited draft files before new-version upload
- `update_deposition_metadata(deposition_id: str, metadata: dict) -> None`

Uploads target `deposition.links.bucket` from the create response (not the deposition id).
Pass an unencoded relative POSIX path as `object_key` for nested archives.
The client encodes each segment once, preserving literal `#`, `?` and `%` characters.

### `publish_to_zenodo`

All three publishing helpers require a nonempty set of readable regular files
with distinct basenames. They reject symbolic links in the supplied paths,
including parent directories, before creating or modifying a draft. Use physical
paths and keep the input tree stable through upload. A failed upload stops publication.

```python
publish_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
) -> PublishResult
```

### `publish_new_version_to_zenodo`

```python
publish_new_version_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    existing_doi: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
) -> PublishResult
```

Clears inherited files on the new-version draft before upload so published records do not retain superseded PDF names.

### `reserve_zenodo_deposition`

```python
reserve_zenodo_deposition(
    metadata: PublicationMetadata,
    access_token: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
    existing_doi: str | None = None,
) -> DepositionResult
```

Creates a draft with `prereserve_doi=True` and returns reserved version/concept DOI fields.
For an existing series, `inherited_files` records the filename and ID pairs on
the newly created draft. These files remain in place through rendering.

### `publish_reserved_deposition_to_zenodo`

```python
publish_reserved_deposition_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    deposition: DepositionResult,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
    replace_files: Mapping[str, str] | None = None,
) -> PublishResult
```

Expects an empty draft by default. To authorize a replacement, pass the exact
existing filename-to-file-ID mapping in `replace_files`. The managed
[`release_workflow_zenodo.py`](../release/release_workflow_zenodo.py) uses only
the inherited pairs captured at version creation. An extra, missing or changed
entry stops the operation before any metadata update, deletion or upload.

After an interrupted upload, review the unpublished draft and identify any
partial files owned by that attempt. Authorize only those files for removal.
Do not pass the current inventory through automatically. Include every file
to be published in the local list, including any supplements. The draft ID,
bucket, unpublished state and final filenames must match before publication.

## Environment variables

| Variable | Use |
| --- | --- |
| `ZENODO_TOKEN` | Fallback for the selected environment |
| `ZENODO_PROD_TOKEN` | Production token for `--production` |
| `ZENODO_SANDBOX_TOKEN` | Sandbox token for the default CLI mode and `--sandbox` |
| `ZENODO_API_TOKEN` | Archival provider credential name |

## Tests

```bash
uv run pytest tests/infra_tests/publishing/test_zenodo_client.py tests/infra_tests/publishing/test_api.py -v
```

## See also

- [`README.md`](README.md)
- [`../AGENTS.md`](../AGENTS.md)
- [`../archival/`](../archival/) — `ZenodoProvider` delegates to `ZenodoClient`
