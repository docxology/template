"""Serialized DATA cannot manufacture genuine original native/analysis authority."""

from pathlib import Path

import pytest

from infrastructure.reporting.native_analysis_boundary_replay import replay_native_analysis_boundary_graph
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def test_serialized_process_and_boundary_digests_cannot_create_original_custody(tmp_path: Path) -> None:
    path = tmp_path / "output/readiness/native.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        '{"scope":"templates/template_code_project","status":"pass",'
        '"analysis_data_graph":{"pid":123,"original_exit_code":0,"fulfilled":true}}'
    )
    reader = SnapshotReader(tmp_path)
    with pytest.raises(ProjectionSourceUnsupported, match="externally admitted"):
        replay_native_analysis_boundary_graph(
            "templates/template_code_project",
            reader.read("output/readiness/native.json"),
            reader,
        )


def test_stage_batch_matches_exact_packets_in_requested_order(tmp_path: Path) -> None:
    from infrastructure.reporting.native_analysis_stage_replay import _packet_order

    reader = SnapshotReader(tmp_path)
    directory = tmp_path / "output/readiness"
    directory.mkdir(parents=True)
    packets = []
    for name in ("controller", "hydration", "analysis"):
        path = directory / f"{name}.json"
        path.write_text('{"stage":"' + name + '"}')
        item = reader.read(path.relative_to(tmp_path).as_posix())
        packets.append({"path": item.relative, "sha256": item.sha256})
    controller, hydration, analysis = packets
    assert _packet_order([analysis, hydration], packets) == (2, 1)
    assert _packet_order([], []) == ()
    for invalid in (
        [analysis, analysis],
        [{**analysis, "sha256": hydration["sha256"]}],
        [{**analysis, "path": "missing.json"}],
        [{**analysis, "path": "../untrusted.json"}],
    ):
        with pytest.raises(ValueError):
            _packet_order(invalid, packets)
    with pytest.raises(ValueError):
        _packet_order([controller], [controller, controller])


def test_stage_batch_refuses_serialized_owner_before_traversal(tmp_path: Path) -> None:
    import time

    from infrastructure.reporting.native_analysis_stage_replay import _authenticate_analysis_leaves

    reader = SnapshotReader(tmp_path)
    with pytest.raises(ValueError, match="genuine fixed Original/current stage-chain reader"):
        _authenticate_analysis_leaves(
            None,  # type: ignore[arg-type]
            "templates/template_code_project",
            (),
            reader,
            {"status": "pass"},  # type: ignore[arg-type]
            deadline=time.monotonic() + 30,
        )
    assert not reader.snapshots


def test_leaf_nominations_require_unchanged_snapshots_from_this_reader(tmp_path: Path) -> None:
    import json
    import time

    from infrastructure.reporting.native_analysis_stage_replay import _held_nominations

    reader = SnapshotReader(tmp_path)
    directory = tmp_path / "output/readiness"
    directory.mkdir(parents=True)
    deadline = time.monotonic() + 30
    nominations = []
    leaves = []
    for role, digit in (("analysis", "a"), ("hydration", "b")):
        binding = {"path": f"output/readiness/{role}-packet.json", "sha256": digit * 64}
        path = directory / f"{role}.json"
        path.write_text(json.dumps({"worker": {"native_stage_child": binding}}))
        nominations.append(binding)
        leaves.append(reader.read(path.relative_to(tmp_path).as_posix()))
    assert _held_nominations(tuple(leaves), reader, deadline) == nominations
    with pytest.raises(ValueError, match="held snapshot"):
        _held_nominations(tuple(leaves), SnapshotReader(tmp_path), deadline)
    path = leaves[0].path
    path.write_bytes(path.read_bytes().replace(b"a" * 64, b"c" * 64))
    with pytest.raises(ValueError, match="changed"):
        _held_nominations(tuple(leaves), reader, deadline)
