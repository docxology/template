"""Real native artifact censuses across project, readiness and runtime coordinates."""

import hashlib
import json
import runpy
import subprocess
import time
from pathlib import Path

import pytest

from infrastructure.core.analysis_data_custody import capture_analysis_data
from infrastructure.core.analysis_read_custody import observe_stage_analysis_reads
from infrastructure.core.analysis_write_custody import observe_stage_analysis_writes
from infrastructure.project.public_acceptance_evidence import gate_payload, write_json
from infrastructure.reporting.native_analysis_boundary_replay import _boundary
from infrastructure.reporting.native_format_acceptance_contracts import NATIVE_SCHEMA
from infrastructure.reporting.native_format_browser_runtime import observe_runtime
from infrastructure.reporting.native_hosted_bindings import (
    changed_native_outputs,
    held_native_bindings,
    native_hosted_bindings,
)
from infrastructure.reporting.native_stage_payloads import StagePayloadWriter
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.readiness_receipts import deliverable_identity
from infrastructure.reporting.release_readiness_profile import Requirement
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _collect(
    reader: SnapshotReader, scope: str, receipt: str, *, deadline: float
) -> dict[str, tuple[str | None, int | None]]:
    root = reader.root
    return native_hosted_bindings(
        root,
        root / "output/readiness/transport",
        cells={scope: root / "output/readiness/native" / scope},
        held_bindings={scope: held_native_bindings(reader, deadline=deadline)},
        deliverables={},
        receipt=SnapshotReader(root).read(receipt),
        deadline=deadline,
    )


@pytest.mark.parametrize(
    ("scope", "authored"),
    [
        ("templates/template_active_inference", "gnn/bernoulli_toy.gnn.md"),
        ("templates/template_autoresearch_project", "autoresearch.yaml"),
    ],
)
def test_boundary_slots_survive_rewrites_and_project_json_stays_project_owned(
    tmp_path: Path, scope: str, authored: str
) -> None:
    root = tmp_path.resolve()
    project = root / "projects" / scope
    cell = root / "output/readiness/native" / scope
    source, target = project / authored, project / "output/data/metrics.json"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"label: observed\n")
    target.parent.mkdir(parents=True)
    target.write_bytes(b'{"value": 1}')
    deadline = time.monotonic() + 30
    reader = SnapshotReader(root)
    run, stage = "actual-boundary", "analysis:scripts/compute.py"

    initial = capture_analysis_data(project, run_id=run, stage_key=stage, deadline=deadline)
    before = _boundary(initial, scope, run, stage, reader, deadline)[1]
    # This intermediate version appears only in the writer's prior observation.
    target.write_bytes(b'{"value": 2}')
    script = project / "scripts/compute.py"
    script.parent.mkdir()
    script.write_text(
        "from infrastructure.core.analysis_write_custody import write_analysis_bytes\n"
        "write_analysis_bytes(project, target, content)\n"
    )
    # A project-owned figure link has its own relative base.
    png = {"path": "output/figures/chart.png", "sha256": "f" * 64, "bytes": 7}
    with observe_stage_analysis_reads(
        root,
        project,
        run_id=run,
        stage_key=stage,
        nonce="a" * 32,
        request_digest=hashlib.sha256(script.read_bytes()).hexdigest(),
        incoming=initial,
        deadline=deadline,
    ) as reads:
        with observe_stage_analysis_writes(reads):
            inputs = {"project": project, "target": target, "content": json.dumps({"png": png}).encode()}
            runpy.run_path(str(script), init_globals=inputs)
            writes = reads.data()["completed_writes"]
    final = capture_analysis_data(project, run_id=run, stage_key=stage, deadline=deadline)
    after = _boundary(final, scope, run, stage, reader, deadline)[1]
    rows = [*before["records"], *after["records"]]
    assert {row["path"] for row in rows} == {authored, "output/data/metrics.json"}
    retained = {row["retained"]["path"] for row in rows}
    assert len(retained) == 3
    latest = reader.read(target.relative_to(root).as_posix())
    # A prior write is read by the conformance reader via retained_path, even
    # when there is no standalone {path, sha256} pair to find in the receipt.
    previous = writes["records"][0]["prior_observed"]
    prior = (project / previous["retained_path"]).relative_to(root)
    assert reader.read(prior.as_posix()).content == b'{"value": 2}'
    graph = {"incoming": before, "outgoing": after, "completed_writes": writes}
    execution = write_json(root, cell / "native-execution.json", {"analysis_data_graph": graph})
    reader.read(execution["path"])
    receipt = write_json(root, cell.parent.parent / "receipt.json", {"original": execution})

    census = _collect(reader, scope, receipt["path"], deadline=deadline)
    assert set(census) == {*retained, latest.relative, prior.as_posix(), execution["path"], receipt["path"]}
    for label, expected in census.items():
        body = (root / label).read_bytes()
        assert expected == (hashlib.sha256(body).hexdigest(), len(body))
    (root / prior).write_bytes(b"substitution")
    with pytest.raises(ValueError, match="lost its held Original"):
        held_native_bindings(reader, deadline=deadline)


def test_original_and_candidate_share_exact_links_without_opening_current_or_browser_paths(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    scope = "templates/template_code_project"
    native = root / "output/readiness/native"
    cell = native / scope
    deadline = time.monotonic() + 30
    runtime = root / "application"
    runtime.mkdir()
    (runtime / "resources.pak").write_bytes(b"bundle data")
    binary = runtime / "renderer"
    binary.write_bytes(b"application image")
    before = observe_runtime(binary, deadline=deadline)
    browser = write_json(
        root,
        cell / "browser-result-390.json",
        {"runtime_observation_before": before, "runtime_observation_after": observe_runtime(binary, deadline=deadline)},
    )
    stage = root / "output/readiness/stage/closure"
    stage.mkdir(parents=True)
    writer = StagePayloadWriter(deadline=deadline)
    record = writer.retain(b"print('stage')\n")
    bundle = writer.publish(stage, (stage.stat().st_dev, stage.stat().st_ino))
    closure = write_json(root, stage / "receipt.json", {"payload_bundle": bundle, "records": [record]})
    sdk = write_json(root, cell / "sdk-execution-closure/receipt.json", {"scope": scope})
    raw = write_json(root, cell / "native-execution.json", {"browser": browser, "closure": closure})
    spec = write_json(root, cell / "spec.json", {"scope": scope})
    process = write_json(root, cell / "process.json", {"sdk_closure_artifact": sdk})
    current = {"path": "output/readiness/native-current/observation.json", "sha256": "a" * 64}
    requirement = Requirement(scope + ":formats", "formats", scope, "1", "1", "identity")
    details = {
        "schema_version": NATIVE_SCHEMA,
        "conformance_validated": True,
        "specification_artifact": spec,
        "sdk_closure_artifact": sdk,
        "process_artifact": process,
        "native_execution_artifact": raw,
        "current_scope_replay": {"closing_custody": {"scope": scope}, "current_graph": current},
        "office_diagram_cohorts": {"scope": scope, "cohorts": {"docx": {"current_observation": current}}},
    }
    gate = write_json(root, cell / "formats-gate.json", gate_payload(requirement, "source", "pass", details))
    reference = {"artifact": gate["path"], "artifact_sha256": gate["sha256"], "status": "pass"}
    receipt = write_json(root, native / "receipt.json", {"gates": {requirement.id: reference}})
    reader = SnapshotReader(root)
    reader.read(raw["path"])
    census = _collect(reader, scope, receipt["path"], deadline=deadline)
    paths = artifact_graph_paths(root, receipt["path"], SnapshotReader(root), deadline=deadline)
    assert {label: digest for label, (digest, _) in census.items()} == paths
    assert paths[(stage / bundle["path"]).relative_to(root).as_posix()] == bundle["sha256"]
    assert len(paths) == 9
    assert not (root / current["path"]).exists()
    (stage / "receipt.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="conflicting bytes"):
        _collect(reader, scope, receipt["path"], deadline=deadline)


def test_graph_refuses_ambiguous_members_conflicts_and_out_of_scope_paths(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    scope = "templates/template_code_project"
    cell = root / "output/readiness/native" / scope
    reader = SnapshotReader(root)
    deadline = time.monotonic() + 30
    body = write_json(root, cell / "native-execution.json", {"value": 1})
    held = reader.read(body["path"])
    source = root / "infrastructure/source.json"
    source.parent.mkdir()
    source.write_bytes(b"{}")
    for link, error in (
        (dict(body, bytes=len(held.content) + 1), "conflicting bytes"),
        (dict(body, path="output/readiness/transport/index.json"), "own output"),
        (dict(body, path="output/data/read.json"), "private or unknown output"),
        (dict(body, path="output/readiness/../private.json"), "canonical confined"),
        (dict(body, path="infrastructure/source.json"), "source binding differs"),
    ):
        receipt = write_json(root, cell.parent.parent / "receipt.json", {"links": [link]})
        with pytest.raises(ValueError, match=error):
            _collect(reader, scope, receipt["path"], deadline=deadline)

    receipt = write_json(root, cell.parent.parent / "receipt.json", {})
    member = cell / "unknown.json"
    member.write_bytes(b'{"same": 1, "same": 2}')
    with pytest.raises(ValueError, match="repeats JSON field"):
        _collect(reader, scope, receipt["path"], deadline=deadline)
    member.unlink()
    member.symlink_to(held.path)
    with pytest.raises(ValueError, match="nonregular"):
        _collect(reader, scope, receipt["path"], deadline=deadline)


def test_stable_changes_recreate_worker_deliverables_on_a_pristine_reader(tmp_path: Path) -> None:
    producer, consumer = tmp_path.resolve() / "original", tmp_path.resolve() / "installed"
    scope = "templates/template_code_project"
    prefix = f"projects/{scope}/output/"
    changed, same, new = (prefix + name for name in ("web/page.html", "data/input.csv", "data/result.csv"))
    for root in producer, consumer:
        # Isolate both inventories from any enclosing checkout’s ignore rules.
        subprocess.run(["git", "init", "--quiet", str(root)], check=True, capture_output=True, timeout=10)
        for label in changed, same:
            target = root / label
            target.parent.mkdir(parents=True)
            target.write_bytes(b"published")
    deadline = time.monotonic() + 30
    reference = SnapshotReader(consumer)
    published = {label: reference.read(label).sha256 for label in (same, changed)}
    (producer / changed).write_bytes(b"rendered!")
    (producer / new).write_bytes(b"added")
    identity = deliverable_identity(producer, scope)
    reader = SnapshotReader(producer)
    differences = changed_native_outputs(reader, scope, published, identity, deadline=deadline)
    assert set(differences) == {changed, new}
    receipt = write_json(producer, producer / "output/readiness/native/receipt.json", {"scope": scope})
    cell = producer / "output/readiness/native" / scope
    cell.mkdir(parents=True)
    census = native_hosted_bindings(
        producer,
        producer / "output/readiness/transport",
        cells={scope: cell},
        held_bindings={scope: {}},
        deliverables=differences,
        receipt=reader.read(receipt["path"]),
        deadline=deadline,
    )
    assert set(census) == {changed, new, receipt["path"]}
    for label in changed, new:
        body = (producer / label).read_bytes()
        assert census[label] == (hashlib.sha256(body).hexdigest(), len(body))
        (consumer / label).write_bytes(body)
    assert deliverable_identity(consumer, scope) == identity

    (producer / changed).write_bytes(b"tampered!")
    assert not reader.unchanged()
    with pytest.raises(ValueError, match="stable outputs differ"):
        changed_native_outputs(SnapshotReader(producer), scope, published, identity, deadline=deadline)
    (producer / same).unlink()
    with pytest.raises(ValueError, match="deleted published deliverable"):
        changed_native_outputs(
            SnapshotReader(producer), scope, published, deliverable_identity(producer, scope), deadline=deadline
        )
