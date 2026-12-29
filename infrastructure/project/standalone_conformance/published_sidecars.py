"""Identify historical sidecars from an unreleased standalone publication mirror.

The release contract in project.release_versions distinguishes the next
package from its last deposited edition. This is an offline consistency
check of a mirror's own evidence. It cannot attest an external deposit.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.metadata import json_object, normalize_version
from infrastructure.project.standalone_conformance.remote import repository_slug

_ZENODO_DOI = re.compile(r"10\.5281/zenodo\.([0-9]+)")


def _matches_deposit(path: Path, digest: object, published: str, doi: str, slug: str) -> bool:
    """Bind the sidecar version and concept DOI to the very bytes exported."""
    if path.is_symlink() or not path.is_file():
        return False
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            return False
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict) or normalize_version(data.get("version")) != published:
        return False
    if path.name == "codemeta.json":
        return data.get("identifier") == doi and data.get("codeRepository") == f"https://github.com/{slug}"
    related = data.get("related_identifiers")
    return isinstance(related, list) and any(
        isinstance(item, dict)
        and item.get("scheme") == "doi"
        and item.get("relation") == "isVersionOf"
        and item.get("identifier") == doi
        for item in related
    )


def published_sidecars(root: Path, data: dict[str, Any], primary: str) -> dict[str, str]:
    """Return only sidecars bound to a distinct published edition of this mirror."""
    export_path = root / ".template-export.json"
    if export_path.is_symlink() or not export_path.is_file():
        return {}
    export = json_object(export_path)
    if export is None or export.get("schema_version") != 2:
        return {}
    project = export.get("exported_project")
    files = export.get("files")
    if (
        not isinstance(project, str)
        or not re.fullmatch(r"template_[a-z0-9_]+", project)
        or export.get("source_project") != f"templates/{project}"
        or not re.fullmatch(r"[0-9a-f]{40}", str(export.get("source_commit")))
        or not isinstance(files, dict)
    ):
        return {}
    pub = data.get("publication")
    if not isinstance(pub, dict) or pub.get("release_status") != "unreleased":
        return {}
    slug = f"docxology/{project}"
    published = normalize_version(pub.get("last_published_version"))
    doi = str(pub.get("doi", ""))
    version_doi = str(pub.get("version_doi", ""))
    record = _ZENODO_DOI.fullmatch(version_doi)
    if (
        not published
        or published == primary
        or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", published)
        or normalize_version(pub.get("intended_version")) != primary
        or pub.get("github_repository") != slug
        or not _ZENODO_DOI.fullmatch(doi)
        or doi == version_doi
        or not record
        or pub.get("version_record") != f"https://zenodo.org/records/{record[1]}"
        or repository_slug(root) != slug
    ):
        return {}
    return {
        name: published
        for name in ("codemeta.json", ".zenodo.json")
        if _matches_deposit(root / name, files.get(name), published, doi, slug)
    }
