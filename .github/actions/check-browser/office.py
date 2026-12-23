"""Linux reader diagnostics with the actual packaged Writer and Impress."""

import os
from pathlib import Path
import sys
import time
from uuid import uuid4

import pytest

from infrastructure.project.native_linux_office_custody import replay_linux_office_runtime
from infrastructure.reporting.native_format_acceptance_contracts import native_environment
from infrastructure.reporting.native_office_observer import OFFICE_CONTROL_CODES, PPTX_CONTROL_CODES, run_office_control
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@pytest.mark.parametrize(
    "kind,name",
    [("docx", name) for name in OFFICE_CONTROL_CODES] + [("pptx", name) for name in PPTX_CONTROL_CODES],
)
def test_packaged_linux_office_controls(tmp_path: Path, kind: str, name: str) -> None:
    """Require the intended actual layout result and recheck both retained manifests."""
    directory = tmp_path / "output/readiness/office"
    directory.mkdir(mode=0o700, parents=True)
    run_id = uuid4().hex
    raw = run_office_control(
        tmp_path,
        directory,
        kind,
        name,
        env=native_environment(tmp_path, Path(sys.executable), directory),
        deadline=time.monotonic() + 210,
        run_id=run_id,
    )
    assert raw["oracle_exit_code"] == int(name != "baseline")
    reader = SnapshotReader(tmp_path)
    conversion = raw["layout"]["conversion"]
    version, convert = [reader.read(row["path"]).json_object() for row in conversion["tool_artifacts"]]
    for tool in (version, convert):
        assert tool["owner_pid"] == os.getpid() and tool["exit_code"] == tool["original_exit_code"] == 0
        replay_linux_office_runtime(
            conversion["reader_runtime_before"],
            conversion["reader_runtime_after"],
            reader=reader,
            run_id=run_id,
            executable=tool["executable"],
            executable_sha256=tool["executable_sha256"],
        )
    assert reader.unchanged()
