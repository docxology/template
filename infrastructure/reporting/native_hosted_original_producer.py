"""Deterministic bounded transport of genuinely supervised native originals.

A live Source producer hands off its completed originals before Current
readback. Shards contain exact retained bytes; transport DATA grants no runtime,
native, Code, original-process or publication acceptance on its own.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.core.implementation_custody import source_file_bytes
from infrastructure.project.public_acceptance_evidence import evidence_directory
from infrastructure.project.public_hosted_origin import MAX_ARCHIVE, _context
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_cell_selection import native_transport_scopes, validate_native_transport_receipt
from infrastructure.reporting.native_format_joint_source import (
    NativeOriginalLaunch,
    NativeReaderOperation,
    validate_original_joint_launch,
    validate_retained_sdk_closure,
)
from infrastructure.reporting.native_full_worker_pdfium import NativePDFiumProvider
from infrastructure.reporting.native_hosted_bindings import changed_native_outputs, native_hosted_bindings
from infrastructure.reporting.native_hosted_transport_archive import (
    MAX_CHUNK,
    MAX_MEMBERS,
    MAX_NATIVE_MEMBER,
    MAX_SHARD,
    MAX_SHARDS,
    MAX_TOTAL,
    SCHEMA,
    _file_identity,
    encode_transport_zip as _zip,
)
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.native_hosted_handoff import NativeHostedHandoff, _require_launch_clocks
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@dataclass(frozen=True)
class NativeHostedTransportRequest:
    """Explicit hosted producer destination/run nomination, never authority."""

    directory: Path
    repository: str
    run_id: int


def pack_native_hosted_originals(
    source: NativeSourceContext,
    originals: Mapping[str, NativeOriginalLaunch],
    request: NativeHostedTransportRequest,
    *,
    deadline: float,
    receipt_binding: Mapping[str, str],
    handoff: NativeHostedHandoff,
    held_bindings: Mapping[str, Mapping[str, tuple[str, int]]],
) -> dict[str, Any]:
    """Freeze the supervised originals after Current closed and the receipt passed.

    The supplied originals must have completed genuine supervision and exact
    Source/Code closure. No receipt-decoding or arbitrary path census can mint
    this producer boundary. Logical files retain the existing64MiB ceiling;
    separate Source-owned whole-target bounds govern exact sharding/census.
    """
    remaining(deadline)
    if not isinstance(handoff, NativeHostedHandoff) or not isinstance(request, NativeHostedTransportRequest):
        raise ValueError("native transport requires the genuine Original handoff and its request")
    root = source.bindings.current_root
    root_reader = SnapshotReader(root)
    # Use the very same objects throughout the pack, even for a mutable caller map.
    originals = dict(originals)
    native_receipt = handoff.claim(source, originals, request, deadline, root_reader, receipt_binding)
    repository, run_id = request.repository, request.run_id
    _context(repository, run_id, source.reference.commit)
    selected = native_transport_scopes(tuple(originals))
    if tuple(held_bindings) != selected:
        raise ValueError("native transport requires the complete validated reader selection")
    directory = evidence_directory(root, request.directory, fresh=True)
    directory.mkdir(parents=True, mode=0o700)
    cells: dict[str, Path] = {}
    deliverables: dict[str, tuple[str, int]] = {}
    wheels: dict[str, tuple[str, int]] = {}
    wheel_rows: dict[str, dict[str, Any]] = {}
    original_rows: dict[str, dict[str, Any]] = {}
    physical: dict[str, tuple[int, ...]] = {}
    packed_digests: dict[str, str] = {}
    files: list[dict[str, Any]] = []
    shards: list[dict[str, Any]] = []
    chunks: dict[str, bytes] = {}
    all_chunk_digests: set[str] = set()
    chunk_bytes = total = 0

    held_receipt = SnapshotReader(root).read(native_receipt.relative)
    receipt_data = held_receipt.json_object()
    if held_receipt.content != native_receipt.content or held_receipt.sha256 != native_receipt.sha256:
        raise ValueError("native transport requires its unchanged genuinely held native receipt")
    validate_native_transport_receipt(selected, receipt_data)
    if receipt_data["native_formats"].get("run_id") != source.bindings.run_id:
        raise ValueError("native transport Original receipt belongs to a different supervised run")

    for scope, original in originals.items():
        remaining(deadline)
        if (
            not isinstance(original, NativeOriginalLaunch)
            or original.scope != scope
            or not isinstance(original.pdfium_provider, NativePDFiumProvider)
            or original.pdfium_provider.source is not source
        ):
            raise ValueError("native target cannot be packed from decoded or unrelated original launch data")
        _require_launch_clocks(
            deadline, original.original_deadline, original.pdfium_provider.deadline, original.observed_completion
        )
        reader = SnapshotReader(root)
        specification = reader.read(original.specification_relative)
        process = reader.read(original.process_relative)
        closure = reader.read(original.closure_relative)
        native = reader.read(original.native_execution_relative)
        if native.sha256 != original.native_execution_sha256:
            raise ValueError("native producer original observation differs from genuine held completion")
        operation = NativeReaderOperation(source, deadline, {scope: original}, {scope: original.pdfium_provider})
        reader.bind_native_operation(operation)
        _, descriptor = validate_original_joint_launch(
            specification.json_object(), specification, process, closure, reader, operation
        )
        validate_retained_sdk_closure(closure, specification.json_object(), descriptor, reader, operation)
        observed = held_bindings.get(scope, {})
        if any(
            observed.get(held.relative) != (held.sha256, len(held.content))
            for held in (specification, process, closure, native)
        ):
            raise ValueError("native launch differs from its conformance reader snapshots")
        cells[scope] = specification.path.parent
        reference = source.reference
        published = {
            label: reference.reader.snapshots[reference.root / label].sha256
            for label, kind, _ in reference.records
            if kind == "deliverable" and label.startswith(f"projects/{scope}/output/")
        }
        deliverables.update(
            changed_native_outputs(
                reader, scope, published, native.json_object()["deliverables_identity_after"], deadline=deadline
            )
        )
        for row in fields(original):
            if row.name == "pdfium_provider":
                continue
            value = getattr(original, row.name)
            original_rows.setdefault(scope, {})[row.name] = list(value) if isinstance(value, tuple) else value
        wheel = original.pdfium_provider
        wheel.verify_current(deadline=deadline)
        body = source_file_bytes(wheel.selection.wheel)
        digest = hashlib.sha256(body).hexdigest()
        inputs = wheel.held_inputs()
        if digest != inputs["wheel"]["sha256"] or len(body) != inputs["wheel"]["bytes"] or len(body) > MAX_ARCHIVE:
            raise ValueError("native retained original PDFium wheel changed or exceeds unchanged per-file bound")
        target = directory / "original-wheels" / (digest + ".whl")
        if not target.exists():
            atomic_write_bytes_confined(root, target, body, mode=0o600)
        label = target.relative_to(root).as_posix()
        # Wheel is a direct Source-owned addition; it is outside the recursive
        # original cell and can only be nominated by the held actual provider.
        wheels[label] = digest, len(body)
        wheel_rows[scope] = {"filename": wheel.selection.wheel.name, "artifact": {"path": label, "sha256": digest}}
        if not reader.unchanged():
            raise ValueError("native genuine original closing Source/Code bytes changed before packing")

    bindings = native_hosted_bindings(
        root,
        directory,
        cells=cells,
        held_bindings=held_bindings,
        deliverables=deliverables,
        receipt=held_receipt,
        deadline=deadline,
    )
    bindings.update(wheels)
    if len(bindings) > MAX_MEMBERS:
        raise ValueError("native target exceeds its Source-owned file census")

    def flush() -> None:
        nonlocal chunk_bytes
        remaining(deadline)
        if not chunks:
            return
        if len(shards) >= MAX_SHARDS:
            raise ValueError("native target exceeds its Source-declared bounded shard census")
        body = _zip(chunks)
        if len(body) > MAX_ARCHIVE:
            raise ValueError("native shard archive exceeds the existing64MiB boundary")
        filename = f"native-shard-{len(shards):04d}.zip"
        target = directory / f"shard-{len(shards):04d}" / filename
        atomic_write_bytes_confined(root, target, body, mode=0o600)
        shards.append(
            {
                "filename": filename,
                "sha256": hashlib.sha256(body).hexdigest(),
                "members": [
                    {"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                    for name, data in sorted(chunks.items())
                ],
            }
        )
        chunks.clear()
        chunk_bytes = 0

    for label, (expected, size) in sorted(bindings.items()):
        remaining(deadline)
        reader = SnapshotReader(root)
        snapshot = reader.read(label)
        if (expected is not None and snapshot.sha256 != expected) or (
            size is not None and len(snapshot.content) != size
        ):
            raise ValueError("native original graph member changed before deterministic shard construction")
        total += len(snapshot.content)
        if len(snapshot.content) > MAX_NATIVE_MEMBER or total > MAX_TOTAL:
            raise ValueError("native target exceeds Source logical-file or whole-target byte bounds")
        physical[label] = _file_identity(snapshot.path)
        packed_digests[label] = snapshot.sha256
        file_chunks: list[str] = []
        for offset in range(0, len(snapshot.content), MAX_CHUNK):
            block = snapshot.content[offset : offset + MAX_CHUNK]
            digest = hashlib.sha256(block).hexdigest()
            file_chunks.append(digest)
            if digest in all_chunk_digests:
                continue
            if chunk_bytes + len(block) > MAX_SHARD:
                flush()
            chunks["chunks/" + digest] = block
            all_chunk_digests.add(digest)
            chunk_bytes += len(block)
        files.append({"path": label, "sha256": snapshot.sha256, "bytes": len(snapshot.content), "chunks": file_chunks})
        if not reader.unchanged():
            raise ValueError("native original graph member changed during shard construction")
    flush()
    index = {
        "schema_version": SCHEMA,
        "repository": repository,
        "hosted_run_id": run_id,
        "source_commit": source.reference.commit,
        "source_identity": source.reference.source_identity,
        "scopes": list(selected),
        "originals": original_rows,
        "pdfium_wheels": wheel_rows,
        "shards": shards,
        "files": files,
        "native_receipt": {"path": native_receipt.relative, "sha256": native_receipt.sha256},
    }
    encoded = (json.dumps(index, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    if len(encoded) > MAX_ARCHIVE:
        raise ValueError("native exact index exceeds the existing64MiB artifact boundary")
    for label, identity in physical.items():
        reader = SnapshotReader(root)
        snapshot = reader.read(label)
        if (
            _file_identity(snapshot.path) != identity
            or snapshot.sha256 != packed_digests[label]
            or not reader.unchanged()
        ):
            raise ValueError("native original graph changed before final Source-owned transport closure")
    handoff.verify_closed(root_reader)
    destination = directory / "index" / "native-index.json"
    atomic_write_bytes_confined(root, destination, encoded, mode=0o600)
    binding = {"path": destination.relative_to(root).as_posix(), "sha256": hashlib.sha256(encoded).hexdigest()}
    remaining(deadline)
    return {
        "index": binding,
        "shard_count": len(shards),
        "file_count": len(files),
        "bytes": total,
        "directory": directory.relative_to(root).as_posix(),
    }
