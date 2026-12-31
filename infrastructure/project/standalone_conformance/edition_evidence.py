"""Check a reviewed correction to the software release date in a historical export."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Any

from infrastructure.documentation.publication_standalone import (
    STANDALONE_BLOCK_BEGIN,
    STANDALONE_BLOCK_END,
    extract_standalone_publication_block,
)
from infrastructure.project.standalone_conformance.metadata import (
    load_metadata_yaml,
    software_identifiers_match,
)
from infrastructure.project.standalone_conformance.publication_history import (
    HISTORY,
    _archive,
    _digest,
    _git,
    _object,
    _read,
    _require,
)

__all__ = ["EVIDENCE", "edition_evidence"]

EVIDENCE = ".template-release-evidence.json"
_EXPORT = ".template-export.json"
_TREE = ".template-publication-tree.json"
_GUIDE = "STANDALONE.md"
_CFF = "CITATION.cff"
_SIDE = ("codemeta.json", ".zenodo.json")


def _file(root: Path, name: str) -> bytes:
    path = root / name
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 4 * 1024 * 1024)
    return path.read_bytes()


def _release(root: Path, slug: str, version: str, pub: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Use GitHub's publication timestamp. Zenodo can specify just the article year."""
    _require(not (root / HISTORY).exists() and not (root / HISTORY).is_symlink())
    raw = _file(root, EVIDENCE)
    _require(len(raw) <= 4096 and raw == _read(root, "", EVIDENCE))
    proof = _object(raw)
    refs = ("release", "publisher", "projection", "guide")
    keys = {"schema_version", "github", "zenodo", *refs}
    if "installation" in proof:
        _require(proof["installation"] == "reindexed")
        keys.add("installation")
    _require(set(proof) == keys)
    _require(proof["schema_version"] == "template-release-evidence/1")
    _require(all(isinstance(proof[k], str) and re.fullmatch("[a-f0-9]{40}", proof[k]) for k in refs))
    _require(_git(root, "rev-parse", "--show-toplevel").decode().strip() == str(root.resolve()))
    _require(_git(root, "rev-parse", "--is-shallow-repository").strip() == b"false")
    tag = _git(root, "show-ref", "--verify", "--hash", f"refs/tags/v{version}").decode().strip()
    _require(re.fullmatch("[0-9a-f]{40}", tag) is not None)
    _require(_git(root, "rev-parse", "--verify", f"{tag}^{{commit}}").decode().strip() == proof["release"])
    for start, end in (("release", "publisher"), ("publisher", "projection"), ("publisher", "guide")):
        _git(root, "merge-base", "--is-ancestor", proof[start], proof[end])
    for key, paths in (("projection", (_EXPORT, _TREE)), ("guide", (_GUIDE,))):
        latest = _git(root, "log", "-1", "--format=%H", "--", *paths).decode().strip()
        if key == "projection" and "installation" in proof:
            # A record inside the inventory cannot name its own commit. Require
            # its committed bytes, previous inventory and complete new snapshot.
            parent = _git(root, "log", "-1", "--format=%H", latest + "^", "--", *paths).decode().strip()
            _require(parent == proof["projection"] and parent != latest)
            _require(_read(root, latest, EVIDENCE) == raw)
            proof["installation"] = latest
        else:
            _require(latest == proof[key])
    url = f"https://github.com/{slug}/releases/tag/v{version}"
    github = proof["github"]
    stamp = github["published_at"]
    _require(github == {"tag_name": "v" + version, "html_url": url, "published_at": stamp})
    _require(
        isinstance(stamp, str)
        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp) is not None
    )
    day = datetime.fromisoformat(stamp).date().isoformat()
    record = proof["zenodo"]
    year = record["publication_date"]
    _require(year in (day[:4], day))
    _require(
        record
        == {
            "doi": pub["version_doi"],
            "version": version,
            "publication_date": year,
            "release": {"identifier": url, "scheme": "url", "relation": "isSupplementTo", "resource_type": "software"},
        }
    )
    return proof, day


def _snapshot(root: Path, commit: str, slug: str) -> dict[str, Any]:
    """Recompute both inventories against their own committed files and executable modes."""
    raw = _read(root, commit, _EXPORT)
    export = _object(raw)
    owner = _object(_read(root, commit, _TREE))
    _require(type(export["schema_version"]) is int and export["schema_version"] == 2)
    _require(owner["schema_version"] == "template-publication-tree/1")
    _require(owner["destination"] == {"branch": "main", "repository": f"https://github.com/{slug}"})
    records = owner["files"]
    files = export["files"]
    _require(isinstance(records, dict) and isinstance(files, dict))
    _require(set(records) == set(files) | {_EXPORT} and _EXPORT not in files)
    _require(records[_EXPORT] == {"mode": 0o644, "sha256": _digest(raw)})
    _require(all(records[path]["sha256"] == value for path, value in files.items()))
    _require(all(records[name]["mode"] == 0o644 for name in (_GUIDE, _CFF, *_SIDE)))
    _archive(root, commit, records)
    return export


def _creators(doc: dict[str, Any]) -> list[tuple[str, str, str]]:
    def one(person: dict[str, Any]) -> tuple[str, str, str]:
        return (
            person["family-names"],
            person["given-names"],
            str(person.get("orcid", "")).removeprefix("https://orcid.org/"),
        )

    _require(
        isinstance(doc["authors"], list)
        and bool(doc["authors"])
        and all(isinstance(row, dict) for row in doc["authors"])
    )
    return [one(row) for row in doc["authors"]]


def _guide(root: Path, publisher: str, guide: str) -> str:
    old = _read(root, publisher, _GUIDE).decode()
    raw = _file(root, _GUIDE)
    _require(raw == _read(root, guide, _GUIDE))
    current = raw.decode()
    _require(old.count(STANDALONE_BLOCK_BEGIN) == old.count(STANDALONE_BLOCK_END) == 1)
    location = "[`manuscript/config.yaml`](manuscript/config.yaml)"
    mapped = "[`docs/manuscript/config.yaml`](docs/manuscript/config.yaml)"
    block = extract_standalone_publication_block(old)
    _require(
        block.count(location) == 1 and block.replace(location, mapped) == extract_standalone_publication_block(current)
    )
    return current


def edition_evidence(
    root: Path, slug: str, version: str, pub: dict[str, Any], export_digest: str
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], str] | None:
    """Verify the correction without altering either ownership manifest or trusting a tag alone."""
    try:
        proof, day = _release(root, slug, version, pub)
        publisher, projection = proof["publisher"], proof["projection"]
        source = _snapshot(root, publisher, slug)
        active = source if projection == publisher else _snapshot(root, projection, slug)
        if "installation" in proof:
            previous = active
            projection = proof["installation"]
            active = _snapshot(root, projection, slug)
            _require(
                json.dumps({**previous, "files": {}}, sort_keys=True)
                == json.dumps({**active, "files": {}}, sort_keys=True)
            )
            _require(set(active["files"]) >= set(previous["files"]))
            _require(active["files"][EVIDENCE] == _digest(_file(root, EVIDENCE)))
            for path in (_CFF, _GUIDE, *_SIDE):
                _require(active["files"][path] == _digest(_file(root, path)))
            _require(
                {k: v for k, v in previous["files"].items() if k.startswith("_template_resources/")}
                == {k: v for k, v in active["files"].items() if k.startswith("_template_resources/")}
            )
        _require((EVIDENCE in active["files"]) == ("installation" in proof))
        for key in (_EXPORT, _TREE):
            _require(_read(root, projection, key) == _file(root, key))
        _require(_digest(_read(root, projection, _EXPORT)) == export_digest)
        _require(
            json.dumps({**source, "files": {}}, sort_keys=True) == json.dumps({**active, "files": {}}, sort_keys=True)
        )
        _require(
            {k: v for k, v in source["files"].items() if k.startswith("_template_resources/")}
            == {k: v for k, v in active["files"].items() if k.startswith("_template_resources/")}
        )
        records = {}
        for key in _SIDE:
            raw = _file(root, key)
            _require(raw == _read(root, publisher, key))
            records[key] = _object(raw)
        tagged = load_metadata_yaml(_read(root, proof["release"], _CFF).decode())
        deposit = _object(_read(root, proof["release"], ".zenodo.json"))
        _require(deposit["version"] == version and deposit["license"] == records[".zenodo.json"]["license"])
        _require(deposit.get("doi", pub["version_doi"]) == pub["version_doi"])
        _require(
            [
                link
                for link in deposit["related_identifiers"]
                if isinstance(link, dict) and link.get("relation") == "isVersionOf"
            ]
            == [{"scheme": "doi", "identifier": pub["doi"], "relation": "isVersionOf"}]
        )
        original = _read(root, publisher, _CFF).decode()
        issued = load_metadata_yaml(original)
        if not isinstance(tagged, dict) or not isinstance(issued, dict):
            return None
        _require(tagged["version"] == issued["version"] == version and tagged["doi"] == issued["doi"] == pub["doi"])
        _require(software_identifiers_match(tagged, pub))
        _require(tagged["license"] == issued["license"] and _creators(tagged) == _creators(issued))
        _require(
            tagged["repository-code"]
            in (f"https://github.com/{slug}", f"https://github.com/{slug.split('/')[0]}/template")
        )
        _require(str(tagged["date-released"]) == day)
        later = str(issued["date-released"])
        _require(
            date.fromisoformat(later).isoformat() == later == records["codemeta.json"]["dateModified"] and later > day
        )
        field = f"date-released: '{later}'"
        _require(original.splitlines().count(field) == 1 and original.count(field) == 1)
        current = _file(root, _CFF)
        _require(original.replace(field, f"date-released: '{day}'").encode() == current)
        citation = load_metadata_yaml(current.decode())
        if not isinstance(citation, dict):
            return None
        return citation, records, _guide(root, publisher, proof["guide"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        return None
