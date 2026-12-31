"""Zenodo REST API client (Deposit API).

See https://developers.zenodo.org/ for the official REST surface.
"""

from __future__ import annotations

import re
import stat
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

try:
    import requests

    _requests_available = True
except ImportError:
    requests = None  # type: ignore[assignment]
    _requests_available = False

from infrastructure.core.credentials import make_bearer_auth_headers
from infrastructure.core.exceptions import PublishingError, UploadError

from infrastructure.publishing.abstract_plaintext import substitute_abstract_tokens
from infrastructure.publishing.http_constants import REQUEST_TIMEOUT

from .config import ZenodoConfig
from .models import DepositionResult

__all__ = ["REQUEST_TIMEOUT", "ZenodoClient"]


def _check_upload_parents(path: Path) -> None:
    """Inspect each supplied directory component before descending through it."""
    for parent in reversed(path.parents):
        if stat.S_ISLNK(parent.lstat().st_mode):
            raise OSError(f"Zenodo upload refuses a symlink: {parent}")


def _draft_files(body: dict[str, Any]) -> dict[str, str]:
    """Require distinct filenames and safe, unique file IDs in a draft response."""
    files = body.get("files")
    if not isinstance(files, list):
        raise PublishingError("Zenodo draft has no file inventory")
    inventory: dict[str, str] = {}
    for item in files:
        if not isinstance(item, dict):
            raise PublishingError("Invalid Zenodo file inventory entry")
        key, file_id = item.get("filename"), item.get("id")
        if (
            not isinstance(key, str)
            or not key
            or key in inventory
            or type(file_id) not in (str, int)
            or not re.fullmatch(r"[A-Za-z0-9_-]+", str(file_id))
            or str(file_id) in inventory.values()
        ):
            raise PublishingError("Invalid or duplicate Zenodo file inventory entry")
        inventory[key] = str(file_id)
    return inventory


class ZenodoClient:
    """Client for the Zenodo Deposit REST API."""

    def __init__(self, config: ZenodoConfig, *, requests_available: bool = _requests_available) -> None:
        if not requests_available:
            raise ImportError("requests package is required for ZenodoClient")
        self.config = config
        self.headers = make_bearer_auth_headers(config.access_token)

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        """Send one request with only the explicitly selected credentials."""
        with requests.Session() as session:
            session.trust_env = False
            return session.request(method, url, **kwargs)

    def validate_deposition_metadata(self, metadata: dict[str, Any]) -> None:
        """Reject unresolved manuscript tokens in a production description."""
        description = metadata.get("description")
        if not isinstance(description, str):
            return
        host = (urlsplit(self.config.api_base_url).hostname or "").rstrip(".")
        if host == "sandbox.zenodo.org" or (self.config.sandbox and host != "zenodo.org"):
            return
        _, unresolved = substitute_abstract_tokens(description, {})
        if unresolved:
            names = ", ".join(sorted(set(unresolved)))
            raise PublishingError(f"Production Zenodo description contains unresolved manuscript tokens: {names}")

    def create_deposition(self, metadata: dict[str, Any] | None = None) -> DepositionResult:
        """Create a new deposition and return its id and file bucket URL."""
        url = f"{self.config.api_base_url}/deposit/depositions"
        payload: dict[str, Any] = {}
        if metadata is not None:
            self.validate_deposition_metadata(metadata)
            payload["metadata"] = metadata

        try:
            response = self._request(
                "POST",
                url,
                json=payload,
                headers=self.headers,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            body = response.json()
            return DepositionResult.from_zenodo_body(body)
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to create deposition: {exc}") from exc

    def upload_file(
        self,
        bucket_url: str,
        file_path: str | Path,
        *,
        object_key: str | None = None,
    ) -> None:
        """Upload a file to the deposition bucket.

        Args:
            bucket_url: Full bucket URL from ``DepositionResult.bucket_url``.
            file_path: Local file to upload.
            object_key: Raw relative POSIX path. Defaults to ``file_path.name``.
        """
        file_path = Path(file_path)
        # Encode exactly once. A literal "%23" and a "#" are different names.
        parts = object_key.split("/") if object_key is not None else [file_path.name]
        if any(part in {"", ".", ".."} for part in parts):
            raise UploadError("Zenodo object key must be a relative path without empty or dot segments")
        key = "/".join(quote(part, safe="") for part in parts)
        url = f"{bucket_url.rstrip('/')}/{key}"

        try:
            _check_upload_parents(file_path)
            if not file_path.is_file(follow_symlinks=False):
                raise UploadError(f"File access failed: expected a regular file at {file_path}")
            with file_path.open("rb") as handle:
                response = self._request(
                    "PUT",
                    url,
                    data=handle,
                    headers=self.headers,
                    timeout=REQUEST_TIMEOUT,
                )
                response.raise_for_status()
        except OSError as exc:
            raise UploadError(f"File access failed: {exc}") from exc
        except requests.exceptions.RequestException as exc:
            raise UploadError(f"Upload failed: {exc}") from exc

    def publish(self, deposition_id: str) -> str:
        """Publish a deposition and return the assigned DOI."""
        url = f"{self.config.api_base_url}/deposit/depositions/{deposition_id}/actions/publish"

        try:
            response = self._request("POST", url, headers=self.headers, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            body = response.json()
            doi = body.get("doi") or body.get("conceptdoi")
            if not doi:
                raise PublishingError("Publication succeeded but no DOI in response")
            return str(doi)
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Publication failed: {exc}") from exc

    def _parse_deposition_hits(self, body: Any) -> list[Any]:
        if isinstance(body, list):
            return list(body)
        if isinstance(body, dict):
            hits_block = body.get("hits")
            if isinstance(hits_block, dict):
                hits = hits_block.get("hits")
                return list(hits) if isinstance(hits, list) else []
        return []

    def _search_depositions(self, query: str, *, size: int = 1) -> list[Any]:
        url = f"{self.config.api_base_url}/deposit/depositions"
        response = self._request(
            "GET",
            url,
            params={"q": query, "size": str(size), "sort": "mostrecent"},
            headers=self.headers,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        return self._parse_deposition_hits(response.json())

    def _record_concept_doi(self, record: dict[str, Any]) -> str | None:
        concept = record.get("conceptdoi")
        if not concept and isinstance(record.get("metadata"), dict):
            concept = record["metadata"].get("conceptdoi")
        return str(concept) if concept else None

    def _concept_doi_from_records(self, doi: str) -> str | None:
        """Resolve a concept DOI via the records API when deposit search misses."""
        normalized = doi.strip()
        url = f"{self.config.api_base_url}/records"
        try:
            response = self._request(
                "GET",
                url,
                params={"q": f"doi:{normalized}", "size": "1"},
                headers=self.headers,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            body = response.json()
            hits = body.get("hits", {}).get("hits", []) if isinstance(body, dict) else []
            if hits:
                return self._record_concept_doi(hits[0])

            match = re.fullmatch(r"10\.5281/zenodo\.(\d+)", normalized)
            if not match:
                return None
            record_url = f"{url}/{match.group(1)}"
            record_response = self._request(
                "GET",
                record_url,
                headers=self.headers,
                timeout=REQUEST_TIMEOUT,
            )
            record_response.raise_for_status()
            return self._record_concept_doi(record_response.json())
        except requests.exceptions.RequestException:
            return None

    def resolve_deposition_id_from_doi(self, doi: str) -> str:
        """Find the latest deposition id for a published DOI."""
        normalized = doi.strip()
        queries = [f"doi:{normalized}", f"conceptdoi:{normalized}"]
        concept_doi = self._concept_doi_from_records(normalized)
        if concept_doi and concept_doi != normalized:
            queries.append(f"conceptdoi:{concept_doi}")

        try:
            for query in queries:
                hits = self._search_depositions(query)
                if not hits:
                    continue
                deposition_id = hits[0].get("id")
                if deposition_id:
                    return str(deposition_id)
            raise PublishingError(f"No deposition found for DOI {doi}")
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to resolve deposition for DOI {doi}: {exc}") from exc

    def create_new_version(self, deposition_id: str) -> DepositionResult:
        """Create a new version and fetch its actual unpublished draft."""
        url = f"{self.config.api_base_url}/deposit/depositions/{deposition_id}/actions/newversion"
        try:
            response = self._request("POST", url, headers=self.headers, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            body = response.json()
            links = body.get("links") if isinstance(body, dict) else None
            latest_draft = links.get("latest_draft") if isinstance(links, dict) else None
            if not isinstance(latest_draft, str):
                raise PublishingError("Zenodo new version response has no latest_draft link")
            match = re.fullmatch(
                re.escape(self.config.api_base_url.rstrip("/")) + r"/deposit/depositions/([0-9]+)",
                latest_draft,
            )
            if match is None:
                raise PublishingError("Zenodo latest_draft link is outside the configured deposition API")
            draft_id = match.group(1)
            if draft_id == str(deposition_id):
                raise PublishingError("Zenodo latest_draft refers to the original deposition")
            draft = self.get_deposition(draft_id)
            if str(draft.get("id")) != draft_id:
                raise PublishingError("New-version draft identity differs from latest_draft")
            if draft.get("state") not in {"unsubmitted", "inprogress"} or draft.get("submitted") is not False:
                raise PublishingError("Zenodo latest_draft is not an unpublished deposition")
            result = DepositionResult.from_zenodo_body(draft)
            # Only the newly created version can establish the inherited set.
            # An omitted list gives no permission to remove anything later.
            if "files" not in draft:
                return result
            return replace(result, inherited_files=tuple(_draft_files(draft).items()))
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to create new version: {exc}") from exc

    def get_deposition(self, deposition_id: str) -> dict[str, Any]:
        """Return the deposition resource, including inherited draft files."""
        url = f"{self.config.api_base_url}/deposit/depositions/{deposition_id}"
        try:
            response = self._request("GET", url, headers=self.headers, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict):
                raise PublishingError(f"Unexpected deposition response for {deposition_id}")
            return body
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to load deposition {deposition_id}: {exc}") from exc

    def draft_inventory(self, draft: DepositionResult) -> dict[str, str]:
        """Read an unambiguous filename to file ID mapping from the same unpublished draft."""
        body = self.get_deposition(draft.deposition_id)
        links = body.get("links")
        bucket = links.get("bucket") if isinstance(links, dict) else None
        if (
            str(body.get("id")) != draft.deposition_id
            or not isinstance(bucket, str)
            or bucket.rstrip("/") != draft.bucket_url.rstrip("/")
            or body.get("state") not in ("unsubmitted", "inprogress")
            or body.get("submitted") is not False
        ):
            raise PublishingError("Zenodo inventory does not belong to the expected unpublished draft")
        return _draft_files(body)

    def delete_deposition_file(self, deposition_id: str, file_id: str) -> None:
        """Delete one file from an unpublished deposition."""
        url = f"{self.config.api_base_url}/deposit/depositions/{deposition_id}/files/{file_id}"
        try:
            response = self._request("DELETE", url, headers=self.headers, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to delete file {file_id} from deposition {deposition_id}: {exc}") from exc

    def clear_deposition_files(self, deposition_id: str) -> list[str]:
        """Remove all files from an unpublished deposition draft.

        New-version drafts inherit prior files; clear them before uploading
        replacement artifacts so published records do not retain stale names.
        """
        body = self.get_deposition(deposition_id)
        deleted: list[str] = []
        files = body.get("files") or []
        if not isinstance(files, list):
            return deleted
        for entry in files:
            if not isinstance(entry, dict):
                continue
            file_id = entry.get("id")
            if not file_id:
                continue
            self.delete_deposition_file(deposition_id, str(file_id))
            filename = entry.get("filename")
            deleted.append(str(filename or file_id))
        return deleted

    def update_deposition_metadata(self, deposition_id: str, metadata: dict[str, Any]) -> None:
        """Update metadata on an unpublished deposition."""
        self.validate_deposition_metadata(metadata)
        url = f"{self.config.api_base_url}/deposit/depositions/{deposition_id}"
        try:
            response = self._request(
                "PUT",
                url,
                json={"metadata": metadata},
                headers=self.headers,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except requests.exceptions.RequestException as exc:
            raise PublishingError(f"Failed to update deposition metadata: {exc}") from exc
