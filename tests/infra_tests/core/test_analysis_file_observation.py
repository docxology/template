"""Real supervised project file APIs, returned bytes and native output publication."""

from __future__ import annotations

import builtins
import hashlib
import io
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.analysis_file_observation import observe_analysis_files
from infrastructure.core.analysis_launch import analysis_receipt_path, launch_analysis_script
from infrastructure.core.analysis_read_custody import observe_stage_analysis_reads
from infrastructure.core.analysis_write_custody import observe_stage_analysis_writes
from infrastructure.core.pipeline.artifacts import collect_stable_output_inventory
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.core.pipeline.outcomes import StageStatus
from infrastructure.core.runtime._python_env import build_analysis_script_cmd_and_env
from infrastructure.reporting.native_analysis_boundary_replay import _boundary, _completed_output_paths
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _project(tmp_path: Path, script: str, slug: str = "template_observation") -> tuple[Path, Path, Path]:
    repo = tmp_path.resolve()
    project = repo / "projects/templates" / slug
    for name in ("src", "scripts", "tests", "manuscript", "data", "output/data", "output/figures"):
        (project / name).mkdir(parents=True)
    (project / "manuscript/config.yaml").write_text("sample: 3\n", encoding="utf-8")
    (project / "data/rows.csv").write_text("name,value\napple,3\n", encoding="utf-8")
    (project / "output/data/manuscript_variables.json").write_text('{"old": 3}', encoding="utf-8")
    (project / "output/data/analysis_statistics.json").write_bytes(b"same")
    stage = project / "scripts/probe.py"
    stage.write_text(
        "from pathlib import Path\nimport os, json\nproject = Path(__file__).parents[1]\n"
        "data = project / 'output/data'\nfigures = project / 'output/figures'\n" + script,
        encoding="utf-8",
    )
    return repo, project, stage


def _execute(repo: Path, project: Path, stage: Path) -> dict[str, Any]:
    cmd, env = build_analysis_script_cmd_and_env(stage, project, repo)
    env.update(
        PIPELINE_RUN_ID="real-file-operations",
        PIPELINE_PLAN_DIGEST="a" * 64,
        SOURCE_DATE_EPOCH="1700000000",
        MPLBACKEND="Agg",
    )
    result = launch_analysis_script(stage, repo, project, cmd, env, time.monotonic() + 90)
    receipt = json.loads(analysis_receipt_path(project, env["PIPELINE_RUN_ID"], result.stage_key).read_text())
    assert result.status is StageStatus.SUCCEEDED, result
    packet = receipt["worker"]
    reads = packet["completion"]["analysis_reads"]
    assert reads["owner_pid"] == packet["original_process"]["pid"]
    assert reads["analysis_nonce"] == packet["request"]["analysis_nonce"]
    return packet


def _launch(tmp_path: Path, script: str) -> tuple[Path, dict[str, Any]]:
    repo, project, stage = _project(tmp_path, script)
    packet = _execute(repo, project, stage)
    return project, packet["completion"]["analysis_reads"]


@pytest.mark.timeout(150)
@pytest.mark.parametrize(
    ("slug", "tracked"),
    [
        ("template_experiment_tree", "experiment_tree.json"),
        ("template_advanced_literature_review", "cross_phase_analysis.json"),
    ],
    ids=["experiment", "review"],
)
def test_ignored_variables_survive_real_analysis_and_replay(tmp_path: Path, slug: str, tracked: str) -> None:
    repo, project, stage = _project(
        tmp_path,
        """
variables = data/"manuscript_variables.json"
assert json.loads(variables.read_text()) == {"old": 3}
variables.write_text('{"new": -3}')
assert json.loads(variables.read_text()) == {"new": -3}
(data/"topics.json").write_text('{"topic": 1}')
(data/"validator.json").write_text('{"private": 1}')
""",
        slug,
    )
    scope = f"templates/{slug}"
    output = project / "output"
    kept = output / "data" / tracked
    kept.write_bytes(b"{}")
    variables = "output/data/manuscript_variables.json"
    (repo / ".gitignore").write_text(f"projects/{scope}/output/data/*\n!projects/{scope}/output/data/{tracked}\n")

    def git(*args: str) -> bytes:
        return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, timeout=10).stdout

    git("init", "-q")
    git("add", "--", kept.relative_to(repo).as_posix())
    assert git("ls-files").strip().decode() == kept.relative_to(repo).as_posix()
    assert git("check-ignore", f"projects/{scope}/{variables}")
    packet = _execute(repo, project, stage)
    # Shipping is still restricted to the real Git-selected output.
    assert collect_stable_output_inventory(output).files == (kept,)
    request, completion = packet["request"], packet["completion"]
    reader = SnapshotReader(repo)
    args = (scope, request["run_id"], request["stage_key"], reader, time.monotonic() + 30)
    incoming, _ = _boundary(request["data_before"], *args)
    outgoing, _ = _boundary(completion["data_after"], *args)
    assert "output/data/validator.json" not in outgoing
    assert "output/data/" + tracked in incoming.keys() & outgoing.keys()
    reads = completion["analysis_reads"]
    writes = reads["completed_writes"]["records"]
    expected = {variables}
    if slug == "template_advanced_literature_review":
        expected.add("output/data/topics.json")
    assert _completed_output_paths(reads, outgoing) == expected
    assert [row["origin"] for row in reads["records"]] == ["original-incoming-body", "actual-completed-Source-write:1"]
    for field in ("sha256", "bytes", "native_identity", "retained_path"):
        assert writes[0]["prior_observed"][field] == incoming[variables][field]
        assert writes[0][field] == outgoing[variables][field]
    assert (project / incoming[variables]["retained_path"]).read_bytes() == b'{"old": 3}'
    assert (project / outgoing[variables]["retained_path"]).read_bytes() == b'{"new": -3}'
    assert reader.unchanged()
    outgoing.pop(variables)
    with pytest.raises(ValueError, match="last actual completed"):
        _completed_output_paths(reads, outgoing)
    altered = dict(completion["data_after"])
    altered.pop("content_digest")
    altered["output_policy"] = "stable-shippable-output-v1"
    with pytest.raises(ValueError, match="Source protocol"):
        _boundary({**altered, "content_digest": canonical_digest(altered)}, *args)


@pytest.mark.timeout(150)
def test_complete_text_csv_chunks_and_pandas_keep_one_body_per_read(tmp_path: Path) -> None:
    project, reads = _launch(
        tmp_path,
        """
import pandas as pd
import shutil
source = project/"data/rows.csv"
with source.open("r", encoding="utf-8") as stream:
    assert stream.read(2) == "na"
with source.open("r", encoding="utf-8") as stream:
    assert "".join(iter(lambda: stream.read(3), "")) == "name,value\\napple,3\\n"
with source.open("r", encoding="utf-8") as stream:
    stream.seek(0)
    stream.read(1024)
with source.open("r", encoding="utf-8") as stream, (data/"copied.csv").open("w") as out:
    shutil.copyfileobj(stream, out, length=3)
frame = pd.read_csv(source)
assert int(frame.loc[0,"value"]) == 3
""",
    )
    assert not reads["completed_writes"]["records"]
    assert [row["path"] for row in reads["records"]] == ["data/rows.csv", "data/rows.csv"]
    for row in reads["records"]:
        assert row["origin"] == "original-incoming-body"
        assert (project / row["retained_path"]).read_bytes() == b"name,value\napple,3\n"


@pytest.mark.timeout(150)
def test_worker_retains_actual_text_atomic_pillow_and_matplotlib_writes(tmp_path: Path) -> None:
    project, reads = _launch(
        tmp_path,
        """
from infrastructure.core.files.secure_write import atomic_write_text_confined, read_bytes_confined
from infrastructure.core.analysis_write_custody import write_analysis_bytes
from infrastructure.core.analysis_read_custody import read_analysis_bytes
from PIL import Image
import matplotlib.pyplot as plt
assert (project/"manuscript/config.yaml").read_text(encoding="utf-8") == "sample: 3\\n"
with (project/"data/rows.csv").open("r",encoding="utf-8") as stream:
    assert list(stream) == ["name,value\\n","apple,3\\n"]
variables = data/"manuscript_variables.json"
with open(variables,"w",encoding="utf-8") as stream:
    json.dump({"amount":"3 µm"},stream,ensure_ascii=False)
assert json.loads(variables.read_bytes()) == {"amount":"3 µm"}
atomic_write_text_confined(project,data/"metrics.json",'{"value":3}')
assert read_bytes_confined(project,data/"metrics.json") == b'{"value":3}'
write_analysis_bytes(project,data/"registered.csv",b"direct\\n")
assert read_analysis_bytes(project,data/"registered.csv") == b"direct\\n"
Image.new("RGB",(14,18),"orange").save(figures/"pillow.png")
fig, ax = plt.subplots(figsize=(2,2))
ax.plot([1,2],[2,3])
fig.savefig(figures/"curve.png",dpi=80)
plt.close(fig)
(data/"analysis_statistics.json").write_bytes(b"same")
report = project/"output/manuscript_report.json"
report.write_text('{"value":3}',encoding="utf-8")
assert report.read_text(encoding="utf-8") == '{"value":3}'
for _ in range(2):
    assert report.read_text(encoding="utf-8") == '{"value":3}'
(data/"validator.json").write_bytes(b"{}")
assert (data/"validator.json").read_bytes() == b"{}"
(data/"si_tmaze_trace.json").write_bytes(b"{}")
assert report.read_text(encoding="utf-8") == '{"value":3}'
""",
    )
    writes = reads["completed_writes"]["records"]
    assert [row["path"] for row in writes] == [
        "output/data/manuscript_variables.json",
        "output/data/metrics.json",
        "output/data/registered.csv",
        "output/figures/pillow.png",
        "output/figures/curve.png",
        "output/data/analysis_statistics.json",
        "output/manuscript_report.json",
        "output/data/si_tmaze_trace.json",
    ]
    assert [row["path"] for row in reads["records"]] == [
        "manuscript/config.yaml",
        "data/rows.csv",
        "output/data/manuscript_variables.json",
        "output/data/metrics.json",
        "output/data/registered.csv",
        *(["output/manuscript_report.json"] * 4),
    ]
    assert [row["origin"] for row in reads["records"]] == [
        "original-incoming-body",
        "original-incoming-body",
        *[f"actual-completed-Source-write:{i}" for i in range(1, 4)],
        *(["actual-completed-Source-write:7"] * 4),
    ]
    assert [row["prior_registered_read_count"] for row in writes] == [2, 3, 4, 5, 5, 5, 5, 8]
    assert writes[5]["prior_observed"]["sha256"] == writes[5]["sha256"]
    assert (project / writes[0]["prior_observed"]["retained_path"]).read_bytes() == b'{"old": 3}'
    for row in [*reads["records"], *writes]:
        actual = project / row["path"]
        body = actual.read_bytes()
        status = actual.stat()
        assert row["native_identity"] == [
            status.st_dev,
            status.st_ino,
            status.st_size,
            status.st_mtime_ns,
            status.st_ctime_ns,
        ]
        assert row["sha256"] == hashlib.sha256(body).hexdigest()
        assert row["bytes"] == len(body)
        assert (project / row["retained_path"]).read_bytes() == body
        assert (row.get("producer") or row["consumer"])["source"].endswith("/scripts/probe.py")


@pytest.mark.timeout(150)
def test_failed_flush_close_descriptor_writes_and_stale_files_are_never_counted(tmp_path: Path) -> None:
    _, reads = _launch(
        tmp_path,
        """
import resource,signal,shutil
stale = data/"manuscript_variables.json"
os.utime(stale,None)
with (project/"data/rows.csv").open("rb") as stream:
    assert stream.read(2)==b"na"
with (project/"data/rows.csv").open("rb") as stream:
    assert stream.read(1024)==b"name,value\\napple,3\\n"
with (data/"copied.csv").open("wb") as stream:
    fd = os.dup(stream.fileno())
    try: os.write(fd,b"native")
    finally: os.close(fd)
with (data/"failed.csv").open("wb") as stream:
    stream.write(b"partial")
    try: stream.write("bad")
    except TypeError: pass
try:
    with (data/"interrupted.csv").open("w") as stream:
        stream.write("partial")
        raise RuntimeError("interrupted")
except RuntimeError: pass
shutil.copyfile(stale,data/"copied-body.csv")
with (data/"native-copy.csv").open("wb") as out, stale.open("rb") as src:
    shutil.copyfileobj(src,out)
with (data/"buffered.csv").open("w") as stream:
    stream.buffer.write(b"not a registered call")
with (data/"seek.csv").open("wb") as stream:
    stream.write(b"unobserved")
    stream.seek(0)
    stream.write(b"overwritten")
replaced = data/"replaced.csv"
with replaced.open("wb") as stream:
    stream.write(b"same")
    replacement = replaced.with_suffix(".tmp")
    replacement.write_bytes(b"same")
    replacement.replace(replaced)
directory = data/"directory.csv"
directory.mkdir()
try: directory.open("wb")
except IsADirectoryError: pass
else: raise AssertionError("the real open must reject directories")
limit=resource.getrlimit(resource.RLIMIT_FSIZE)
previous=signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
try:
    for boundary in ("flush","close"):
        stream = (data/(boundary+".csv")).open("wb")
        resource.setrlimit(resource.RLIMIT_FSIZE,(0,limit[1]))
        try:
            assert stream.write(b"buffered")==8
            try: getattr(stream,boundary)()
            except OSError: pass
            else: raise AssertionError("the actual filesystem must refuse this operation")
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE,limit)
            stream.close()
finally:
    signal.signal(signal.SIGXFSZ,previous)
(data/"done.csv").write_bytes(b"ok")
""",
    )
    assert reads["records"] == []
    assert [row["path"] for row in reads["completed_writes"]["records"]] == ["output/data/done.csv"]


def test_scope_restores_standard_open_and_leaves_unmanaged_bodies_untouched(tmp_path: Path) -> None:
    repo, project, stage = _project(
        tmp_path,
        """config = project/"manuscript/config.yaml"
def inspect_config():
    return config.read_bytes()
for _ in range(3):
    assert inspect_config() == b"sample: 3\\n"
assert config.read_bytes() == b"sample: 3\\n"
(data/"metrics.json").write_bytes(b"observed")
assert inspect_config() == b"sample: 3\\n"
config.write_bytes(b"sample: 4\\n")
assert inspect_config() == b"sample: 4\\n"
from infrastructure.prose.report import analyze_manuscript
chapter = config.parent/"01_intro.md"
chapter.write_text("A short text.",encoding="utf-8")
for _ in range(3):
    assert chapter.read_text(encoding="utf-8") == "A short text."
assert analyze_manuscript(config.parent).total_words == 3
assert chapter.read_text(encoding="utf-8") == "A short text."
(project/"output/misc.json").write_text("unselected")
""",
    )
    before = builtins.open, io.open
    with (
        observe_stage_analysis_reads(
            repo,
            project,
            run_id="probe",
            stage_key="analysis:probe",
            nonce="a" * 32,
            request_digest="b" * 64,
            incoming={"run_id": "probe", "stage_key": "analysis:probe", "records": []},
            deadline=time.monotonic() + 60,
        ) as reads,
        observe_stage_analysis_writes(reads) as writes,
    ):
        with pytest.raises(RuntimeError, match="abort"), observe_analysis_files(writes):
            code = compile(stage.read_bytes(), str(stage), "exec")
            exec(code, {"__file__": str(stage)})  # nosec B102 - fixed test Source
            raise RuntimeError("abort")
        assert (builtins.open, io.open) == before
        (project / "output/data/metrics.json").write_bytes(b"ordinary")
        assert [row["path"] for row in writes.rows] == ["output/data/metrics.json"]
        assert writes.rows[0]["prior_registered_read_count"] == 2
        assert [row["consumer"]["function"] for row in reads.rows] == [
            "inspect_config",
            "<module>",
            "inspect_config",
            "inspect_config",
            "<module>",
        ]
        assert reads.rows[0]["sha256"] == reads.rows[2]["sha256"] != reads.rows[3]["sha256"]
        assert reads.rows[4]["path"] == "manuscript/01_intro.md"
        assert (project / writes.rows[0]["retained_path"]).read_bytes() == b"observed"
        assert (project / "output/misc.json").read_text() == "unselected"
    assert (project / "output/data/metrics.json").read_bytes() == b"ordinary"
