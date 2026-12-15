"""Live file descriptors, separate observations and lossless loader evidence storage."""

from __future__ import annotations

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_cell_selection import native_union_members
from infrastructure.reporting.native_loader_protocol import CHUNK, body, chunks_content
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _observe(root: Path, path: Path) -> dict:
    with path.open("rb") as stream:
        return body(root, stream.fileno(), time.monotonic() + 30)


def _replay(root: Path, observed: dict, limit: int) -> bytes:
    reader = SnapshotReader(root)
    payload = {k: observed[k] for k in ("chunks", "bytes", "sha256")}
    value = chunks_content(payload, reader, limit=limit, deadline=time.monotonic() + 30)
    assert reader.unchanged()
    return value


def test_independent_descriptors_bind_the_same_bytes_with_distinct_identities(tmp_path: Path) -> None:
    raw = b"a" * CHUNK * 2 + b"last"
    files = [tmp_path / f"image{i}" for i in range(2)]
    for path in files:
        path.write_bytes(raw)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda path: _observe(tmp_path, path), files))
    assert first["identity"]["inode"] != second["identity"]["inode"]
    assert first["chunks"] == second["chunks"]
    assert first["chunks"][0] == first["chunks"][1] != first["chunks"][2]
    assert first["bytes"] == len(raw) and first["sha256"] == hashlib.sha256(raw).hexdigest()
    for item in (first, second):
        assert _replay(tmp_path, item, len(raw)) == raw
        with pytest.raises(ValueError):
            _replay(tmp_path, item, len(raw) - 1)
    unique = {row["path"]: row for row in first["chunks"]}
    assert len(unique) == 2
    assert {p.relative_to(tmp_path).as_posix() for p in (tmp_path / "output").rglob("*.bin")} == set(unique)
    union = native_union_members(tuple((scope, tuple(unique.values())) for scope in PUBLIC_PROJECT_NAMES))
    assert len(union) == 2 and sum(row["bytes"] for row in union) == CHUNK + 4
    files[1].write_bytes(b"changed")
    changed = _observe(tmp_path, files[1])
    assert changed["chunks"] != first["chunks"]
    assert _replay(tmp_path, changed, 7) == b"changed"
    assert _replay(tmp_path, first, len(raw)) == raw


@pytest.mark.parametrize("damage", ["truncated", "same-size", "symlink", "alias", "directory"])
def test_conflicting_loader_chunk_is_never_repaired_or_trusted(tmp_path: Path, damage: str) -> None:
    source = tmp_path / "image"
    source.write_bytes(b"original")
    observed = _observe(tmp_path, source)
    path = tmp_path / observed["chunks"][0]["path"]
    if damage == "alias":
        (tmp_path / "alias").hardlink_to(path)
    elif damage in {"symlink", "directory"}:
        path.unlink()
        if damage == "symlink":
            path.symlink_to(source)
        else:
            path.mkdir()
    else:
        path.write_bytes(b"x" if damage == "truncated" else b"replaced")
    before = path.lstat()
    with pytest.raises((ValueError, OSError)):
        _observe(tmp_path, source)
    assert path.lstat() == before
    assert source.read_bytes() == b"original"
    if damage in {"truncated", "same-size"}:
        with pytest.raises(ValueError):
            _replay(tmp_path, observed, 8)


def test_expired_callback_cannot_reuse_retained_loader_bytes(tmp_path: Path) -> None:
    path = tmp_path / "image"
    path.write_bytes(b"held")
    _observe(tmp_path, path)
    with path.open("rb") as stream, pytest.raises((ValueError, TimeoutError)):
        body(tmp_path, stream.fileno(), time.monotonic() - 1)
