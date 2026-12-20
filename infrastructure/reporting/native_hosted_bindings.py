"""Bind hosted Original bytes to the files the conformance reader actually consumed."""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from pathlib import Path

from infrastructure.core.pipeline.artifacts import collect_stable_output_inventory
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_hosted_origin import MAX_ARCHIVE
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_hosted_transport_archive import (
    MAX_MEMBERS,
    MAX_TOTAL,
    _hash,
    _path,
    is_transport_output,
)
from infrastructure.reporting.readiness_artifact_graph import artifact_references
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader, json_value_from_bytes


def held_native_bindings(reader: SnapshotReader, *, deadline: float) -> dict[str, tuple[str, int]]:
    """Freeze mutable Original dependencies after conformance, without retaining their bodies.

    This includes prior writes, read by run-owned blob path with no nested
    artifact binding, and all derived files read through the publication manifest.
    Neither these labels nor transported bytes grant process authority.
    """
    remaining(deadline)
    bindings: dict[str, tuple[str, int]] = {}
    total = 0
    for held in reader.snapshots.values():
        remaining(deadline)
        if is_transport_output(held.relative):
            bindings[held.relative] = (held.sha256, len(held.content))
            total += len(held.content)
            if len(bindings) > MAX_MEMBERS or total > MAX_TOTAL:
                raise ValueError("native held evidence exceeds its whole-target census")
    if not bindings or not reader.unchanged():
        raise ValueError("native conformance lost its held Original evidence")
    remaining(deadline)
    return bindings


def changed_native_outputs(
    reader: SnapshotReader,
    scope: str,
    published: Mapping[str, str],
    expected_identity: str,
    *,
    deadline: float,
) -> dict[str, tuple[str, int]]:
    """Bind every change to the same inventory identity observed by the worker.

    The receiver starts with the pristine published tree. This transport can
    carry new and replaced files but cannot express deletion of a stable output.
    """
    remaining(deadline)
    output = reader.public_path(f"projects/{scope}/output")
    inventory = collect_stable_output_inventory(output, max_snapshot_paths=100_000, original_deadline=deadline)
    if inventory.issues:
        raise ValueError("native transport cannot establish the stable output inventory")
    missing = set(published)
    changes: dict[str, tuple[str, int]] = {}
    observed = []
    for path in inventory.files:
        remaining(deadline)
        label = path.relative_to(reader.root).as_posix()
        held = reader.read(label)
        observed.append((path.relative_to(output).as_posix(), held.sha256))
        missing.discard(label)
        if held.sha256 != published.get(label):
            changes[label] = held.sha256, len(held.content)
    if missing:
        raise ValueError("native transport cannot omit a deleted published deliverable")
    if canonical_digest(observed) != expected_identity:
        raise ValueError("native transport stable outputs differ from the completed original")
    # Publication excludes these regenerable reports from the stable digest.
    # They can still be tracked files and must accompany the regenerated tree.
    reports = ["evidence_registry.json"]
    if scope == "templates/template_autoresearch_project":
        reports.extend(("autoresearch_readiness.json", "autoresearch_readiness.md"))
    for name in reports:
        label = f"projects/{scope}/output/reports/{name}"
        if reader.public_path(label).exists():
            report = reader.read(label)
            changes[label] = report.sha256, len(report.content)
    remaining(deadline)
    return changes


def _walk_error(error: OSError) -> None:
    raise error


def native_hosted_bindings(
    root: Path,
    directory: Path,
    *,
    cells: Mapping[str, Path],
    held_bindings: Mapping[str, Mapping[str, tuple[str, int]]],
    deliverables: Mapping[str, tuple[str, int]],
    receipt: ArtifactSnapshot,
    deadline: float,
) -> dict[str, tuple[str | None, int | None]]:
    """Join supervised cells, held mutable files and exact readiness links.

    Project data, including JSON output and historical blobs, belongs to the
    project schema. Only readiness JSON can nominate further Root artifacts.
    The caller rechecks every member against this census while sharding.
    """
    remaining(deadline)
    if not cells or cells.keys() != held_bindings.keys():
        raise ValueError("native hosted transport requires the complete conformance census")
    reader = SnapshotReader(root)
    destination = directory.relative_to(root)
    bindings: dict[str, tuple[str | None, int | None]] = {}
    pending: list[str] = []

    def admit(label: str, digest: str | None = None, size: int | None = None) -> None:
        remaining(deadline)
        label = _path(label)
        if digest is not None:
            _hash(digest)
        if size is not None and (type(size) is not int or not 0 <= size <= MAX_ARCHIVE):
            raise ValueError("native retained binding exceeds the logical file limit")
        if label in bindings:
            expected, count = bindings[label]
            if (expected is not None and digest is not None and expected != digest) or (
                count is not None and size is not None and count != size
            ):
                raise ValueError("native retained graph references conflicting bytes for one path")
            bindings[label] = expected or digest, count if count is not None else size
            return
        path = reader.public_path(label)
        if not is_transport_output(label):
            # The installed reader independently admits exact-commit Source.
            # Never overwrite it with a transported copy.
            source = reader.read(label)
            if source.sha256 != digest or (size is not None and size != len(source.content)):
                raise ValueError("native transport source binding differs from the independently held Source")
            return
        if Path(label).is_relative_to(destination):
            raise ValueError("native transport refuses recursively packing its own output")
        bindings[label] = digest, size
        if len(bindings) > MAX_MEMBERS:
            raise ValueError("native target exceeds its Source-owned file census")
        if path.suffix == ".json" and path.is_relative_to(root / "output/readiness"):
            pending.append(label)

    for label, (digest, size) in deliverables.items():
        admit(label, digest, size)
    for scope, cell in cells.items():
        for label, (digest, size) in held_bindings[scope].items():
            admit(label, digest, size)
        for owner, directories, names in os.walk(cell, followlinks=False, onerror=_walk_error):
            remaining(deadline)
            for name in directories:
                if not stat.S_ISDIR((Path(owner) / name).lstat().st_mode):
                    raise ValueError("native original cell contains a substituted/symlink directory")
            for name in names:
                path = Path(owner) / name
                if not stat.S_ISREG(path.lstat().st_mode):
                    raise ValueError("native original cell contains a nonregular retained member")
                admit(path.relative_to(root).as_posix())

    admit(receipt.relative, receipt.sha256, len(receipt.content))
    while pending:
        label = pending.pop()
        remaining(deadline)
        snapshot = SnapshotReader(root).read(label)
        # Pin even files first encountered during the physical cell walk, so
        # a later incoming edge or a changed JSON body cannot replace the graph.
        admit(label, snapshot.sha256, len(snapshot.content))
        payload = json_value_from_bytes(snapshot.content)
        for link, digest, linked_size in artifact_references(root, snapshot.path, payload, deadline=deadline):
            admit(link, digest, linked_size)
    if not reader.unchanged():
        raise ValueError("native referenced Source changed during graph collection")
    remaining(deadline)
    return bindings
