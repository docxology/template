"""Verify a resource-only projection of a publisher's frozen mirror inventory."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from infrastructure.documentation.publication_standalone import (
    STANDALONE_BLOCK_BEGIN,
    STANDALONE_BLOCK_END,
    extract_standalone_publication_block,
)

__all__ = ["HISTORY", "verified_projection"]

HISTORY = ".template-publication-history.json"
_EXPORT = ".template-export.json"
_TREE = ".template-publication-tree.json"
_GUIDE = "STANDALONE.md"
_RELEASE = ("CITATION.cff", "codemeta.json", ".zenodo.json")
_RESOURCES = "_template_resources/"
_BUDGET = 128 * 1024 * 1024


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("publication history does not match the mirror")


def _git(root: Path, *args: str, payload: bytes = b"") -> bytes:
    """Only inspect local objects. Inherited Git context must not select another index or history."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_NO_LAZY_FETCH="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_GRAFT_FILE=os.devnull,
    )
    return subprocess.run(
        ["git", "--no-replace-objects", "--no-optional-locks", "-C", str(root), *args],
        env=env,
        input=payload,
        capture_output=True,
        timeout=15,
        check=True,
    ).stdout


def _object(raw: bytes) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        data = dict(pairs)
        _require(len(data) == len(pairs))
        return data

    def reject_number(_: str) -> None:
        raise ValueError("publication inventories only use integer numbers")

    value = json.loads(
        raw.decode("utf-8"), object_pairs_hook=unique, parse_float=reject_number, parse_constant=reject_number
    )
    if not isinstance(value, dict):
        raise ValueError("expected a publication record")
    return value


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read(root: Path, revision: str, path: str) -> bytes:
    selector = f"{revision}:{path}"
    _require(int(_git(root, "cat-file", "-s", selector)) <= 4 * 1024 * 1024)
    return _git(root, "cat-file", "blob", selector)


def _archive(root: Path, revision: str, files: dict[str, Any]) -> None:
    """Compare all publisher-owned hashes and executable bits with the original Git objects."""
    entries: dict[str, tuple[int, bytes, int]] = {}
    listing = _git(root, "ls-tree", "-rlz", revision)
    for line in listing.split(b"\0")[:-1]:
        meta, name = line.split(b"\t", 1)
        path = name.decode("utf-8")
        if path.startswith(_RESOURCES):
            _require(path in files)
        if path in files:
            mode, kind, oid, size = meta.split()
            _require(mode in (b"100644", b"100755") and kind == b"blob" and path not in entries)
            entries[path] = int(mode, 8) & 0o777, oid, int(size)
    _require(0 < len(entries) <= 10000 and entries.keys() == files.keys())
    _require(sum(size for _, _, size in entries.values()) <= _BUDGET)
    objects = b"".join(oid + b"\n" for _, oid, _ in entries.values())
    stream = io.BytesIO(_git(root, "cat-file", "--batch", payload=objects))
    for path, (permissions, oid, count) in entries.items():
        _require(stream.readline().split() == [oid, b"blob", str(count).encode()])
        _require(isinstance(files[path], dict) and type(files[path]["mode"]) is int)
        digest = _digest(stream.read(count))
        _require(stream.read(1) == b"\n" and files[path] == {"mode": permissions, "sha256": digest})
    _require(not stream.read(1))


def _commits(root: Path, published: str) -> tuple[str, str, str, str]:
    path = root / HISTORY
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024)
    raw = path.read_bytes()
    _require(raw == _read(root, "", HISTORY))
    proof = _object(raw)
    names = ("release", "publisher", "projection", "guide")
    _require(set(proof) == {"schema_version", *names})
    _require(proof["schema_version"] == "template-publication-history/1")
    release, publisher, projection, guide = (proof[k] for k in names)
    _require(all(isinstance(proof[k], str) and re.fullmatch("[0-9a-f]{40}", proof[k]) for k in names))
    _require(_git(root, "rev-parse", "--show-toplevel").decode().strip() == str(root.resolve()))
    _require(_git(root, "rev-parse", "--is-shallow-repository").strip() == b"false")
    tag = _git(root, "show-ref", "--verify", "--hash", f"refs/tags/v{published}").decode().strip()
    _require(re.fullmatch("[0-9a-f]{40}", tag) is not None)
    _require(_git(root, "rev-parse", "--verify", f"{tag}^{{commit}}").decode().strip() == release)
    _git(root, "merge-base", "--is-ancestor", release, publisher)
    _require(_git(root, "rev-list", "-1", "--parents", projection).decode().split() == [projection, publisher])
    _git(root, "merge-base", "--is-ancestor", projection, guide)
    _git(root, "merge-base", "--is-ancestor", guide, "HEAD")
    _require(_git(root, "log", "-1", "--format=%H", "--", _EXPORT, _TREE).decode().strip() == projection)
    _require(_git(root, "log", "-1", "--format=%H", "--", _GUIDE).decode().strip() == guide)
    return release, publisher, projection, guide


def _projection(root: Path, publisher: str, projection: str) -> tuple[dict[str, Any], dict[str, Any]]:
    frozen_raw = _read(root, publisher, _EXPORT)
    export = _object(frozen_raw)
    tree = _object(_read(root, publisher, _TREE))
    _require(type(export["schema_version"]) is int and export["schema_version"] == 2)
    _require(tree["schema_version"] == "template-publication-tree/1")
    _require(not _git(root, "ls-tree", "-z", projection, "--", _RESOURCES.rstrip("/")))
    records = tree["files"]
    _require(isinstance(records, dict) and isinstance(export["files"], dict))
    _require(set(records) == set(export["files"]) | {_EXPORT})
    _require(records[_EXPORT] == {"mode": 0o644, "sha256": _digest(frozen_raw)})
    _require(all(records[key]["sha256"] == digest for key, digest in export["files"].items()))
    _require(any(path.startswith(_RESOURCES) for path in records))
    for name, original in ((_EXPORT, export), (_TREE, tree)):
        current = _read(root, projection, name)
        _require(current == (root / name).read_bytes())
        retained = {k: v for k, v in original["files"].items() if not k.startswith(_RESOURCES)}
        # Python equality alone also accepts a Boolean in place of 0 or 1.
        expected = {**original, "files": retained}
        _require(json.dumps(_object(current), sort_keys=True) == json.dumps(expected, sort_keys=True))
    _archive(root, publisher, records)
    return export, tree


def verified_projection(
    root: Path,
    published: str,
    digests: dict[str, Any],
    inventory_digest: str,
    guide: bytes,
) -> bool:
    """Require exact admitted Git history and preserve the publication block through layout migration."""
    try:
        release, publisher, projection, migrated = _commits(root, published)
        export, tree = _projection(root, publisher, projection)
        _require(_digest(_read(root, projection, _EXPORT)) == digests[_EXPORT])
        _require(_digest(_read(root, projection, _TREE)) == inventory_digest)
        for name in _RELEASE:
            _require(_digest(_read(root, release, name)) == digests[name] == export["files"][name])
        historical = _read(root, publisher, _GUIDE)
        _require(_digest(historical) == export["files"][_GUIDE] == digests[_GUIDE])
        _require(tree["files"][_GUIDE]["mode"] == 0o644 and guide == _read(root, migrated, _GUIDE))
        original = historical.decode("utf-8")
        _require(original.count(STANDALONE_BLOCK_BEGIN) == original.count(STANDALONE_BLOCK_END) == 1)
        old = extract_standalone_publication_block(original)
        new = extract_standalone_publication_block(guide.decode("utf-8"))
        location = "[`manuscript/config.yaml`](manuscript/config.yaml)"
        mapped = "[`docs/manuscript/config.yaml`](docs/manuscript/config.yaml)"
        return old.count(location) == 1 and old.replace(location, mapped) == new
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.SubprocessError):
        return False
