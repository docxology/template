"""Code prefix comparison on held writer bytes. These inputs confer no native run authority."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from infrastructure.reporting.native_code_metadata_domains import OBSERVATION, PROJECT, SOURCE, VARIABLES
from infrastructure.reporting.native_execution_lineage import _code_clock_prefix, _read_semantics
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

REPO = Path(__file__).resolve().parents[3]
CONFIG = "manuscript/config.yaml"
Row = dict[str, Any]


def _prefix(config: ArtifactSnapshot, observation: ArtifactSnapshot) -> tuple[list[Row], Row, ArtifactSnapshot, Row]:
    """Keep an ordinary input and the metadata read immediately before the variables write."""
    reads = [
        {
            "ordinal": ordinal,
            "path": item.relative.removeprefix(PROJECT + "/"),
            "sha256": item.sha256,
            "bytes": len(item.content),
            "consumer": {"source": SOURCE, "function": function},
            "origin": origin,
        }
        for ordinal, item, function, origin in (
            (1, config, "_compute_config_hash", "original-incoming-body"),
            (2, observation, "generate_variables", "actual-completed-Source-write:1"),
        )
    ]
    write = {"ordinal": 2, "prior_read_count": 2, "read_semantics": _read_semantics(reads)}
    chain = {
        "observation_completed_write": {"ordinal": 1},
        "observation_returned_read": dict(reads[1]),
        "variables_completed_write": {"ordinal": 2, "prior_registered_read_count": 2},
    }
    return reads, write, observation, chain


def _changed(root: Path, relative: str, body: bytes) -> ArtifactSnapshot:
    path = root / PROJECT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return SnapshotReader(root).read(PROJECT + "/" + relative)


def _metadata(root: Path, captured: Row) -> ArtifactSnapshot:
    return _changed(root, OBSERVATION, json.dumps(captured, sort_keys=True, separators=(",", ":")).encode())


def test_only_clock_endpoints_compare_equal_across_different_read_lengths(tmp_path: Path) -> None:
    reader = SnapshotReader(REPO)
    config = reader.read(PROJECT + "/" + CONFIG)
    observation = reader.read(PROJECT + "/" + OBSERVATION)
    first = _prefix(config, observation)
    captured = observation.json_object()
    captured["timestamp"].update(before_utc="2026-02-01T00:00:00.125+00:00", after_utc="2026-02-01T00:00:00.250+00:00")
    second = _prefix(config, _metadata(tmp_path, captured))
    assert first[0][1]["bytes"] != second[0][1]["bytes"]
    assert first[1]["read_semantics"] != second[1]["read_semantics"]
    untouched = deepcopy((first, second))
    assert _code_clock_prefix(*first) == _code_clock_prefix(*second)
    assert (first, second) == untouched


def test_clock_comparison_preserves_epoch_result_runtime_and_other_reads(tmp_path: Path) -> None:
    reader = SnapshotReader(REPO)
    config = reader.read(PROJECT + "/" + CONFIG)
    observation = reader.read(PROJECT + "/" + OBSERVATION)
    expected = _code_clock_prefix(*_prefix(config, observation))
    for group, key, replacement in (
        ("timestamp", "source_date_epoch", "0"),
        ("timestamp", "returned_utc", "1970-01-01T00:00:00Z"),
        ("runtime", "machine", "different-machine"),
    ):
        captured = observation.json_object()
        captured[group][key] = replacement
        assert _code_clock_prefix(*_prefix(config, _metadata(tmp_path, captured))) != expected
    changed = _changed(tmp_path, CONFIG, config.content + b"\n")
    assert _code_clock_prefix(*_prefix(changed, observation)) != expected


def test_clock_projection_refuses_stale_reordered_or_unbound_reads() -> None:
    reader = SnapshotReader(REPO)
    config = reader.read(PROJECT + "/" + CONFIG)
    observation = reader.read(PROJECT + "/" + OBSERVATION)
    reads, write, _, chain = _prefix(config, observation)
    for rows, record, body in (
        (reads, {**write, "read_semantics": "0" * 64}, observation),
        (reads, {**write, "prior_read_count": 1}, observation),
        (reads[::-1], write, observation),
        (reads, write, reader.read(PROJECT + "/" + VARIABLES)),
    ):
        with pytest.raises(ValueError, match="authenticated metadata"):
            _code_clock_prefix(rows, record, body, chain)
    reads[1]["origin"] = "original-incoming-body"
    write["read_semantics"] = _read_semantics(reads)
    chain["observation_returned_read"] = dict(reads[1])
    with pytest.raises(ValueError, match="authenticated metadata"):
        _code_clock_prefix(reads, write, observation, chain)
