"""High-level Zenodo publish workflow."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from infrastructure.core.exceptions import PublishingError
from infrastructure.core.logging.utils import get_logger
from infrastructure.publishing.models import AuthorRecord, PublicationMetadata

from .client import ZenodoClient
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
    deposition = client.create_deposition(dep_metadata)

    for path in file_paths:
        if path.exists():
            client.upload_file(deposition.bucket_url, path)
        else:
            logger.warning(f"Skipping non-existent file for Zenodo upload: {path}")

    doi = client.publish(deposition.deposition_id)
    return PublishResult(
        doi=doi,
        deposition_id=deposition.deposition_id,
        concept_doi=deposition.concept_doi,
    )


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
    client.clear_deposition_files(draft.deposition_id)
    client.update_deposition_metadata(draft.deposition_id, reserved_metadata)
    reserved = DepositionResult.from_zenodo_body(client.get_deposition(draft.deposition_id))
    if reserved.deposition_id != draft.deposition_id or reserved.bucket_url != draft.bucket_url:
        raise PublishingError("Reserved new-version draft identity differs from the created draft")
    return reserved


def publish_reserved_deposition_to_zenodo(
    metadata: PublicationMetadata,
    file_paths: list[Path],
    access_token: str,
    deposition: DepositionResult,
    sandbox: bool = True,
    *,
    base_url: str | None = None,
) -> PublishResult:
    """Upload files to a pre-reserved Zenodo draft and publish it."""
    config = ZenodoConfig(access_token=access_token, sandbox=sandbox, base_url=base_url)
    client = ZenodoClient(config)
    client.update_deposition_metadata(
        deposition.deposition_id,
        deposition_metadata_dict(metadata),
    )

    for path in file_paths:
        if path.exists():
            client.upload_file(deposition.bucket_url, path)
        else:
            logger.warning(f"Skipping non-existent file for Zenodo upload: {path}")

    doi = client.publish(deposition.deposition_id)
    return PublishResult(
        doi=doi,
        deposition_id=deposition.deposition_id,
        concept_doi=deposition.concept_doi,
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

    parent_id = client.resolve_deposition_id_from_doi(existing_doi)
    deposition = client.create_new_version(parent_id)
    removed = client.clear_deposition_files(deposition.deposition_id)
    if removed:
        logger.info(
            "Removed %d inherited file(s) from Zenodo draft %s: %s",
            len(removed),
            deposition.deposition_id,
            ", ".join(removed),
        )
    client.update_deposition_metadata(deposition.deposition_id, dep_metadata)

    for path in file_paths:
        if path.exists():
            client.upload_file(deposition.bucket_url, path)
        else:
            logger.warning(f"Skipping non-existent file for Zenodo upload: {path}")

    doi = client.publish(deposition.deposition_id)
    return PublishResult(
        doi=doi,
        deposition_id=deposition.deposition_id,
        concept_doi=deposition.concept_doi,
    )
