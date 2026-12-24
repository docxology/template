"""Offline figure controls using real isolated analysis workers.

Run this file with pytest -m 'not slow' for the sample, Template and Textbook controls.
Use pytest -m slow to regenerate from both full committed Literature corpora.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import networkx as nx
import pytest

from infrastructure.core.analysis_launch import analysis_receipt_path, launch_analysis_script
from infrastructure.core.pipeline.fingerprints import canonical_digest, tree_records
from infrastructure.core.pipeline.outcomes import StageStatus
from infrastructure.core.runtime._python_env import build_analysis_script_cmd_and_env
from infrastructure.reporting.native_execution_lineage import _require_template_inventory
from infrastructure.reporting.native_figure_production import figure_inputs, figure_programs, verified_figure
from infrastructure.reporting.native_literature_inputs import literature_corpus

_ROOT = Path(__file__).resolve().parents[3]
_LITERATURE = "template_literature_meta_analysis"
_ADVANCED = "template_advanced_literature_review"
_GRAPH = "output/data/citation_graph.gml"
_METRICS = "output/data/citation_network.json"
_CSV = "manuscript/assets/data/sample_dataset.csv"
_PLOTS = ("output/figures/citation_network.png", "output/figures/degree_distribution.png")
_IGNORE = shutil.ignore_patterns(".*", "__pycache__", "*.pyc", "venv")
_FULL = (pytest.mark.slow, pytest.mark.timeout(420))


def test_template_inventory_rejects_changed_and_swapped_module_counts(tmp_path: Path) -> None:
    """Use the same directory and file record format as the native Source census."""
    for name in (
        "__init__.py",
        "core/__init__.py",
        "core/pipeline/fingerprints.py",
        "logrotate.d/README.md",
        "reporting/__init__.py",
        "validation/output/artifacts.py",
    ):
        path = tmp_path / "infrastructure" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_ROOT / "infrastructure" / name, path)
    # NativeSourceContext normalizes the walk's leading "./" against the repository root.
    records = tuple((Path(path).as_posix(), kind, digest) for path, kind, digest in tree_records(tmp_path, source=True))
    values = {
        "project_sample_test_count": "12",
        "project_count": 1,
        "all_projects_test_count": 12,
        "infra_test_count": 2,
        "total_test_count": 14,
        "infra_test_count_approx": "2",
        "total_test_count_approx": "14",
        "module_count": 4,
        "importable_package_count": 2,
        "total_infra_python_files": 3,
        "module_core_python_file_count": 2,
        "module_logrotate_d_python_file_count": 0,
        "module_reporting_python_file_count": 1,
        "module_validation_python_file_count": 0,
    }
    _require_template_inventory(values, records)
    for changes in (
        {"module_core_python_file_count": 3},
        {"module_core_python_file_count": 1, "module_reporting_python_file_count": 2},
        {"total_infra_python_files": 4},
        {"importable_package_count": 1},
    ):
        with pytest.raises(ValueError, match="held Source inventory"):
            _require_template_inventory({**values, **changes}, records)
    renamed = values.copy()
    renamed["module_unknown_python_file_count"] = renamed.pop("module_validation_python_file_count")
    with pytest.raises(ValueError, match="module keys"):
        _require_template_inventory(renamed, records)


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[Path]:
    """Use actual project code and input bytes, with no writes to the checkout."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    os.environ["SOURCE_DATE_EPOCH"] = "1700000000"
    try:
        with tempfile.TemporaryDirectory(dir=tmp_path) as work:
            root = Path(work).resolve()
            subprocess.run(["git", "init", "-q", "--template=", str(root)], check=True, timeout=10)
            for name in ("pyproject.toml", "uv.lock"):
                shutil.copyfile(_ROOT / name, root / name)
            shutil.copytree(_ROOT / "infrastructure", root / "infrastructure", ignore=_IGNORE)
            yield root
    finally:
        if epoch is None:
            del os.environ["SOURCE_DATE_EPOCH"]
        else:
            os.environ["SOURCE_DATE_EPOCH"] = epoch


def _project(repo: Path, name: str, *, sample: bool = False) -> Path:
    relative = Path("projects/templates") / name
    if name == _ADVANCED:
        # Expose Advanced's declared package dependency outside its own tree.
        # This keeps the worker's first local frame at the real script caller.
        source = _ROOT / relative.parent / _LITERATURE / "src"
        shutil.copytree(source, repo / _LITERATURE, ignore=_IGNORE)
    project = repo / relative
    for folder in ("scripts", "src", "manuscript"):
        shutil.copytree(_ROOT / relative / folder, project / folder, ignore=_IGNORE)
    shutil.copyfile(_ROOT / relative / "pyproject.toml", project / "pyproject.toml")
    data = project / "output/data"
    if sample:
        data.mkdir(parents=True)
        corpus = (_ROOT / relative / "output/data/corpus.jsonl").read_bytes()
        (data / "corpus.jsonl").write_bytes(b"".join(corpus.splitlines(keepends=True)[:48]))
    elif name in (_LITERATURE, _ADVANCED):
        shutil.copytree(_ROOT / relative / "output/data", data, ignore=_IGNORE)
    return project


def _stage(repo: Path, project: Path, filename: str) -> dict[str, Any]:
    script = project / "scripts" / filename
    cmd, env = build_analysis_script_cmd_and_env(script, project, repo)
    env.update(
        PIPELINE_RUN_ID="offline-figure-inputs",
        PIPELINE_PLAN_DIGEST=canonical_digest([project.name, "offline-figure-inputs"]),
        MPLBACKEND="Agg",
    )
    result = launch_analysis_script(script, repo, project, cmd, env, time.monotonic() + 180)
    assert result.status == StageStatus.SUCCEEDED, result.diagnostic[-1000:]
    receipt = analysis_receipt_path(project, env["PIPELINE_RUN_ID"], result.stage_key)
    completion = json.loads(receipt.read_bytes())["worker"]["completion"]
    graph = completion["analysis_reads"]
    assert graph["stage_key"] == result.stage_key
    for event in (*graph["records"], *graph["completed_writes"]["records"]):
        held = (project / event["retained_path"]).read_bytes()
        assert len(held) == event["bytes"] and hashlib.sha256(held).hexdigest() == event["sha256"]
    return {
        "stage_key": result.stage_key,
        "script": {
            "path": script.relative_to(repo).as_posix(),
            "sha256": hashlib.sha256(script.read_bytes()).hexdigest(),
        },
        "registered_returned_reads": graph,
        "outgoing": {row["path"]: row for row in completion["data_after"]["records"]},
    }


def _writes(stage: dict[str, Any]) -> dict[str, Any]:
    writes = stage["registered_returned_reads"]["completed_writes"]["records"]
    result = {event["path"]: event for event in writes}
    for name, event in result.items():
        for field in ("sha256", "bytes", "retained_path", "native_identity"):
            assert stage["outgoing"][name][field] == event[field]
    return result


@pytest.mark.parametrize(
    ("name", "sample"),
    [
        pytest.param(_LITERATURE, True, id="sample", marks=pytest.mark.timeout(120)),
        pytest.param(_LITERATURE, False, id="full", marks=_FULL),
        pytest.param(_ADVANCED, False, id="advanced", marks=_FULL),
    ],
)
def test_citation_plots_require_generated_graph_and_metrics(repo: Path, name: str, sample: bool) -> None:
    project = _project(repo, name, sample=sample)
    scope = project.relative_to(repo / "projects").as_posix()
    stages = []
    if name == _ADVANCED:
        stages.append(_stage(repo, project, "01b_fixture_phase_replay.py"))
    analysis = _stage(repo, project, "02_meta_analysis_pipeline.py")
    stages.append(analysis)
    source = repo if sample else _ROOT
    literature_corpus(scope, stages, lambda p: (source / p).read_bytes())
    if name == _ADVANCED:
        with pytest.raises(ValueError, match="ordered corpus stages"):
            literature_corpus(scope, [analysis], lambda p: (_ROOT / p).read_bytes())
    produced = _writes(analysis)
    prior = {p: (analysis["stage_key"], analysis["outgoing"][p], produced[p]) for p in (_GRAPH, _METRICS)}
    drawn = _stage(repo, project, "04_generate_figures.py")
    published = _writes(drawn)
    for path in _PLOTS:
        witness = figure_inputs(scope, path, drawn, published[path], prior)
        assert witness is not None
        assert [row["path"] for row in witness["inputs"]] == [_METRICS, _GRAPH]
        for dependency in (_GRAPH, _METRICS):
            missing = {k: v for k, v in prior.items() if k != dependency}
            assert figure_inputs(scope, path, drawn, published[path], missing) is None
        stale = {**prior, _GRAPH: ("analysis:scripts/01b_fixture_phase_replay.py", *prior[_GRAPH][1:])}
        assert figure_inputs(scope, path, drawn, published[path], stale) is None

    if not sample:
        # The full Literature graph is large enough for NetworkX's filtered
        # view to use a hash-dependent iteration order in a new interpreter.
        replay = _writes(_stage(repo, project, "04_generate_figures.py"))
        plots = {k: v["sha256"] for k, v in published.items() if k.endswith(".png")}
        assert set(_PLOTS) <= plots.keys()
        assert {k: v["sha256"] for k, v in replay.items() if k.endswith(".png")} == plots

    # A different, still valid NetworkX graph must not borrow the original
    # analysis stage even when the JSON and its physical identity are intact.
    graph = nx.read_gml(project / _GRAPH)
    graph.add_edge("changed-citation", next(iter(graph.nodes)))
    nx.write_gml(graph, project / _GRAPH)
    changed = _stage(repo, project, "04_generate_figures.py")
    reads = {r["path"]: r for r in changed["registered_returned_reads"]["records"]}
    assert reads[_GRAPH]["sha256"] != produced[_GRAPH]["sha256"]
    for field in ("sha256", "bytes", "retained_path", "native_identity"):
        assert reads[_METRICS][field] == produced[_METRICS][field]
    redrawn = _writes(changed)
    for path in _PLOTS:
        assert figure_inputs(scope, path, changed, redrawn[path], prior) is None


@pytest.mark.timeout(120)
def test_textbook_case_study_requires_the_actual_csv_loader(repo: Path) -> None:
    project = _project(repo, "template_textbook")
    scope = project.relative_to(repo / "projects").as_posix()
    stage = _stage(repo, project, "generate_figures.py")
    path = "output/figures/part_III_case_studies.png"
    event = _writes(stage)[path]
    witness = figure_inputs(scope, path, stage, event, {})
    assert witness is not None
    inputs = {row["path"]: row for row in witness["inputs"]}
    assert set(inputs) == {"manuscript/config.yaml", _CSV}
    assert inputs[_CSV]["consumer"]["function"] == "load_case_study_observations"
    assert inputs[_CSV]["sha256"] == hashlib.sha256((project / _CSV).read_bytes()).hexdigest()
    # Check the observed plot against both the actual and a changed Source inventory.
    item = {
        "body": {**stage["outgoing"][path], "path": f"projects/{scope}/{path}"},
        "producer_stage": stage["stage_key"],
        "completed_write": {
            **event,
            "prior_read_count": event["prior_registered_read_count"],
            "figure_inputs": witness,
        },
    }

    def admitted() -> bool:
        files = [*project.rglob("*.py"), project / "manuscript/config.yaml", project / _CSV, project / path]
        records = tuple(
            (
                file.relative_to(repo).as_posix(),
                "deliverable" if file == project / path else "file",
                hashlib.sha256(file.read_bytes()).hexdigest(),
            )
            for file in files
        )
        programs = figure_programs(
            scope,
            [item],
            source_identity=canonical_digest(records),
            records=records,
            read=lambda p: (repo / p).read_bytes(),
        )
        return verified_figure(item, scope, programs)

    assert admitted()
    dataset = project / _CSV
    original = dataset.read_bytes()
    dataset.write_bytes(original.replace(b"2.10,0.20", b"2.11,0.21", 1))
    assert dataset.read_bytes() != original
    assert not admitted()
    # Config reads and a non-loader frame do not qualify the case-study bytes.
    graph = stage["registered_returned_reads"]
    csv = next(row for row in graph["records"] if row["path"] == _CSV)
    csv["consumer"] = inputs["manuscript/config.yaml"]["consumer"]
    assert figure_inputs(scope, path, stage, event, {}) is None
    graph["records"].remove(csv)
    assert figure_inputs(scope, path, stage, event, {}) is None
