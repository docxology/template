"""Confined one-read snapshots shared by facts and their receipt hashes."""

from __future__ import annotations

import hashlib
import json
import math
import os
import stat
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from infrastructure.core.files.secure_write import read_bytes_confined
from infrastructure.core.pipeline.fingerprint_files import anchored_parent, digest_file, observation, verify_directory
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES

if TYPE_CHECKING:
    from infrastructure.project.public_hosted_origin import HostedOriginIdentity, HostedRootAuthorization
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation

PUBLIC_ROOT_FILES = frozenset(
    {
        ".dockerignore",
        ".gitattributes",
        ".gitignore",
        ".gitmodules",
        ".ignore",
        ".pre-commit-config.yaml",
        ".python-version",
        "AGENTS.md",
        "CHANGELOG.md",
        "CITATION.cff",
        "CONTRIBUTING.md",
        "ISA.md",
        "LICENSE",
        "MAINTAINERS.md",
        "README.md",
        "START_HERE.md",
        "STATUS.md",
        "TO-DO.md",
        "bandit.yaml",
        "conftest.py",
        "intent.yaml",
        "package-lock.json",
        "package.json",
        "pyproject.toml",
        "run.config.example.yaml",
        "run.sh",
        "secure_run.sh",
        "uv.lock",
    }
)
# Public generic agent configuration is exact; machine-local state stays excluded.
PUBLIC_AGENT_DIRECTORIES = frozenset({".agents/skills", ".agents/workflows", ".agents/roles"})
PUBLIC_AGENT_FILES = frozenset(
    {
        ".agents/AGENTS.md",
        ".agents/README.md",
        ".agents/context-engineering.lock.json",
        ".agents/skill_manifest.json",
        ".agents/operations_manifest.json",
        ".agents/state/README.md",
        ".agents/state/continual-learning-memory.example.json",
    }
)
_ROOT_OBSERVATIONS = frozenset({"docs_lint.json", "lint.json", "readiness_receipt.json"})
_PROJECT_PREFIXES = frozenset(Path(name).parts for name in PUBLIC_PROJECT_NAMES)
_OUTPUT_PREFIXES = _PROJECT_PREFIXES | frozenset((Path(name).name,) for name in PUBLIC_PROJECT_NAMES) | {("readiness",)}
_PROJECT_PREFIX_DEPTHS = frozenset(len(prefix) for prefix in _PROJECT_PREFIXES)
_OUTPUT_PREFIX_DEPTHS = frozenset(len(prefix) for prefix in _OUTPUT_PREFIXES)
# One complete compact native-execution evidence member may exceed the ordinary
# 64 MiB archive limit while remaining inside this bounded per-snapshot ceiling.
MAX_SNAPSHOT_BYTES = 512 * 1024 * 1024


def _has_public_prefix(parts: tuple[str, ...], prefixes: frozenset[tuple[str, ...]], depths: frozenset[int]) -> bool:
    """Compare lexical components without reconstructing every public project path.

    These immutable sets derive only from Source's roster. Filesystem custody
    remains a fresh observation for every path and every unchanged check.
    """
    return any(parts[:depth] in prefixes for depth in depths)


def json_value_from_bytes(content: bytes) -> Any:
    """Decode any retained JSON value without ambiguous fields at any depth."""

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"acceptance artifact repeats JSON field: {key}")
            result[key] = value
        return result

    return json.loads(content, object_pairs_hook=unique_object)


def json_object_from_bytes(content: bytes) -> dict[str, Any]:
    """Keep semantic evidence object-only after duplicate-safe value decoding."""
    value = json_value_from_bytes(content)
    if not isinstance(value, dict):
        raise ValueError("acceptance artifact must be a JSON object")
    return value


@dataclass(frozen=True)
class ArtifactSnapshot:
    """One exact file observation; a second discovery cannot replace its facts."""

    path: Path
    relative: str
    content: bytes
    sha256: str
    identity: tuple[int, int, int, int]

    def json_object(self) -> dict[str, Any]:
        """Reject non-object evidence and ambiguous duplicate fields at any depth."""
        return json_object_from_bytes(self.content)


@dataclass
class _SnapshotDirectory:
    files: list[ArtifactSnapshot] = field(default_factory=list)
    children: dict[str, _SnapshotDirectory] = field(default_factory=dict)


@dataclass(frozen=True)
class _SnapshotExpectedDirectory:
    files: tuple[ArtifactSnapshot, ...]
    children: Mapping[str, _SnapshotExpectedDirectory]


def _freeze_snapshot_directory(node: _SnapshotDirectory) -> _SnapshotExpectedDirectory:
    """Freeze only expected names and held objects; retain no live observations."""
    pending = [(node, False)]
    frozen: dict[int, _SnapshotExpectedDirectory] = {}
    while pending:
        current, closing = pending.pop()
        if not closing:
            pending.append((current, True))
            pending.extend((child, False) for child in reversed(tuple(current.children.values())))
        else:
            frozen[id(current)] = _SnapshotExpectedDirectory(
                tuple(current.files),
                MappingProxyType({name: frozen[id(child)] for name, child in current.children.items()}),
            )
    return frozen[id(node)]


@dataclass
class _SnapshotFrame:
    descriptor: int
    name: str | None
    files: Iterator[ArtifactSnapshot]
    children: Iterator[tuple[str, _SnapshotDirectory | _SnapshotExpectedDirectory]]


def _snapshot_directory_unchanged(descriptor: int, node: _SnapshotDirectory | _SnapshotExpectedDirectory) -> bool:
    """Walk held lexical names with fresh handles bounded by path depth."""
    flags = getattr(os, "O_PATH", os.O_RDONLY) | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    frames = [_SnapshotFrame(descriptor, None, iter(node.files), iter(node.children.items()))]
    try:
        while frames:
            frame = frames[-1]
            try:
                item = next(frame.files)
            except StopIteration:
                try:
                    name, child = next(frame.children)
                except StopIteration:
                    if len(frames) == 1:
                        frames.pop()
                        continue
                    try:
                        assert frame.name is not None
                        verify_directory(frames[-2].descriptor, frame.name, frame.descriptor)
                    finally:
                        frames.pop()
                        os.close(frame.descriptor)
                    continue
                opened = os.open(name, flags, dir_fd=frame.descriptor)
                try:
                    nested = _SnapshotFrame(opened, name, iter(child.files), iter(child.children.items()))
                    frames.append(nested)
                except BaseException:
                    os.close(opened)
                    raise
            else:
                observed = os.stat(item.path.name, dir_fd=frame.descriptor, follow_symlinks=False)
                identity = observed.st_ino, observed.st_size, observed.st_mtime_ns, observed.st_ctime_ns
                if not stat.S_ISREG(observed.st_mode) or identity != item.identity:
                    return False
                digest = digest_file(item.path, frame.descriptor, item.path.name, observed, max_bytes=identity[1])
                if digest != item.sha256:
                    return False
        return True
    finally:
        for frame in reversed(frames[1:]):
            os.close(frame.descriptor)


def _directory_membership(directory: Path, names: frozenset[str]) -> tuple[int, ...]:
    """Observe one bounded flat directory through a fresh no-follow handle."""
    with anchored_parent(directory / ".membership") as parent:
        if parent is None:
            raise ValueError("held artifact directory is absent")
        descriptor = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        try:
            before = observation(os.fstat(descriptor))
            missing = set(names)
            with os.scandir(descriptor) as entries:
                for entry in entries:
                    if entry.name not in missing or not entry.is_file(follow_symlinks=False):
                        raise ValueError("held directory contains an unexpected or nonregular artifact")
                    missing.remove(entry.name)
            if missing or observation(os.fstat(descriptor)) != before:
                raise ValueError("held directory changed or lacks a required artifact")
            return before
        finally:
            os.close(descriptor)


class SnapshotReader:
    """Read each public path once; detect mutation before the report completes."""

    def __init__(
        self,
        repo_root: Path,
        *,
        hosted_origin: Any = None,
        native_operation: Any = None,
        native_producer_operation: Any = None,
        native_control_operation: Any = None,
        operation_deadline: float | None = None,
    ) -> None:
        if operation_deadline is not None and (
            type(operation_deadline) not in (int, float) or not math.isfinite(operation_deadline)
        ):
            raise ValueError("snapshot reader needs an original finite operation deadline")
        self.root = repo_root.resolve()
        self.operation_deadline = operation_deadline
        self.hosted_origin = hosted_origin
        self._hosted_root_authorization: HostedRootAuthorization | None = None
        # Live external context only; receipt decoding never populates this.
        self._native_operation = native_operation
        # Explicit live owner only; never inferred from retained receipt DATA.
        self.native_producer_operation = native_producer_operation
        # A genuinely completed distinct original control; never receipt DATA.
        self.native_control_operation = native_control_operation
        self.snapshots: dict[Path, ArtifactSnapshot] = {}
        self._closed_directories: dict[Path, tuple[frozenset[str], tuple[int, ...]]] = {}
        # These caches contain only immutable lexical/expected structure. Every
        # read and unchanged call still performs its original physical checks.
        self._lexical_paths: dict[str, Path] = {}
        self._snapshot_tree: (
            tuple[
                Path,
                dict[Path, ArtifactSnapshot],
                tuple[tuple[Path, ArtifactSnapshot], ...],
                _SnapshotExpectedDirectory,
            ]
            | None
        ) = None
        self.validated_exports: dict[str, str] = {}
        self.validated_export_commits: dict[str, str] = {}

    @property
    def hosted_root_authorization(self) -> HostedRootAuthorization:
        """Bind the hosted Root verifier to this snapshot only when it is needed."""
        if self._hosted_root_authorization is None:
            from infrastructure.project.public_hosted_origin import HostedRootAuthorization

            self._hosted_root_authorization = HostedRootAuthorization(self)
        return self._hosted_root_authorization

    @property
    def hosted_origin_authorizations(self) -> Mapping[str, HostedOriginIdentity]:
        """Expose the existing authorization observations without admitting writes."""
        return self.hosted_root_authorization.observed

    @property
    def native_operation(self) -> Any:
        """Return the native context supplied to this reader."""
        return self._native_operation

    def bind_native_operation(self, operation: NativeReaderOperation) -> None:
        """Attach live native context after observing the original artifacts."""
        from infrastructure.reporting.native_format_joint_source import NativeReaderOperation

        if not isinstance(operation, NativeReaderOperation):
            raise ValueError("snapshot reader needs a live native operation")
        if self._native_operation is not None:
            raise ValueError("snapshot reader already has a native operation")
        self._native_operation = operation

    def _public_lexical_path(self, relative: str) -> Path:
        """Apply public scope policy without granting filesystem authority."""
        if not isinstance(relative, str) or not relative or "\\" in relative or "\0" in relative:
            raise ValueError("artifact path must be a public repository-relative string")
        path = self._lexical_paths.get(relative) if type(relative) is str else None
        if path is None:
            path = Path(relative)
            if type(relative) is str:
                # Cache parsed structure only; every policy below runs again.
                if len(self._lexical_paths) >= 16384:
                    self._lexical_paths.clear()
                self._lexical_paths[relative] = path
        if path.is_absolute() or not path.parts or ".." in path.parts:
            raise ValueError("artifact path is absolute or traverses outside public scope")
        parts = path.parts
        if any(
            part == ".private_projects_root"
            or part == ".env"
            or part.startswith(".env.")
            and not part.endswith((".example", ".template"))
            for part in parts
        ):
            raise ValueError("artifact references a private credential/control filename")
        if len(parts) == 1 and parts[0] not in PUBLIC_ROOT_FILES | _ROOT_OBSERVATIONS:
            raise ValueError("root artifact is outside the source-owned public file policy")
        if parts[0] == "projects" and not _has_public_prefix(parts[1:], _PROJECT_PREFIXES, _PROJECT_PREFIX_DEPTHS):
            raise ValueError("artifact path references a private or unknown project")
        if parts[0] == "output" and not _has_public_prefix(parts[1:], _OUTPUT_PREFIXES, _OUTPUT_PREFIX_DEPTHS):
            raise ValueError("artifact path references private or unknown output")
        if parts[0] in {"fonds", "rules", "tools"} and not path.is_relative_to(Path(parts[0]) / "templates"):
            raise ValueError("artifact references private resource state")
        if (
            parts[0] == ".agents"
            and relative not in PUBLIC_AGENT_FILES
            and not any(path.is_relative_to(Path(directory)) for directory in PUBLIC_AGENT_DIRECTORIES)
        ):
            raise ValueError("artifact references private agent state")
        if len(parts) > 1 and parts[0] not in {
            "projects",
            "output",
            "docs",
            "infrastructure",
            "scripts",
            "tests",
            ".github",
            "fonds",
            "rules",
            "tools",
            ".agents",
        }:
            raise ValueError("artifact path is outside public evidence roots")
        return self.root / path

    def public_path(self, relative: str) -> Path:
        """Reject private, absolute, traversal, and symlink artifact references."""
        absolute = self._public_lexical_path(relative)
        parts = Path(relative).parts
        component = absolute
        # Admission fixes exactly len(parts) lexical components below root.
        for _ in parts:
            if component.is_symlink():
                raise ValueError("artifact path contains a symlink")
            component = component.parent
        resolved = absolute.resolve()
        try:
            common: str | None = os.path.commonpath((resolved, self.root))
        except ValueError:
            common = None
        if common is None or Path(common) != self.root:
            raise ValueError("artifact path escapes the repository")
        return absolute

    @staticmethod
    def _identity(path: Path) -> tuple[int, int, int, int]:
        stat = path.stat()
        return stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns

    def read(self, relative: str, *, max_bytes: int = MAX_SNAPSHOT_BYTES) -> ArtifactSnapshot:
        """Hash and parse the same bytes; refuse mid-read modification."""
        if type(max_bytes) is not int or not 0 < max_bytes <= MAX_SNAPSHOT_BYTES:
            raise ValueError("snapshot requires a positive bounded byte ceiling")
        path = self.public_path(relative)
        if path not in self.snapshots:
            before = self._identity(path)
            content = read_bytes_confined(self.root, path, max_bytes=max_bytes)
            if before != self._identity(path):
                raise ValueError("acceptance artifact changed while being read")
            self.snapshots[path] = ArtifactSnapshot(
                path,
                Path(relative).as_posix(),
                content,
                hashlib.sha256(content).hexdigest(),
                before,
            )
        if len(self.snapshots[path].content) > max_bytes:
            raise ValueError("held snapshot exceeds the admitted byte ceiling")
        return self.snapshots[path]

    def hold_exact_directory(self, first: ArtifactSnapshot, *others: ArtifactSnapshot) -> None:
        """Require exactly these already held siblings at every subsequent closing check."""
        items = (first, *others)
        directory = first.path.parent
        names = frozenset(item.path.name for item in items)
        if len(names) != len(items) or any(
            item.path.parent != directory or self.snapshots.get(item.path) is not item for item in items
        ):
            raise ValueError("exact directory membership requires distinct held sibling artifacts")
        current = names, _directory_membership(directory, names)
        if self._closed_directories.setdefault(directory, current) != current:
            raise ValueError("held artifact directory changed after admission")

    def retain_child_snapshots(self, child: SnapshotReader) -> None:
        """Retain a closed child’s observations under this reader's later physical checks.

        No operation or authorization is inherited. Repeated observations must
        agree on the exact file identity, bytes and closed directory membership.
        """
        if child is self or child.root != self.root or not child.unchanged():
            raise ValueError("cannot retain a changed or foreign child snapshot")
        if any(self.snapshots.get(path, item) != item for path, item in child.snapshots.items()) or any(
            self._closed_directories.get(path, item) != item for path, item in child._closed_directories.items()
        ):
            raise ValueError("child observations disagree with the enclosing snapshot")
        for path, snapshot in child.snapshots.items():
            self.snapshots.setdefault(path, snapshot)
        self._closed_directories.update(child._closed_directories)

    def unchanged(self) -> bool:
        """Check every held identity and digest through fresh, closing-checked directories.

        A directory handle is shared only within this invocation. No path or
        inode observation authorizes a later call; Source's enclosing directory,
        Git and implementation checks remain independent.
        """
        try:
            root, snapshots = self.root, self.snapshots
            if type(snapshots) is not dict:
                return False
            held = tuple(snapshots.items())
            closed = tuple(self._closed_directories.items())
            for path, item in held:
                if path != item.path or self._public_lexical_path(item.relative) != path:
                    return False
            if os.open not in os.supports_dir_fd or os.stat not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
                valid = all(
                    self.public_path(item.relative) == item.path
                    and self._identity(item.path) == item.identity
                    and hashlib.sha256(read_bytes_confined(root, item.path, max_bytes=len(item.content))).hexdigest()
                    == item.sha256
                    and self._identity(item.path) == item.identity
                    for _, item in held
                )
            else:
                valid = True
                if held:
                    structure = self._snapshot_tree
                    if (
                        structure is not None
                        and structure[0] == root
                        and structure[1] is snapshots
                        and len(structure[2]) == len(held)
                        and all(
                            old_path == path and old_item is item
                            for (old_path, old_item), (path, item) in zip(structure[2], held)
                        )
                    ):
                        tree = structure[3]
                    else:
                        builder = _SnapshotDirectory()
                        for path, item in held:
                            node = builder
                            for name in path.relative_to(root).parts[:-1]:
                                child = node.children.get(name)
                                if child is None:
                                    child = node.children[name] = _SnapshotDirectory()
                                node = child
                            node.files.append(item)
                        tree = _freeze_snapshot_directory(builder)
                        self._snapshot_tree = (root, snapshots, held, tree)
                    with anchored_parent(root / ".snapshot-root-witness") as descriptor:
                        if descriptor is None:
                            return False
                        valid = _snapshot_directory_unchanged(descriptor, tree)
            return (
                valid
                and all(
                    _directory_membership(directory, names) == identity
                    and all(directory / name in snapshots for name in names)
                    for directory, (names, identity) in closed
                )
                and tuple(self._closed_directories.items()) == closed
                and self.root == root
                and self.snapshots is snapshots
                and len(snapshots) == len(held)
                and all(snapshots.get(path) is item for path, item in held)
            )
        except (OSError, ValueError):
            return False
