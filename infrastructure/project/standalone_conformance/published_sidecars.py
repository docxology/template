"""Identify historical sidecars from an unreleased standalone publication mirror.

The release contract in project.release_versions distinguishes the next
package from its last deposited edition. This is an offline consistency
check of a mirror's own evidence. It cannot attest an external deposit.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from infrastructure.documentation.publication_standalone import (
    STANDALONE_BLOCK_BEGIN,
    STANDALONE_BLOCK_END,
    extract_standalone_publication_block,
)
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.project.standalone_conformance.edition_evidence import EVIDENCE, edition_evidence
from infrastructure.project.standalone_conformance.metadata import (
    is_valid_calver,
    load_metadata_yaml,
    normalize_version,
    software_identifiers_match,
)
from infrastructure.project.standalone_conformance.publication_history import HISTORY, verified_projection
from infrastructure.project.standalone_conformance.remote import RepositoryIdentity

_ZENODO_DOI = re.compile(r"10\.5281/zenodo\.([1-9][0-9]*)")


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Refuse duplicate keys even when a later occurrence would match."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _record(path: Path) -> tuple[dict[str, Any], str]:
    """Parse and hash the same bytes once so later checks use the same snapshot."""
    if path.is_symlink() or not path.is_file():
        return {}, ""
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
    except (OSError, ValueError):
        return {}, ""
    return (data, hashlib.sha256(raw).hexdigest()) if isinstance(data, dict) else ({}, "")


def _matches_deposit(name: str, data: dict[str, Any], published: str, pub: dict[str, Any], slug: str) -> bool:
    """Require one unambiguous concept DOI and the deposited version."""
    if normalize_version(data.get("version")) != published:
        return False
    doi = pub["doi"]
    if name == "codemeta.json":
        return data.get("identifier") == doi and data.get("codeRepository") == f"https://github.com/{slug}"
    related = data.get("related_identifiers")
    if not isinstance(related, list) or not all(isinstance(link, dict) for link in related):
        return False
    parents = [link for link in related if link.get("relation") == "isVersionOf"]
    return (
        len(parents) == 1
        and parents[0].get("scheme") == "doi"
        and parents[0].get("identifier") == doi
        and data.get("doi", pub["version_doi"]) == pub["version_doi"]
    )


def _guide_matches(text: str, pub: dict[str, Any], slug: str, published: str, primary: str) -> bool:
    """A frozen export can record an earlier SemVer plan, separate from today's CalVer."""
    if text.count(STANDALONE_BLOCK_BEGIN) != 1 or text.count(STANDALONE_BLOCK_END) != 1:
        return False
    lines = [line.strip() for line in extract_standalone_publication_block(text).splitlines()]

    def field(label: str) -> str:
        prefix = f"- {label}:"
        matches = [line.removeprefix(prefix).strip() for line in lines if line.startswith(prefix)]
        return matches[0] if len(matches) == 1 else ""

    plan = re.fullmatch(
        r"`([0-9.]+) pending; last published " + re.escape(published) + r"`", field("Intended / published version")
    )
    if not plan:
        return False
    pending = plan[1]
    if pending != primary:
        # Different CalVer dates are competing plans. Only a prior SemVer plan can coexist.
        deposited = _edition_position(published)
        if not (deposited and _semver(pending) and _parts(pending) > deposited):
            return False
    doi = pub["doi"]
    return (
        field("Standalone repository") == f"[{slug}](https://github.com/{slug})"
        and field("Stable concept DOI") == f"[{doi}](https://doi.org/{doi})"
        and field("Latest deposited version DOI") == f"[{pub['version_doi']}]({pub['version_record']})"
    )


def _parts(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _semver(version: str) -> bool:
    return bool(
        re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version)
        and not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", version)
    )


def _edition_position(version: str) -> tuple[int, ...]:
    """Compare legacy major.minor deposits at patch zero without relabelling the edition."""
    if _semver(version):
        return _parts(version)
    # Reserve year-like prefixes for CalVer. Only a deposit may omit the patch.
    if re.fullmatch(r"(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]*)", version):
        return (*_parts(version), 0)
    return ()


def _release_order(published: str, primary: str, released: str) -> bool:
    release_day = date.fromisoformat(released)
    if release_day.isoformat() != released or not is_valid_calver(primary):
        return False
    if release_day > date.fromisoformat(primary[:10].replace(".", "-")):
        return False
    if _edition_position(published):
        return True
    if not is_valid_calver(published):
        return False
    # A missing revision and .0 name the same calendar position.
    earlier = _parts(published)
    later = _parts(primary)
    return earlier[:3] <= (release_day.year, release_day.month, release_day.day) and (
        earlier[:3],
        earlier[3:] or (0,),
    ) < (later[:3], later[3:] or (0,))


def _authors_match(authors: object, contributors: object, creators: object) -> bool:
    """Compare the generated CFF, CodeMeta and Zenodo creator lists in order."""
    if (
        not isinstance(authors, list)
        or not authors
        or not isinstance(contributors, list)
        or not isinstance(creators, list)
    ):
        return False
    if len(authors) != len(contributors) or len(authors) != len(creators):
        return False
    for author, contributor, creator in zip(authors, contributors, creators, strict=True):
        if not isinstance(author, dict) or not isinstance(contributor, dict) or not isinstance(creator, dict):
            return False
        family, given = author.get("family-names"), author.get("given-names")
        if "family-names" not in author and "given-names" not in author:
            if (
                "familyName" in contributor
                or "givenName" in contributor
                or contributor.get("@type", "Organization") != "Organization"
            ):
                return False
            name = author.get("name")
            if not isinstance(name, str) or not name.strip() or contributor.get("name") != name:
                return False
        else:
            if (
                "name" in author
                or not isinstance(family, str)
                or not family.strip()
                or not isinstance(given, str)
                or not given.strip()
            ):
                return False
            if (
                contributor.get("familyName") != family
                or contributor.get("givenName") != given
                or contributor.get("@type", "Person") != "Person"
            ):
                return False
            name = f"{family}, {given}"
            if "name" in contributor and contributor["name"] not in (name, f"{given} {family}"):
                return False
        if name != creator.get("name"):
            return False
        orcid = author.get("orcid")
        if any(value is not None for value in (orcid, contributor.get("@id"), creator.get("orcid"))) and not (
            isinstance(orcid, str)
            and orcid.startswith("https://orcid.org/")
            and orcid == contributor.get("@id")
            and orcid.removeprefix("https://orcid.org/") == creator.get("orcid")
        ):
            return False
    return True


def _citation_identity(
    citation: dict[str, Any],
    records: dict[str, dict[str, Any]],
    pub: dict[str, Any],
    slug: str,
    published: str,
    primary: str,
) -> bool:
    code, zenodo = records["codemeta.json"], records[".zenodo.json"]
    repository = f"https://github.com/{slug}"
    if not _authors_match(citation.get("authors"), code.get("author"), zenodo.get("creators")):
        return False
    if not all(isinstance(citation.get(key), str) and citation[key].strip() for key in ("title", "license", "message")):
        return False
    # A YAML number can silently collapse a distinct edition such as "0.10" to 0.1.
    if published.count(".") == 1 and pub.get("last_published_version") != published:
        return False
    released = str(citation.get("date-released"))
    return (
        _release_order(published, primary, released)
        and citation.get("cff-version") == "1.2.0"
        and citation.get("type") == "software"
        and citation.get("version") == code.get("version") == zenodo.get("version") == published
        and citation.get("repository-code") == pub.get("repository_url", repository) == repository
        and citation.get("doi") == pub["doi"]
        and software_identifiers_match(citation, pub)
        and zenodo.get("upload_type") == "software"
        and zenodo.get("license") == citation["license"]
        and zenodo.get("title") == citation["title"]
        and code.get("@type") == "SoftwareSourceCode"
        and code.get("name") in (citation["title"], slug.split("/")[1])
        and code.get("license") == f"https://spdx.org/licenses/{citation['license']}"
        and code.get("datePublished", released) == zenodo.get("publication_date", released) == released
    )


def _exported_citation(
    root: Path,
    digests: dict[str, Any],
    records: dict[str, dict[str, Any]],
    pub: dict[str, Any],
    published: str,
    slug: str,
    primary: str,
) -> bool:
    """Check consistency of local records, without authenticating their publisher."""
    tree, inventory_digest = _record(root / ".template-publication-tree.json")
    use_history = (root / HISTORY).exists() or (root / HISTORY).is_symlink()
    inventory = tree.get("files")
    if (
        tree.get("schema_version") != "template-publication-tree/1"
        or tree.get("destination") != {"branch": "main", "repository": f"https://github.com/{slug}"}
        or not isinstance(inventory, dict)
        or any(
            inventory.get(name) != {"mode": 0o644, "sha256": digests.get(name)}
            for name in ("STANDALONE.md", "CITATION.cff", *records)
        )
    ):
        return False
    raw = {}
    try:
        for name in ("CITATION.cff", "STANDALONE.md"):
            path = root / name
            if path.is_symlink() or not path.is_file():
                return False
            raw[name] = path.read_bytes()
            if (not use_history or name != "STANDALONE.md") and hashlib.sha256(raw[name]).hexdigest() != digests.get(
                name
            ):
                return False
        if use_history:
            if not verified_projection(root, published, digests, inventory_digest, raw["STANDALONE.md"]):
                return False
        elif inventory.get(".template-export.json") != {"mode": 0o644, "sha256": digests[".template-export.json"]}:
            return False
        text = raw["CITATION.cff"].decode("utf-8")
        citation = load_metadata_yaml(text)
        return (
            isinstance(citation, dict)
            and _citation_identity(citation, records, pub, slug, published, primary)
            and _guide_matches(raw["STANDALONE.md"].decode("utf-8"), pub, slug, published, primary)
        )
    except (OSError, ValueError):
        return False


def published_sidecars(
    root: Path, data: dict[str, Any], primary: str, *, identity: RepositoryIdentity | None = None
) -> dict[str, str]:
    """Return only sidecars bound to a distinct published edition of this mirror."""
    export, export_digest = _record(root / ".template-export.json")
    if type(export.get("schema_version")) is not int or export["schema_version"] != 2:
        return {}
    project = export.get("exported_project")
    files = export.get("files")
    if (
        not isinstance(project, str)
        or not re.fullmatch(r"template_[a-z0-9_]+", project)
        or export.get("source_project") != f"templates/{project}"
        or not isinstance(export.get("source_commit"), str)
        or not re.fullmatch(r"[0-9a-f]{40}", export["source_commit"])
        or export["source_commit"] == "0" * 40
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
        or (identity is not None and identity.root != root)
        or (identity or RepositoryIdentity(root)).origin != slug
    ):
        return {}
    if EVIDENCE in files or (root / EVIDENCE).exists() or (root / EVIDENCE).is_symlink():
        if export["source_project"] not in PUBLIC_PROJECT_NAMES:
            return {}
        evidence = edition_evidence(root, slug, published, pub, export_digest)
        if evidence is None:
            return {}
        released, sidecars, guide = evidence
        try:
            if (
                all(_matches_deposit(name, doc, published, pub, slug) for name, doc in sidecars.items())
                and _citation_identity(released, sidecars, pub, slug, published, primary)
                and _guide_matches(guide, pub, slug, published, primary)
            ):
                return {name: published for name in ("CITATION.cff", *sidecars)}
        except (ValueError, TypeError, KeyError):
            return {}
        return {}
    records = {}
    for name in ("codemeta.json", ".zenodo.json"):
        doc, digest = _record(root / name)
        if digest and digest == files.get(name):
            records[name] = doc
    historical = {name: published for name, doc in records.items() if _matches_deposit(name, doc, published, pub, slug)}
    if (
        len(historical) == 2
        and export["source_project"] in PUBLIC_PROJECT_NAMES
        and _exported_citation(
            root, {**files, ".template-export.json": export_digest}, records, pub, published, slug, primary
        )
    ):
        historical["CITATION.cff"] = published
    return historical
