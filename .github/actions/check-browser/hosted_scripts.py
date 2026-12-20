"""Check the workflow's native attempt data and the installed reader CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_hosted_original_custody import _validate_native_producer
from infrastructure.reporting.native_installed_launcher import main

ROOT = Path(__file__).resolve().parents[3]
CELL = "template_code_project"


@pytest.mark.parametrize("cell", [None, CELL])
def test_native_index_and_every_shard_need_the_current_successful_producer(cell: str | None) -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/platform-required-acceptance.yml").read_bytes())["jobs"]
    label = "native-original-cell" if cell else "native-original"
    workflow = jobs[label]
    producer, upload = [
        dict(name=step["name"], status="completed", conclusion="success")
        for step in workflow["steps"]
        if step.get("id") == "native"
        or (step.get("uses") == "./.github/actions/upload-readiness-shards" and step["with"]["kind"] == "native")
    ]
    run: dict[str, Any] = dict(id=11, run_attempt=2, head_sha="b" * 40)
    job: dict[str, Any] = dict(
        name=workflow.get("name", label).replace("${{ matrix.cell }}", cell or ""),
        run_id=11,
        run_attempt=2,
        head_sha=run["head_sha"],
        status="completed",
        conclusion="success",
        started_at="2026-10-18T01:00:00Z",
        completed_at="2026-10-18T01:02:00Z",
        steps=[producer, upload],
    )
    created_at = "2026-10-18T01:01:00Z"
    artifacts: dict[str, dict[str, Any]] = {name: {"created_at": created_at} for name in ("index", "shard")}
    _validate_native_producer(run, [job], artifacts, cell=cell)
    for changes in (
        dict(run_id=10),
        dict(run_attempt=1),
        dict(run_attempt=2.0),
        dict(conclusion="failure"),
        dict(steps=[producer]),
        dict(steps=[producer, upload, upload]),
        dict(steps=[producer, dict(upload, conclusion="skipped")]),
        dict(steps=[dict(producer, status="in_progress"), upload]),
    ):
        with pytest.raises(ValueError):
            _validate_native_producer(run, [dict(job, **changes)], artifacts, cell=cell)
    for name in artifacts:
        for created in ("2026-10-18T00:59:59Z", "2026-10-18T01:02:01Z", "2026-10-18T01:01:00", 1, None):
            with pytest.raises(ValueError):
                _validate_native_producer(run, [job], {**artifacts, name: {"created_at": created}}, cell=cell)


def test_reader_refuses_one_cell_before_preparation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reader = ["--mode", "reader", "--source-root", str(tmp_path)]
    scopes = ["--print-preparation-scopes"]
    assert main([*reader, *scopes, "--native-cell-union"]) == 0
    assert capsys.readouterr().out.splitlines() == list(PUBLIC_PROJECT_NAMES)
    launch = [
        "--source-commit",
        "a" * 40,
        "--source-identity",
        "b" * 64,
        "--current-root",
        str(tmp_path / "mirror"),
        "--scratch",
        str(tmp_path / "scratch"),
        "--expected-platform",
        "Linux",
        "--repository",
        "diagnostic/local",
        "--run-id",
        "11",
    ]
    for flag in (
        "python",
        "uv",
        "mermaid-package-root",
        "mermaid-dependency-root",
        "mermaid-node-executable",
        "mermaid-chrome-executable",
    ):
        launch.extend([f"--{flag}", str(tmp_path / flag)])
    for args in (launch, scopes):
        with pytest.raises(SystemExit) as refusal:
            main([*reader, *args, "--matrix-cell", CELL])
        assert refusal.value.code == 2
        assert "the reader requires all originals" in capsys.readouterr().err
        assert not list(tmp_path.iterdir())
