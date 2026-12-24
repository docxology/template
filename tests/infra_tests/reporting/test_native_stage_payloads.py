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
from infrastructure.reporting.native_stage_payloads import (
    CONTROL_CLOSURE_SCHEMA,
    STAGE_PAYLOAD_FILE,
    StagePayloadReader,
    StagePayloadWriter,
    open_child_payloads,
)
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _binding(body: bytes) -> dict[str, Any]:
    return {"path": STAGE_PAYLOAD_FILE, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _identity(directory: Path) -> tuple[int, int]:
    info = directory.stat()
    return info.st_dev, info.st_ino


def _control_data(root: Path, group: Path, name: str, deadline: float) -> tuple[Path, dict[str, Any]]:
    """Exercise the storage DATA boundary using real SDK bytes. No OS authority is supplied."""
    directory = group / name / "closure"
    directory.mkdir(parents=True)
    sdk = Path(__file__).resolve().parents[3] / "infrastructure"
    hook = (sdk / "core/bytecode_audit.py").read_bytes()
    implementation = (sdk / "reporting/native_stage_payloads.py").read_bytes()
    writer = StagePayloadWriter(deadline=deadline)
    raw: dict[str, Any] = {
        "schema_version": CONTROL_CLOSURE_SCHEMA,
        "status": "pass",
        "worker_outcome": {},
        "native_os_exit_authority": "original external process guardian only",
        "selected_sdk_package_root": str(sdk),
        "original_operation_deadline": deadline,
        "hook_sha256": hashlib.sha256(hook).hexdigest(),
        "implementation_input": {},
        "executions": [],
        "errors": [],
        "prefix": name,
        "source_roots": [str(sdk)],
        "runtime": {},
        "raw_hook": writer.retain(hook),
        "implementation_bytes": writer.retain(implementation),
        "retained_payload_bytes": len(hook) + len(implementation),
    }
    identity = _identity(directory)
    raw["payload_bundle"] = writer.publish_control(root, directory, identity)
    writer.verify_control(directory, identity)
    receipt = directory / "receipt.json"
    receipt.write_text(json.dumps(raw))
    return receipt, raw


def test_control_payloads_share_exact_bytes_across_separate_receipts(tmp_path: Path) -> None:
    from infrastructure.reporting.native_hosted_bindings import held_native_bindings, native_hosted_bindings

    root = tmp_path.resolve()
    scope = "templates/template_newspaper"
    group = root / "output/readiness/native" / scope
    deadline = time.monotonic() + 30
    first, original = _control_data(root, group, "pdf-control-0", deadline)
    binding = original["payload_bundle"]
    target = root / binding["path"]
    assert target == group / ("control-payload-" + binding["sha256"]) / STAGE_PAYLOAD_FILE
    before = target.stat()
    second, mutant = _control_data(root, group, "pdf-control-1", deadline)
    after = target.stat()
    assert before.st_ino == after.st_ino and before.st_ctime_ns == after.st_ctime_ns
    assert binding == mutant["payload_bundle"] and first.read_bytes() != second.read_bytes()
    assert list(group.rglob(STAGE_PAYLOAD_FILE)) == [target]
    reader = SnapshotReader(root)
    for path in (first, second):
        assert list(path.parent.iterdir()) == [path]
        receipt = reader.read(path.relative_to(root).as_posix())
        raw = receipt.json_object()
        bundle, body = open_child_payloads(
            receipt, raw, reader, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA
        )
        assert body.path == target and body.sha256 == binding["sha256"]
        with pytest.raises(ValueError, match="offset"):
            bundle.read(raw["implementation_bytes"])
        assert hashlib.sha256(bundle.read(raw["raw_hook"])).hexdigest() == raw["hook_sha256"]
        assert (
            bundle.read(raw["implementation_bytes"])
            == (Path(raw["selected_sdk_package_root"]) / "reporting/native_stage_payloads.py").read_bytes()
        )
        bundle.finish()
        for strict in (False, True):
            assert artifact_graph_paths(
                root, receipt.relative, SnapshotReader(root), deadline=deadline, strict_bindings=strict
            ) == {receipt.relative: receipt.sha256, body.relative: body.sha256}
    held = held_native_bindings(reader, deadline=deadline)
    census = native_hosted_bindings(
        root,
        root / "output/readiness/native-transport",
        cells={scope: group},
        held_bindings={scope: held},
        deliverables={},
        receipt=reader.read(first.relative_to(root).as_posix()),
        deadline=deadline,
    )
    assert len(census) == 3 and census == held
    duplicate = target.with_name("same-bytes")
    duplicate.write_bytes(target.read_bytes())
    duplicate.replace(target)
    assert not reader.unchanged()
    with pytest.raises(ValueError, match="disagree"):
        open_child_payloads(receipt, raw, reader, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA)

    # A late, byte-identical replacement cannot be sealed by a pending producer either.
    private = group / "pending" / "closure"
    private.mkdir(parents=True)
    writer = StagePayloadWriter(deadline=deadline)
    writer.retain(b"pending SDK bytes")
    identity = _identity(private)
    pending = root / writer.publish_control(root, private, identity)["path"]
    with pytest.raises(ValueError, match="fresh writer"):
        writer.publish_control(root, private, identity)
    copy = pending.with_name("copy")
    copy.write_bytes(pending.read_bytes())
    copy.replace(pending)
    with pytest.raises(ValueError, match="before sealing"):
        writer.verify_control(private, identity)


def test_control_payloads_refuse_substitution_and_foreign_coordinates(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    group = root / "output/readiness/native/templates/template_newspaper"
    deadline = time.monotonic() + 30
    path, raw = _control_data(root, group, "pdf-control-0", deadline)
    binding = raw["payload_bundle"]
    target = root / binding["path"]
    payload = target.read_bytes()

    def reopen(data: dict[str, Any]) -> None:
        reader = SnapshotReader(root)
        held = reader.read(path.relative_to(root).as_posix())
        open_child_payloads(held, data, reader, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA)

    _, foreign = _control_data(root, group.with_name("template_template"), "pdf-control-0", deadline)
    for wrong in [STAGE_PAYLOAD_FILE, foreign["payload_bundle"]["path"], "../" + binding["path"], str(target)]:
        with pytest.raises(ValueError, match="another group"):
            reopen(dict(raw, payload_bundle=dict(binding, path=wrong)))
    with pytest.raises(ValueError, match="canonical"):
        reopen(dict(raw, payload_bundle=dict(binding, sha256="../" + binding["sha256"])))
    with pytest.raises(ValueError, match="size"):
        reopen(dict(raw, retained_payload_bytes=MAX_CACHE_BYTES))
    for extra in (path.parent / STAGE_PAYLOAD_FILE, target.with_name("extra.bin")):
        extra.write_bytes(payload)
        with pytest.raises(ValueError, match="unexpected"):
            reopen(raw)
        extra.unlink()
    target.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="differs"):
        _control_data(root, group, "pdf-control-1", deadline)
    assert target.read_bytes() == b"corrupt"
    with pytest.raises(ValueError, match="size"):
        reopen(raw)
    target.unlink()
    with pytest.raises(ValueError, match="single member"):
        _control_data(root, group, "pdf-control-2", deadline)
    with pytest.raises(FileNotFoundError):
        reopen(raw)
    original = group / "foreign.bin"
    original.write_bytes(payload)
    target.symlink_to(original)
    with pytest.raises(ValueError, match="symlink"):
        reopen(raw)
    with pytest.raises(ValueError, match="regular file"):
        _control_data(root, group, "pdf-control-3", deadline)
    target.unlink()
    target.hardlink_to(original)
    with pytest.raises(ValueError, match="aliases"):
        reopen(raw)
    target.unlink()
    original.rename(target)
    reopen(raw)
    slot = target.parent
    moved = slot.with_name("moved")
    slot.rename(moved)
    slot.symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        reopen(raw)
    with pytest.raises(ValueError, match="symlink"):
        _control_data(root, group, "pdf-control-4", deadline)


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

    rows: list[dict[str, Any]] = []
    data: dict[str, Any] = {
        "raw_hook": retain((sdk / "core/bytecode_audit.py").read_bytes()),
        "implementation_bytes": retain(b"{}"),
    }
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
