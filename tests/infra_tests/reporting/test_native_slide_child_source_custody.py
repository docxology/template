"""Untrusted actual receipt bytes cannot authorize native slide child tools."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from infrastructure.reporting.native_fixture_control import (
    _check_observation,
    _child_deadline,
    _control_leaf,
    _producer_role,
    _roster,
)
from infrastructure.reporting.native_print_child_custody import SlideControlReaderOperation
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.native_slide_control_adapter import (
    replay_slide_source_controls,
    supervise_slide_source_controls,
)
from infrastructure.reporting.native_slide_controls import SLIDE_CONTROL_CODES
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def test_slide_supervisor_refuses_before_launch_without_its_live_source_owner(tmp_path: Path) -> None:
    directory = tmp_path / "output/readiness/controls"
    with pytest.raises(ValueError, match="actual live Source/tool owner"):
        supervise_slide_source_controls(
            tmp_path,
            directory,
            scope="templates/template_code_project",
            interpreter=Path(sys.executable),
            env={},
            deadline=time.monotonic() + 10,
            run_id="untrusted-slide-data",
        )
    role, roster = _producer_role("slide_source")
    assert role.schema == SlideControlReaderOperation.schema
    assert roster is SLIDE_CONTROL_CODES
    assert _control_leaf("slide_source", 1, "changed-sign-number") == "slide-source-control-1"
    with pytest.raises(ValueError, match="unknown native fixture roster"):
        _roster("slide_source")
    # A child with multiple native tool phases shares the remaining outer clock.
    start = time.monotonic()
    assert _child_deadline(start + 61) == start + 61
    assert start + 600 <= _child_deadline(start + 1200) <= time.monotonic() + 600
    assert not directory.exists()
    assert list(tmp_path.iterdir()) == []


def test_retained_control_exit_data_never_constructs_original_slide_authority(tmp_path: Path) -> None:
    # Complete names and plausible exit fields are still untrusted DATA. Read
    # actual serialized bytes through SnapshotReader without a live custodian.
    records = [
        {"name": name, "original_exit_code": 0 if code is None else 1} for name, code in SLIDE_CONTROL_CODES.items()
    ]
    receipt_relative = "tests/slide-control-receipt.json"
    receipt = tmp_path / receipt_relative
    receipt.parent.mkdir()
    receipt.write_text(json.dumps({"records": records}), encoding="utf-8")
    reader = SnapshotReader(tmp_path)
    actual = reader.read(receipt_relative).json_object()["records"]
    deadline = time.monotonic() + 10
    with pytest.raises(ProjectionSourceUnsupported):
        replay_slide_source_controls(
            actual,
            reader,
            tmp_path / "output/readiness/controls",
            scope="templates/template_code_project",
            run_id="untrusted-slide-data",
            custody={},
            runtime={},
            versions={},
            original_deadline=deadline,
            deadline=deadline,
            env={},
        )
    # An authentic child must reach its own diagnostic. A different failure
    # with the same nonzero exit is insufficient even before replay.
    name = "changed-sign-number"
    with pytest.raises(ValueError, match="intended source or layout diagnostic"):
        _check_observation(
            "slide_source",
            name,
            SLIDE_CONTROL_CODES[name],
            {"expected_exit": 1},
            {
                "schema_version": "template-native-slide-source-valid-control-v1",
                "name": name,
                "expected_code": SLIDE_CONTROL_CODES[name],
                "oracle_exit_code": 1,
                "observation": {"status": "fail", "blockers": [], "findings": [{"code": "slides.layout.crop"}]},
            },
        )
    assert not (tmp_path / "output").exists()
    assert reader.unchanged()
