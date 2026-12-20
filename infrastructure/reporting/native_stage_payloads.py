"""Ordered, bounded Source, Code and cache records for native stages and their controls."""

from __future__ import annotations

import hashlib
import zlib
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.bytecode_audit import MAX_CACHE_BYTES, MAX_EXECUTIONS
from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined
from infrastructure.project.public_reference_git import remaining

if TYPE_CHECKING:
    from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

CONTROL_CLOSURE_SCHEMA = "template-native-control-execution-closure-zlib-v1"
STAGE_CLOSURE_SCHEMA = "template-native-stage-execution-closure-zlib-v1"
STAGE_PAYLOAD_FILE = "payload-stage.bin"
# Hook and implementation, then at most one Source, Code and cache per execution.
_MAX_RECORDS = 2 + 3 * MAX_EXECUTIONS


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
        reader = StagePayloadReader(held, binding, self._raw_bytes, 0, deadline=self._deadline)
        for record in self._records:
            reader.read(record)
        reader.finish()
        return binding


def open_child_payloads(
    selected: ArtifactSnapshot, raw: dict[str, Any], reader: SnapshotReader, *, deadline: float, expected_schema: str
) -> tuple[StagePayloadReader, ArtifactSnapshot]:
    """The trusted caller fixes the receipt schema. Retain exactly the receipt and its single sibling."""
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
    body = reader.read((selected.path.parent / STAGE_PAYLOAD_FILE).relative_to(reader.root).as_posix())
    reader.hold_exact_directory(selected, body)
    bundle = StagePayloadReader(
        body.content,
        raw.get("payload_bundle"),
        raw.get("retained_payload_bytes"),
        len(selected.content),
        deadline=deadline,
    )
    return bundle, body
