"""Ordered, bounded Source, Code and cache records for native stages and their controls."""

from __future__ import annotations

import hashlib
import os
import stat
import zlib
from pathlib import Path
from typing import Any

from infrastructure.core.bytecode_audit import MAX_CACHE_BYTES, MAX_EXECUTIONS
from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined
from infrastructure.core.pipeline.fingerprint_files import anchored_parent, observation, open_directory
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

CONTROL_CLOSURE_SCHEMA = "template-native-control-execution-closure-zlib-v2"
STAGE_CLOSURE_SCHEMA = "template-native-stage-execution-closure-zlib-v1"
STAGE_PAYLOAD_FILE = "payload-stage.bin"
# Hook and implementation, then at most one Source, Code and cache per execution.
_MAX_RECORDS = 2 + 3 * MAX_EXECUTIONS
_ControlState = tuple[tuple[int, ...], tuple[int, ...]]


def _control_target(directory: Path, digest: object) -> Path:
    """Derive a sibling from the admitted control group and the exact body digest."""
    if (
        directory.name != "closure"
        or not directory.is_absolute()
        or ".." in directory.parts
        or not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise ValueError("native control requires its canonical closure and payload digest")
    return directory.parent.parent / f"control-payload-{digest}" / STAGE_PAYLOAD_FILE


def _shared_identity(descriptor: int) -> _ControlState:
    directory = os.fstat(descriptor)
    with open_directory(descriptor, ".") as view, os.scandir(view) as entries:
        first = next(entries, None)
        if first is None or first.name != STAGE_PAYLOAD_FILE or next(entries, None) is not None:
            raise ValueError("native control payload directory lacks its exact single member")
    file = os.stat(STAGE_PAYLOAD_FILE, dir_fd=descriptor, follow_symlinks=False)
    if (
        directory.st_uid != os.geteuid()
        or file.st_uid != directory.st_uid
        or not stat.S_ISREG(file.st_mode)
        or file.st_nlink != 1
    ):
        raise ValueError("native control payload must be one owned regular file")
    return observation(directory), observation(file)


def _control_bytes(
    directory: Path, identity: tuple[int, int], target: Path, *, create: bytearray | None = None
) -> tuple[bytes, _ControlState]:
    """Only the creator of a new digest directory may populate it. Never repair a stale slot."""
    leaf = directory.parent
    name = target.parent.name
    with anchored_parent(leaf) as group:
        if group is None or os.fstat(group).st_uid != os.geteuid():
            raise ValueError("native control group is absent or foreign")
        with open_directory(group, leaf.name) as owner, open_directory(owner, directory.name) as private:
            held = os.fstat(private)
            if (
                (held.st_dev, held.st_ino) != identity
                or held.st_uid != os.geteuid()
                or os.fstat(owner).st_uid != held.st_uid
            ):
                raise ValueError("native control closure changed after admission")
            with os.scandir(private) as entries:
                if next(entries, None) is not None:
                    raise ValueError("native control closure is no longer empty")
            created = False
            if create is not None:
                try:
                    os.mkdir(name, mode=0o700, dir_fd=group)
                except FileExistsError:
                    pass
                else:
                    created = True
            with open_directory(group, name) as shared:
                slot = os.fstat(shared)
                if slot.st_uid != os.geteuid():
                    raise ValueError("native control payload directory is foreign")
                if created and create is not None:
                    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                    fd = os.open(STAGE_PAYLOAD_FILE, flags, 0o600, dir_fd=shared)
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(create)
                        handle.flush()
                        os.fsync(fd)
                before = _shared_identity(shared)
                data = read_bytes_confined(
                    target.parent,
                    target,
                    max_bytes=MAX_CACHE_BYTES,
                    expected_root_identity=(slot.st_dev, slot.st_ino),
                )
                if _shared_identity(shared) != before:
                    raise ValueError("native control payload changed during retention")
                return data, before


class StagePayloadReader:
    """Consume each compressed frame exactly once in the original receipt order."""

    def __init__(self, body: bytes, binding: object, raw_bytes: object, receipt_bytes: int, *, deadline: float) -> None:
        remaining(deadline)
        if (
            type(receipt_bytes) is not int
            or receipt_bytes < 0
            or type(raw_bytes) is not int
            or not 0 < raw_bytes <= MAX_CACHE_BYTES - receipt_bytes
            or not 0 < len(body) <= MAX_CACHE_BYTES - receipt_bytes
            or not isinstance(binding, dict)
            or set(binding) != {"path", "sha256", "bytes"}
            or binding["path"] != STAGE_PAYLOAD_FILE
            or type(binding["bytes"]) is not int
            or binding["bytes"] != len(body)
            or binding["sha256"] != hashlib.sha256(body).hexdigest()
        ):
            raise ValueError("native stage payload bundle has invalid size, path or digest")
        self._body = body
        self._deadline = deadline
        self._offset = 0
        self._left = raw_bytes
        self._count = 0

    def read(self, record: object) -> bytes:
        """Verify the exact byte range and bound expansion before decompression."""
        remaining(self._deadline)
        if (
            self._count >= _MAX_RECORDS
            or not isinstance(record, dict)
            or set(record) != {"offset", "compressed_bytes", "bytes", "sha256"}
            or type(record["offset"]) is not int
            or record["offset"] != self._offset
            or type(record["compressed_bytes"]) is not int
            or not 0 < record["compressed_bytes"] <= len(self._body) - self._offset
            or type(record["bytes"]) is not int
            or not 0 <= record["bytes"] <= self._left
        ):
            raise ValueError("native stage payload has invalid offset or size")
        end = self._offset + record["compressed_bytes"]
        decoder = zlib.decompressobj()
        try:
            # Zero is an unlimited decompression request, even for empty sources.
            raw = decoder.decompress(memoryview(self._body)[self._offset : end], record["bytes"] + 1)
        except zlib.error as error:
            raise ValueError("native stage payload has invalid compressed data") from error
        if (
            len(raw) != record["bytes"]
            or not decoder.eof
            or decoder.unused_data
            or decoder.unconsumed_tail
            or hashlib.sha256(raw).hexdigest() != record["sha256"]
        ):
            raise ValueError("native stage payload frame, length or digest differs")
        remaining(self._deadline)
        self._count += 1
        self._offset = end
        self._left -= len(raw)
        return raw

    def finish(self) -> None:
        """Refuse missing frames, trailing bytes and an inflated logical census."""
        remaining(self._deadline)
        if self._offset != len(self._body) or self._left:
            raise ValueError("native stage payload census differs from the complete bundle")


class StagePayloadWriter:
    """Collect original worker bytes as independently delimited zlib streams."""

    def __init__(self, *, deadline: float) -> None:
        self._deadline = deadline
        self._body = bytearray()
        self._records: list[dict[str, Any]] = []
        self._raw_bytes = 0
        self._control_identity: tuple[Path, tuple[int, int], _ControlState] | None = None

    @property
    def stored_bytes(self) -> int:
        return len(self._body)

    def retain(self, raw: bytes) -> dict[str, Any]:
        remaining(self._deadline)
        if len(self._records) >= _MAX_RECORDS or len(raw) > MAX_CACHE_BYTES - self._raw_bytes:
            raise ValueError("native stage payload exceeds the original execution or byte limit")
        frame = zlib.compress(raw, level=1)
        if len(frame) > MAX_CACHE_BYTES - self.stored_bytes:
            raise ValueError("native stage payload exceeds the stored byte limit")
        record = {
            "offset": self.stored_bytes,
            "compressed_bytes": len(frame),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        self._body.extend(frame)
        self._raw_bytes += len(raw)
        self._records.append(record)
        return record

    def publish(self, directory: Path, identity: tuple[int, int]) -> dict[str, Any]:
        """Write into the held directory and recheck every frame before sealing the receipt."""
        remaining(self._deadline)
        target = directory / STAGE_PAYLOAD_FILE
        binding = {
            "path": STAGE_PAYLOAD_FILE,
            "sha256": hashlib.sha256(self._body).hexdigest(),
            "bytes": self.stored_bytes,
        }
        atomic_write_bytes_confined(directory, target, bytes(self._body), mode=0o600, expected_root_identity=identity)
        held = read_bytes_confined(directory, target, max_bytes=MAX_CACHE_BYTES, expected_root_identity=identity)
        self._verify_frames(held, binding)
        return binding

    def publish_control(self, root: Path, directory: Path, identity: tuple[int, int]) -> dict[str, Any]:
        """Bind this child's own frames to one immutable body in its control group."""
        remaining(self._deadline)
        digest = hashlib.sha256(self._body).hexdigest()
        target = _control_target(directory, digest)
        if self._control_identity is not None or not directory.parent.parent.is_relative_to(root):
            raise ValueError("native control publication requires its original root and a fresh writer")
        held, observed = _control_bytes(directory, identity, target, create=self._body)
        if held != self._body:
            raise ValueError("existing native control payload differs from this child's bytes")
        binding = {"path": target.relative_to(root).as_posix(), "sha256": digest, "bytes": self.stored_bytes}
        self._verify_frames(held, dict(binding, path=STAGE_PAYLOAD_FILE))
        self._control_identity = directory, identity, observed
        return binding

    def verify_control(self, directory: Path, identity: tuple[int, int]) -> None:
        """Reopen the same exact bytes after the closing SDK and implementation checks."""
        remaining(self._deadline)
        target = _control_target(directory, hashlib.sha256(self._body).hexdigest())
        held, observed = _control_bytes(directory, identity, target)
        if (directory, identity, observed) != self._control_identity or held != self._body:
            raise ValueError("native control payload changed before sealing")
        remaining(self._deadline)

    def _verify_frames(self, held: bytes, binding: dict[str, Any]) -> None:
        reader = StagePayloadReader(held, binding, self._raw_bytes, 0, deadline=self._deadline)
        for record in self._records:
            reader.read(record)
        reader.finish()


def _open_control_payload(
    selected: ArtifactSnapshot, binding: object, reader: SnapshotReader
) -> tuple[ArtifactSnapshot, dict[str, Any]]:
    """Resolve under this fresh reader, even if a sibling already observed this digest."""
    if not isinstance(binding, dict):
        raise ValueError("native control has no payload binding")
    target = _control_target(selected.path.parent, binding.get("sha256"))
    label = target.relative_to(reader.root).as_posix()
    if binding.get("path") != label or not target.parent.parent.is_relative_to(reader.root):
        raise ValueError("native control payload belongs to another group or path")
    current = SnapshotReader(reader.root)
    receipt = current.read(selected.relative)
    body = current.read(label)
    if receipt != selected or body.path != target or target.lstat().st_nlink != 1:
        raise ValueError("native control payload or receipt changed or aliases another file")
    current.hold_exact_directory(receipt)
    current.hold_exact_directory(body)
    reader.retain_child_snapshots(current)
    return reader.read(label), dict(binding, path=STAGE_PAYLOAD_FILE)


def open_child_payloads(
    selected: ArtifactSnapshot, raw: dict[str, Any], reader: SnapshotReader, *, deadline: float, expected_schema: str
) -> tuple[StagePayloadReader, ArtifactSnapshot]:
    """The trusted caller fixes the receipt schema and the one permissible body location."""
    if expected_schema not in (STAGE_CLOSURE_SCHEMA, CONTROL_CLOSURE_SCHEMA):
        raise ValueError("native child payloads require a fixed stage or control schema")
    if (
        set(raw)
        != {
            "schema_version",
            "status",
            "worker_outcome",
            "native_os_exit_authority",
            "selected_sdk_package_root",
            "original_operation_deadline",
            "hook_sha256",
            "implementation_input",
            "executions",
            "errors",
            "prefix",
            "source_roots",
            "runtime",
            "raw_hook",
            "implementation_bytes",
            "payload_bundle",
            "retained_payload_bytes",
        }
        or raw.get("schema_version") != expected_schema
        or raw.get("status") != "pass"
        or raw.get("errors") != []
        or not isinstance(raw.get("source_roots"), list)
        or not raw["source_roots"]
        or not isinstance(raw["source_roots"][0], str)
        or raw["source_roots"][0] != raw.get("selected_sdk_package_root")
        or raw.get("native_os_exit_authority") != "original external process guardian only"
        or selected.path.name != "receipt.json"
        or not isinstance(raw.get("executions"), list)
        or len(raw["executions"]) > MAX_EXECUTIONS
    ):
        raise ValueError("native child lacks its exact complete Source/Code/preimport closure")
    remaining(deadline)
    binding = raw.get("payload_bundle")
    if expected_schema == CONTROL_CLOSURE_SCHEMA:
        body, binding = _open_control_payload(selected, binding, reader)
    else:
        body = reader.read((selected.path.parent / STAGE_PAYLOAD_FILE).relative_to(reader.root).as_posix())
        reader.hold_exact_directory(selected, body)
    bundle = StagePayloadReader(
        body.content,
        binding,
        raw.get("retained_payload_bytes"),
        len(selected.content),
        deadline=deadline,
    )
    return bundle, body
