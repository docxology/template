"""Retained browser role DATA cannot construct genuine current/original custody."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from infrastructure.reporting.native_fixture_control import _check_observation, _control_leaf, _producer_role, _roster
from infrastructure.reporting.native_format_browser_child import supervise_browser_source_controls
from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
from infrastructure.reporting.native_print_child_custody import (
    BasicBrowserControlReaderOperation,
    SemanticBrowserControlReaderOperation,
)
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@pytest.mark.parametrize("role", [BasicBrowserControlReaderOperation, SemanticBrowserControlReaderOperation])
def test_retained_role_fields_cannot_mint_actual_original_child_source(tmp_path: Path, role: type) -> None:
    role_schema = vars(role)["schema"]
    source_data = {"schema_version": role_schema, "run_id": "0" * 32, "scope": "templates/template_code_project"}
    with pytest.raises(ValueError, match="genuine unwrapped enclosing Source"):
        role(
            source_data,
            SnapshotReader(tmp_path),
            [],
            scope="templates/template_code_project",
            run_id="0" * 32,
            deadline=time.monotonic() + 10,
        )
    semantic = role is SemanticBrowserControlReaderOperation
    kind = "html_semantic" if semantic else "html"
    selected, roster = _producer_role(kind)
    assert selected.schema == role_schema
    assert next(iter(roster.items())) == ("baseline", None)
    assert _control_leaf(kind, 0, "baseline") == (
        "browser-semantic-baseline" if semantic else "browser-control-baseline"
    )
    with pytest.raises(ValueError, match="unknown native fixture roster"):
        _roster(kind)
    with pytest.raises(ValueError, match="actual original live Source owner"):
        supervise_browser_source_controls(
            tmp_path,
            tmp_path / "output/readiness/controls",
            "templates/template_code_project",
            env={},
            deadline=time.monotonic() + 10,
            run_id="0" * 32,
            interpreter=Path(sys.executable),
            semantic=semantic,
        )
    # Even an apparent baseline exit must reach the fixed browser oracle.
    missing = "semantic browser control omitted" if semantic else "unknown valid browser control observation"
    with pytest.raises(ValueError, match=missing):
        _check_observation(
            kind, "baseline", None, {"expected_exit": 0}, {"name": "baseline", "oracle_exit_code": 0, "observation": {}}
        )
    assert not (tmp_path / "output").exists()


def test_fresh_parser_refuses_missing_source_before_owned_leaf_creation(tmp_path: Path) -> None:
    with pytest.raises(ProjectionSourceUnsupported, match="externally admitted source"):
        with current_pandoc_reader(
            tmp_path, SnapshotReader(tmp_path), env={}, deadline=time.monotonic() + 10, purpose="source-not-admitted"
        ):
            pytest.fail("missing genuine Source admitted a current parser")
    assert not (tmp_path / "output").exists()
