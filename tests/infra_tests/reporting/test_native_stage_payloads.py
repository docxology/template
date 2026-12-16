"""Native stage payload checks use real confined files and compressed bytes."""

from __future__ import annotations

import hashlib
import json
import time
import zlib
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.bytecode_audit import MAX_CACHE_BYTES, canonical_code
from infrastructure.reporting.native_stage_payloads import STAGE_PAYLOAD_FILE, StagePayloadReader, StagePayloadWriter
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _binding(body: bytes) -> dict[str, Any]:
    return {"path": STAGE_PAYLOAD_FILE, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _identity(directory: Path) -> tuple[int, int]:
    info = directory.stat()
    return info.st_dev, info.st_ino


def test_stage_payload_frames_round_trip_under_one_parent_relative_artifact(tmp_path: Path) -> None:
    directory = tmp_path / "output/readiness/native/closure"
    directory.mkdir(parents=True)
    source = b"def score(x): return x * 2\n"
    payloads = [source, canonical_code(compile(source, "score.py", "exec")), b"", bytes(range(256)), source]
    deadline = time.monotonic() + 30
    writer = StagePayloadWriter(deadline=deadline)
    records = [writer.retain(raw) for raw in payloads]
    assert all("path" not in record for record in records)
    binding = writer.publish(directory, _identity(directory))
    target = directory / STAGE_PAYLOAD_FILE
    assert list(directory.iterdir()) == [target]
    body = target.read_bytes()
    assert binding == _binding(body)
    receipt = directory / "receipt.json"
    receipt.write_text(json.dumps({"payload_bundle": binding, "records": records}))
    snapshot = SnapshotReader(tmp_path)
    paths = artifact_graph_paths(tmp_path, receipt.relative_to(tmp_path).as_posix(), snapshot, deadline=deadline)
    assert paths == {
        receipt.relative_to(tmp_path).as_posix(): hashlib.sha256(receipt.read_bytes()).hexdigest(),
        target.relative_to(tmp_path).as_posix(): binding["sha256"],
    }
    reader = StagePayloadReader(body, binding, sum(map(len, payloads)), receipt.stat().st_size, deadline=deadline)
    assert [reader.read(record) for record in records] == payloads
    reader.finish()
    assert snapshot.unchanged()
    target.write_bytes(body[:-1] + bytes([body[-1] ^ 1]))
    assert not snapshot.unchanged()


@pytest.mark.parametrize("field", ["offset", "compressed_bytes", "bytes", "sha256", "path", "boolean"])
def test_stage_payload_boundaries_and_digests_are_exact(tmp_path: Path, field: str) -> None:
    deadline = time.monotonic() + 30
    writer = StagePayloadWriter(deadline=deadline)
    first = writer.retain(b"one")
    second = writer.retain(b"two")
    binding = writer.publish(tmp_path, _identity(tmp_path))
    reader = StagePayloadReader((tmp_path / STAGE_PAYLOAD_FILE).read_bytes(), binding, 6, 1, deadline=deadline)
    with pytest.raises(ValueError):
        reader.read(second)
    assert reader.read(first) == b"one"
    with pytest.raises(ValueError):
        reader.read(first)
    with pytest.raises(ValueError):
        reader.finish()
    broken = dict(second)
    if field == "sha256":
        broken[field] = "0" * 64
    elif field == "path":
        broken[field] = "payload-000000.bin"
    elif field == "boolean":
        broken["bytes"] = True
    else:
        broken[field] -= 1
    with pytest.raises(ValueError):
        reader.read(broken)


@pytest.mark.parametrize("damage", ["truncated", "corrupt", "trailing", "concatenated", "over-expansion"])
def test_stage_payload_refuses_invalid_frames_even_with_matching_file_hash(damage: str) -> None:
    raw = b"original"
    frame = zlib.compress(raw)
    body = {
        "truncated": frame[:-1],
        "corrupt": b"invalid",
        "trailing": frame + b"x",
        "concatenated": frame + frame,
        "over-expansion": zlib.compress(raw * 1024),
    }[damage]
    reader = StagePayloadReader(body, _binding(body), len(raw), 1, deadline=time.monotonic() + 10)
    with pytest.raises(ValueError, match="payload"):
        reader.read(
            {"offset": 0, "compressed_bytes": len(body), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        )


def test_stage_payload_holds_both_budgets_and_original_directory_and_clock(tmp_path: Path) -> None:
    raw = b"a" * 4096
    body = zlib.compress(raw)
    deadline = time.monotonic() + 30
    binding = _binding(body)
    for invalid in [
        dict(binding, path="../payload-stage.bin"),
        dict(binding, bytes=True),
        dict(binding, sha256="0" * 64),
    ]:
        with pytest.raises(ValueError):
            StagePayloadReader(body, invalid, len(raw), 1, deadline=deadline)
    for declared in (True, len(raw), 1):
        with pytest.raises(ValueError):
            StagePayloadReader(body, binding, declared, MAX_CACHE_BYTES - len(body) + 1, deadline=deadline)
    with pytest.raises(ValueError):
        StagePayloadReader(body, binding, len(raw), MAX_CACHE_BYTES - len(raw) + 1, deadline=deadline)
    with pytest.raises(TimeoutError):
        StagePayloadWriter(deadline=time.monotonic() - 1).retain(raw)
    with pytest.raises(TimeoutError):
        StagePayloadReader(body, binding, len(raw), 1, deadline=time.monotonic() - 1)
    writer = StagePayloadWriter(deadline=deadline)
    writer.retain(raw)
    directory = tmp_path / "held"
    directory.mkdir()
    observed = _identity(directory)
    directory.rename(tmp_path / "original")
    directory.mkdir()
    with pytest.raises((OSError, ValueError)):
        writer.publish(directory, observed)
    assert not list(directory.iterdir())


@pytest.mark.parametrize(
    "case", ["figure", "stability", "absent", "wrong-source", "no-runs", "duplicate", "oversized", "trailing-code"]
)
def test_code_joins_read_only_the_actual_stage_sdk_source_frame(tmp_path: Path, case: str) -> None:
    """Exercise the DATA walk with the actual two SDK files, without constructing execution authority."""
    from infrastructure.reporting.native_code_figure_lineage import CAPTURE
    from infrastructure.reporting.native_code_stability_domain import SDK_MODULE
    from infrastructure.reporting.native_stage_child_code_closure import _selected_sdk_row

    sdk = Path(__file__).resolve().parents[3] / "infrastructure"
    deadline = time.monotonic() + 30
    writer = StagePayloadWriter(deadline=deadline)
    raw_bytes = 0

    def retain(raw: bytes) -> dict[str, Any]:
        nonlocal raw_bytes
        raw_bytes += len(raw)
        return writer.retain(raw)

    rows = []
    data = {"raw_hook": retain((sdk / "core/bytecode_audit.py").read_bytes()), "implementation_bytes": retain(b"{}")}
    for module in (CAPTURE, SDK_MODULE):
        actual = sdk / module
        body = actual.read_bytes()
        source = retain(body)
        code = retain(canonical_code(compile(body, str(actual), "exec", dont_inherit=True)))
        rows.append({"source_path": str(actual), "source": source, "runs": [{"executed_code": code, "cache": None}]})
    data["executions"] = rows
    binding = writer.publish(tmp_path, _identity(tmp_path))
    reader = StagePayloadReader((tmp_path / STAGE_PAYLOAD_FILE).read_bytes(), binding, raw_bytes, 1, deadline=deadline)
    nominated = sdk / (SDK_MODULE if case == "stability" else CAPTURE)
    expected = nominated.read_bytes()
    if case == "absent":
        assert _selected_sdk_row(data, reader, str(sdk / "other.py"), expected, deadline=deadline) is None
    elif case in {"figure", "stability"}:
        assert (
            _selected_sdk_row(data, reader, str(nominated), expected, deadline=deadline)
            == rows[int(case == "stability")]
        )
    else:
        if case == "wrong-source":
            expected += b"\n"
        elif case == "no-runs":
            rows[0]["runs"] = []
        elif case == "duplicate":
            rows[1]["source_path"] = str(nominated)
        elif case == "oversized":
            rows[0]["source"]["bytes"] = 1024 * 1024 + 1
        else:
            rows[1]["runs"][0]["executed_code"]["sha256"] = "0" * 64
        with pytest.raises(ValueError):
            _selected_sdk_row(data, reader, str(nominated), expected, deadline=deadline)


def test_code_join_refuses_changed_stage_receipt_before_opening_payloads(tmp_path: Path) -> None:
    from infrastructure.reporting.native_code_figure_lineage import CAPTURE
    from infrastructure.reporting.native_stage_child_code_closure import stage_sdk_execution

    path = tmp_path / "output/readiness/native/closure/receipt.json"
    path.parent.mkdir(parents=True)
    path.write_text("{}")
    binding = {"path": path.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    path.write_text("{}\n")
    with pytest.raises(ValueError, match="binding"):
        stage_sdk_execution(SnapshotReader(tmp_path), binding, CAPTURE, b"", deadline=time.monotonic() + 10)
