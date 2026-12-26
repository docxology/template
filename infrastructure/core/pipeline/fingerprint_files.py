"""Held-directory filesystem observations for content fingerprints."""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
_ANCESTOR_FLAGS = getattr(os, "O_PATH", os.O_RDONLY) | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
_FILE_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | os.O_NONBLOCK


def _relative_name(path: Path, root: Path) -> str:
    """Compute a lexical name without rebuilding each ancestor as a Path."""
    parts = path.parts
    prefix = root.parts
    if path.anchor != root.anchor or parts[: len(prefix)] != prefix:
        return path.relative_to(root).as_posix()
    return "/".join(parts[len(prefix) :]) or "."


def observation(value: os.stat_result) -> tuple[int, ...]:
    """Include identity, content-change clocks, permissions, and length."""
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns, value.st_mode)


def verify_directory(parent: int, name: str, descriptor: int) -> None:
    """Refuse detached or substituted directory paths."""
    expected = os.fstat(descriptor)
    observed = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if not stat.S_ISDIR(observed.st_mode) or (expected.st_dev, expected.st_ino) != (observed.st_dev, observed.st_ino):
        raise ValueError("Fingerprint directory changed during observation")


@contextmanager
def open_directory(parent: int, name: str) -> Iterator[int]:
    """Open one real directory relative to its already-held parent."""
    try:
        descriptor = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
    except OSError as exc:
        raise ValueError(f"Fingerprint refuses symlink or non-directory component: {name}") from exc
    try:
        yield descriptor
        verify_directory(parent, name, descriptor)
    finally:
        os.close(descriptor)


@contextmanager
def anchored_parent(path: Path) -> Iterator[int | None]:
    """Hold the lexical ancestor chain without following a symlink anywhere.

    A missing ancestor is an explicit missing-path observation. Existing
    ancestors are rechecked even in that case. Callers use canonical absolute
    paths; platform aliases such as a symlinked temporary root must be resolved
    deliberately before nominating a fingerprint boundary.
    """
    path = path.absolute()
    if ".." in path.parts:
        raise ValueError("Fingerprint paths cannot contain parent traversal")
    descriptors = [os.open(path.anchor, _ANCESTOR_FLAGS)]
    bindings: list[tuple[int, str, int]] = []
    current: int | None = descriptors[0]
    try:
        for name in path.parent.parts[1:]:
            assert current is not None
            try:
                child = os.open(name, _ANCESTOR_FLAGS, dir_fd=current)
            except FileNotFoundError:
                current = None
                break
            except OSError as exc:
                raise ValueError(f"Fingerprint refuses symlink or non-directory ancestor: {name}") from exc
            descriptors.append(child)
            bindings.append((current, name, child))
            current = child
        yield current
        for parent, name, descriptor in reversed(bindings):
            verify_directory(parent, name, descriptor)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def declared_lean_runtime_roots(project_root: Path) -> frozenset[Path]:
    """Exclude exact build roots beside the two Source-declared Lake files.

    The project Lean producers recognize ``lean/lakefile.lean`` and
    ``formal/lean/lakefile.lean``, snapshotting those directories apart from
    their ``.lake`` runtime. Other nested names remain authored inputs; this
    never infers exclusions from Git ignore/tracking state.
    """
    roots: set[Path] = set()
    for relative in ("lean/lakefile.lean", "formal/lean/lakefile.lean"):
        declaration = (project_root / relative).absolute()
        with anchored_parent(declaration) as parent:
            if parent is None:
                continue
            try:
                metadata = os.stat(declaration.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(metadata.st_mode):
                raise ValueError("Lean declaration requires physical no-follow Source")
            if stat.S_ISREG(metadata.st_mode):
                roots.add(declaration.parent / ".lake")
    return frozenset(roots)


def digest_file(path: Path, parent: int, name: str, original: os.stat_result, *, max_bytes: int | None = None) -> str:
    """Hash newly read bytes from the named inode under its held parent."""
    if not stat.S_ISREG(original.st_mode):
        raise ValueError(f"Content identity requires a regular file: {path}")
    if max_bytes is not None and original.st_size > max_bytes:
        raise ValueError("Fingerprint file exceeds its read budget")
    expected = observation(original)
    # Same-inode rewrites can leave even ctime unchanged on coarse clocks.
    descriptor = os.open(name, _FILE_FLAGS, dir_fd=parent)
    try:
        if observation(os.fstat(descriptor)) != expected:
            raise ValueError(f"Content changed before fingerprint read: {path}")
        digest = hashlib.sha256()
        size = 0
        while chunk := os.read(
            descriptor, 1024 * 1024 if max_bytes is None else min(1024 * 1024, max_bytes + 1 - size)
        ):
            size += len(chunk)
            if max_bytes is not None and size > max_bytes:
                raise ValueError("Fingerprint file exceeds its read budget")
            digest.update(chunk)
        if size != original.st_size or observation(os.fstat(descriptor)) != expected:
            raise ValueError(f"Content changed during fingerprint read: {path}")
        if observation(os.stat(name, dir_fd=parent, follow_symlinks=False)) != expected:
            raise ValueError(f"Content changed during fingerprint observation: {path}")
        return digest.hexdigest()
    finally:
        os.close(descriptor)


def digest_and_read_file(
    path: Path, parent: int, name: str, original: os.stat_result, *, max_bytes: int | None = None
) -> tuple[str, bytes]:
    """Hash and retain one fresh bounded regular file under its held parent."""
    if not stat.S_ISREG(original.st_mode):
        raise ValueError(f"Content identity requires a regular file: {path}")
    if max_bytes is not None and original.st_size > max_bytes:
        raise ValueError("Fingerprint file exceeds its read budget")
    expected = observation(original)
    descriptor = os.open(name, _FILE_FLAGS, dir_fd=parent)
    try:
        if observation(os.fstat(descriptor)) != expected:
            raise ValueError(f"Content changed before fingerprint read: {path}")
        chunks: list[bytes] = []
        size = 0
        while chunk := os.read(
            descriptor, 1024 * 1024 if max_bytes is None else min(1024 * 1024, max_bytes + 1 - size)
        ):
            size += len(chunk)
            if max_bytes is not None and size > max_bytes:
                raise ValueError("Fingerprint file exceeds its read budget")
            chunks.append(chunk)
        if size != original.st_size or observation(os.fstat(descriptor)) != expected:
            raise ValueError(f"Content changed during fingerprint read: {path}")
        if observation(os.stat(name, dir_fd=parent, follow_symlinks=False)) != expected:
            raise ValueError(f"Content changed during fingerprint observation: {path}")
        content = b"".join(chunks)
        return hashlib.sha256(content).hexdigest(), content
    finally:
        os.close(descriptor)


def digest_path(root: Path, path: Path, *, max_bytes: int) -> str:
    """Digest fresh bounded file bytes with no-follow ancestry and closing checks."""
    if type(max_bytes) is not int or max_bytes < 0:
        raise ValueError("Fingerprint read budget must be a nonnegative integer")
    root = root.absolute()
    path = path.absolute()
    if ".." in root.parts:
        raise ValueError("Fingerprint confinement root cannot contain parent traversal")
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise ValueError("Fingerprint target escapes confinement root") from exc
    if not relative.parts or ".." in relative.parts:
        raise ValueError("Fingerprint target must name a confined file")
    with anchored_parent(path) as parent:
        if parent is None:
            raise FileNotFoundError(path)
        original = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        return digest_file(path, parent, path.name, original, max_bytes=max_bytes)
