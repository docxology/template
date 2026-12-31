"""High-level Zenodo publish workflow."""

from __future__ import annotations

import re
import stat
from collections.abc import Iterable, Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from infrastructure.core.exceptions import PublishingError
from infrastructure.core.logging.utils import get_logger
from infrastructure.publishing.models import AuthorRecord, PublicationMetadata

from .client import ZenodoClient, _check_upload_parents
from .config import ZenodoConfig
from .models import DepositionResult, PublishResult

logger = get_logger(__name__)

_PLACEHOLDER_ORCID = re.compile(r"^0000-0000-0000-\d{4}$")


def _creator_dict(author: AuthorRecord) -> dict[str, str]:
    payload: dict[str, str] = {"name": author.name}
    if author.affiliation:
        payload["affiliation"] = author.affiliation
    if author.orcid and not _PLACEHOLDER_ORCID.match(author.orcid):
        payload["orcid"] = author.orcid
    return payload


def _related_identifiers(metadata: PublicationMetadata) -> list[dict[str, str]]:
    related: list[dict[str, str]] = []
    gh_url = metadata.github_release_url
    if gh_url:
        related.append(
            {
                "identifier": gh_url,
                "relation": "isSupplementTo",
                "resource_type": "software",
            }
        )
    if metadata.repository_url and metadata.repository_url != gh_url:
        related.append(
            {
                "identifier": metadata.repository_url,
                "relation": "references",
                "resource_type": "software",
            }
        )
    return related


def _deposition_description(metadata: PublicationMetadata) -> str:
    """Choose the description body when the release has not built its footer yet."""
    return metadata.deposit_description or (metadata.zenodo_description_override or "").strip() or metadata.abstract


def deposition_metadata_dict(
    metadata: PublicationMetadata,
    *,
    prereserve_doi: bool = False,
) -> dict[str, Any]:
    """Map ``PublicationMetadata`` to Zenodo deposit API metadata fields."""
    creators_source = metadata.author_records or [AuthorRecord(name=name) for name in metadata.authors]
    creators = [_creator_dict(author) for author in creators_source]

    payload: dict[str, Any] = {
        "title": metadata.title,
        "upload_type": "publication",
        "publication_type": "article",
        "description": _deposition_description(metadata),
        "creators": creators,
        "keywords": metadata.keywords,
        "license": metadata.license.lower(),
    }

    if metadata.publication_date:
        supplied_date = metadata.publication_date
        try:
            if re.fullmatch(r"[0-9]{4}", supplied_date):
                if int(supplied_date) == 0:
                    raise ValueError("Invalid publication year")
                # A citation year is not a full deposition date. Let Zenodo use
                # its documented current-date default without inventing a day.
            elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", supplied_date):
                date.fromisoformat(supplied_date)
                payload["publication_date"] = supplied_date
            else:
                raise ValueError("Invalid publication date format")
        except (TypeError, ValueError) as exc:
            raise PublishingError("Zenodo publication_date must be a valid YYYY-MM-DD date or citation year") from exc

    version = metadata.paper_version or metadata.release_tag
    if version:
        payload["version"] = version.lstrip("vV")

    related = _related_identifiers(metadata)
    if related:
        payload["related_identifiers"] = related
    if prereserve_doi:
        payload["prereserve_doi"] = True

    return payload


def patch_deposition_description(
    deposition_id: str,
    metadata: PublicationMetadata,
    access_token: str,
    *,
    sandbox: bool = True,
    base_url: str | None = None,
) -> None:
    """Patch the live deposition description after DOI mint (best-effort)."""
    description = _deposition_description(metadata)
    if not description:
        return

    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)
    try:
        client.update_deposition_metadata(deposition_id, {"description": description})
    except PublishingError as exc:
        logger.warning(
            "Could not patch Zenodo description for deposition %s after publish: %s",
            deposition_id,
            exc,
        )


def _discover_upload_files(root: Path, *, pdf_only: bool) -> list[Path]:
    """Collect regular files and propagate scan failures before any HTTP request."""
    # Recursive glob suppresses directory errors and can return a partial set.
    # Inspect the root and each child without following links, including links
    # to directories that might otherwise hide a subtree.
    files: list[Path] = []
    pending = [root]
    try:
        _check_upload_parents(root)
        while pending:
            path = pending.pop()
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise PublishingError(f"Zenodo upload refuses a symlink: {path}")
            if stat.S_ISDIR(mode):
                pending.extend(path.iterdir())
            elif pdf_only and path == root:
                raise PublishingError(f"Expected a PDF output directory: {root}")
            elif not pdf_only or path.match("*.pdf", case_sensitive=False):
                if not stat.S_ISREG(mode):
                    raise PublishingError(f"Zenodo upload requires a regular file: {path}")
                files.append(path)
    except OSError as exc:
        raise PublishingError(f"Cannot inspect Zenodo upload tree {root}: {exc}") from exc
    if not files:
        raise PublishingError("No PDF files found" if pdf_only else "Zenodo upload requires at least one file")
    return sorted(files)


def _validated_upload_paths(file_paths: Iterable[Path]) -> tuple[Path, ...]:
    """Freeze the complete upload list before creating or modifying a draft."""
    paths = tuple(file_paths)
    if not paths:
        raise PublishingError("Zenodo upload requires at least one file")
    names: set[str] = set()
    for path in paths:
        if path.name in names:
            raise PublishingError(f"Zenodo upload has a duplicate filename: {path.name}")
        # Probe readability before modifying a draft. The client opens the
        # file again for the actual upload and also treats a late failure as fatal.
        try:
            _check_upload_parents(path)
            if not path.is_file(follow_symlinks=False):
                raise PublishingError(f"Zenodo upload requires a regular file: {path}")
            with path.open("rb"):
                pass
        except OSError as exc:
            raise PublishingError(f"Zenodo upload cannot open {path}: {exc}") from exc
        names.add(path.name)
    return paths


def _require_inventory(client: ZenodoClient, draft: DepositionResult, expected: dict[str, str]) -> None:
    """Check names and file IDs against a snapshot taken before this operation."""
    if client.draft_inventory(draft) != expected:
        raise PublishingError("Zenodo draft inventory differs from the files authorized for replacement")


def _publish_existing_draft(
    client: ZenodoClient,
    deposition: DepositionResult,
    paths: tuple[Path, ...],
    metadata: dict[str, Any],
    *,
    replace_files: Mapping[str, str] | None,
) -> PublishResult:
    """Require an empty draft unless the caller explicitly identifies every replacement."""
    client.validate_deposition_metadata(metadata)
    approved = {} if replace_files is None else dict(replace_files)
    _require_inventory(client, deposition, approved)
    client.update_deposition_metadata(deposition.deposition_id, metadata)
    for file_id in approved.values():
        client.delete_deposition_file(deposition.deposition_id, file_id)
    if approved:
        # A stale same-name object could otherwise mask a missing upload.
        _require_inventory(client, deposition, {})
    for path in paths:
        client.upload_file(deposition.bucket_url, path)
    if client.draft_inventory(deposition).keys() != {path.name for path in paths}:
        raise PublishingError("Zenodo draft inventory differs from the complete upload set")
    return _publish(client, deposition)


def _publish(client: ZenodoClient, deposition: DepositionResult) -> PublishResult:
    """Publish a prepared draft and preserve its concept identifier."""
    return PublishResult(
        doi=client.publish(deposition.deposition_id),
        deposition_id=deposition.deposition_id,
        concept_doi=deposition.concept_doi,
    )


def publish_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
) -> PublishResult:
    """Publish research artifacts to Zenodo and return DOI plus deposition id."""
    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)

    dep_metadata = deposition_metadata_dict(metadata)
    paths = _validated_upload_paths(file_paths)
    deposition = client.create_deposition(dep_metadata)
    for path in paths:
        client.upload_file(deposition.bucket_url, path)
    return _publish(client, deposition)


def reserve_zenodo_deposition(
    metadata: PublicationMetadata,
    access_token: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
    existing_doi: str | None = None,
) -> DepositionResult:
    """Create a Zenodo draft and reserve its version DOI before upload."""
    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)
    reserved_metadata = deposition_metadata_dict(metadata, prereserve_doi=True)
    if existing_doi is None:
        return client.create_deposition(reserved_metadata)
    client.validate_deposition_metadata(reserved_metadata)
    parent_id = client.resolve_deposition_id_from_doi(existing_doi)
    draft = client.create_new_version(parent_id)
    # Keep inherited files until the DOI-bearing render and local input checks succeed.
    _require_inventory(client, draft, dict(draft.inherited_files))
    client.update_deposition_metadata(draft.deposition_id, reserved_metadata)
    reserved = DepositionResult.from_zenodo_body(client.get_deposition(draft.deposition_id))
    if reserved.deposition_id != draft.deposition_id or reserved.bucket_url != draft.bucket_url:
        raise PublishingError("Reserved new-version draft identity differs from the created draft")
    return replace(reserved, inherited_files=draft.inherited_files)


def publish_reserved_deposition_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    deposition: DepositionResult,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
    replace_files: Mapping[str, str] | None = None,
) -> PublishResult:
    """Publish to an empty reserved draft or replace an explicitly approved inventory.

    Map every approved existing filename to its Zenodo file ID in ``replace_files``.
    An unexpected, changed or missing entry stops the operation before any write.
    The supplied local files must form the complete publication.
    """
    paths = _validated_upload_paths(file_paths)
    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)
    return _publish_existing_draft(
        client, deposition, paths, deposition_metadata_dict(metadata), replace_files=replace_files
    )


def publish_new_version_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    existing_doi: str,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
) -> PublishResult:
    """Create a new Zenodo version and return DOI plus deposition id."""
    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)
    dep_metadata = deposition_metadata_dict(metadata)
    client.validate_deposition_metadata(dep_metadata)
    paths = _validated_upload_paths(file_paths)

    parent_id = client.resolve_deposition_id_from_doi(existing_doi)
    deposition = client.create_new_version(parent_id)
    return _publish_existing_draft(
        client, deposition, paths, dep_metadata, replace_files=dict(deposition.inherited_files)
    )
