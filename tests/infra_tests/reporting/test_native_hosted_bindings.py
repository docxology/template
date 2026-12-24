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
from infrastructure.reporting.native_failed_transport import SCHEMA as FAILED_SCHEMA
from infrastructure.reporting.native_format_acceptance_contracts import NATIVE_SCHEMA
from infrastructure.reporting.native_format_browser_runtime import observe_runtime
from infrastructure.reporting.native_hosted_bindings import (
    changed_native_outputs,
    held_native_bindings,
    native_hosted_bindings,
)
from infrastructure.reporting.native_hosted_transport_archive import (
    SCHEMA as TRANSPORT_SCHEMA,
    encode_transport_zip,
)
from infrastructure.reporting.native_stage_payloads import StagePayloadWriter
from infrastructure.reporting import native_workflow_transport as workflow_transport
from infrastructure.reporting.native_workflow_transport import main, prepare_transport_upload, transport_artifact_names
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.readiness_receipts import deliverable_identity, source_fingerprint
from infrastructure.reporting.release_readiness_profile import Requirement
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.reporting.required_candidate_transport import SCHEMA as CANDIDATE_SCHEMA
from tests.infra_tests.reporting.test_native_installed_preparation_source import _git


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


def _portable_inventory(tmp_path: Path, deadline: float) -> dict:
    """Exercise real file observations on a small data-only npm tree. No runtime is executed."""
    from infrastructure.reporting.native_mermaid_runtime_selection import (
        CLI_NAME,
        CLI_VERSION,
        NativeMermaidSelection,
        observe_selected_runtime_files,
    )
    from tests.infra_tests.reporting.test_native_mermaid_runtime_profile import _binding, _inputs

    # Keep the actual locked CLI metadata and observe only this package's fixture files.
    inputs = _inputs()
    declarations = json.loads(inputs["package.json"]["utf8"])
    lock = json.loads(inputs["package-lock.json"]["utf8"])
    packages = lock["packages"]
    key = "node_modules/" + CLI_NAME
    declarations["devDependencies"] = packages[""]["devDependencies"] = {CLI_NAME: CLI_VERSION}
    inputs["package.json"] = _binding(json.dumps(declarations).encode())
    lock["packages"] = {"": packages[""], key: packages[key]}
    inputs["package-lock.json"] = _binding(json.dumps(lock).encode())
    modules = tmp_path / "node_modules"
    cli = modules / CLI_NAME
    (cli / "src").mkdir(parents=True)
    (modules / ".package-lock.json").write_text(json.dumps({"lockfileVersion": 3, "packages": {key: packages[key]}}))
    manifest = {
        "name": CLI_NAME,
        "version": CLI_VERSION,
        "engines": packages[key]["engines"],
        "bin": {"mmdc": "./src/cli.js"},
        "exports": {".": {"default": "./src/index.js"}},
    }
    (cli / "package.json").write_text(json.dumps(manifest))
    (cli / "src/cli.js").write_bytes(b"// inventoried source\n")
    application = tmp_path / "browser"
    application.mkdir()
    binary, node = application / "renderer", tmp_path / "node"
    (application / "resources.pak").write_bytes(b"inventoried resources")
    binary.write_bytes(b"browser inventory")
    node.write_bytes(b"node inventory")
    return observe_selected_runtime_files(NativeMermaidSelection(cli, modules, node, binary), inputs, deadline)


@pytest.mark.parametrize("batch", [False, True])
def test_source_mermaid_installed_manifests_are_local_only_after_validation(tmp_path: Path, batch: bool) -> None:
    from infrastructure.reporting.native_mermaid_batch_source_reference import SCHEMA as BATCH
    from infrastructure.reporting.native_mermaid_source_reference import SCHEMA as SINGLE

    root = tmp_path.resolve()
    scope = "templates/template_textbook"
    native = root / "output/readiness/native"
    cell = native / scope
    deadline = time.monotonic() + 30
    runtime = _portable_inventory(root, deadline)
    report = write_json(root, native / "report.json", {"paint": "original"})
    binding = {**report, "bytes": (root / report["path"]).stat().st_size}
    reference = {
        "schema_version": BATCH if batch else SINGLE,
        "runtime_before": runtime,
        "runtime_after": runtime,
        "occurrences": [{"native_report": binding}],
    }
    execution = write_json(root, cell / "native-execution.json", {"references": [reference]})
    receipt = write_json(root, native / "receipt.json", {"original": execution})
    reader = SnapshotReader(root)
    reader.read(execution["path"])
    census = _collect(reader, scope, receipt["path"], deadline=deadline)
    assert set(census) == {execution["path"], report["path"], receipt["path"]}
    assert census[report["path"]] == (report["sha256"], binding["bytes"])
    manifest = runtime["installation"]["package_manifests"][0]
    assert not (root / manifest["path"]).exists()
    for strict in (False, True):
        paths = artifact_graph_paths(
            root, receipt["path"], SnapshotReader(root), deadline=deadline, strict_bindings=strict
        )
        assert paths == {name: digest for name, (digest, _) in census.items()}
        # Copying the very same manifest into an ordinary observation confers no exception.
        extra = write_json(root, native / "ordinary.json", {"reference": reference, "package_manifests": [manifest]})
        with pytest.raises(ValueError, match="outside public evidence"):
            artifact_graph_paths(root, extra["path"], SnapshotReader(root), deadline=deadline, strict_bindings=strict)
    (root / report["path"]).write_bytes(b"substituted")
    with pytest.raises(ValueError, match="differ"):
        artifact_graph_paths(root, receipt["path"], SnapshotReader(root), deadline=deadline)
    foreign = write_json(root, native / "foreign.json", {**reference, "schema_version": "untyped"})
    with pytest.raises(ValueError, match="outside public evidence"):
        artifact_graph_paths(root, foreign["path"], SnapshotReader(root), deadline=deadline)
    manifest["bytes"] += 1
    changed = write_json(root, native / "changed.json", reference)
    with pytest.raises(ValueError, match="manifest bytes"):
        artifact_graph_paths(root, changed["path"], SnapshotReader(root), deadline=deadline)
    manifest["bytes"] -= 1
    runtime["chrome"]["files"][0]["bytes"] = -1
    chrome = write_json(root, native / "invalid-chrome.json", reference)
    with pytest.raises(ValueError, match="browser runtime original file"):
        artifact_graph_paths(root, chrome["path"], SnapshotReader(root), deadline=deadline)


@pytest.mark.parametrize("directory", ["observer-0004", "browser-semantic-baseline/observation"])
def test_native_cdn_coordinates_bind_the_retained_mirror_and_original_archives(tmp_path: Path, directory: str) -> None:
    from infrastructure.reporting.native_format_browser_cdn import cdn_member_bytes, compile_cdn_assets
    from tests.infra_tests.project.test_native_dependency_preparation import original_assets

    root = tmp_path.resolve()
    scope = "templates/template_code_project"
    native = root / "output/readiness/native"
    cell = native / scope
    observer = cell / directory
    deadline = time.monotonic() + 30
    original_assets(root)
    source = SnapshotReader(root)
    assets = compile_cdn_assets(source)
    mapping, consumed = {}, []
    for ordinal, row in enumerate(assets):
        slot = f"native-cdn/{ordinal:04d}"
        member = observer / "mirror" / slot
        member.parent.mkdir(parents=True, exist_ok=True)
        member.write_bytes(cdn_member_bytes(row, source))
        mapping[row["url"]] = {"path": slot, "sha256": row["sha256"]}
        binding = {"path": member.relative_to(root).as_posix(), "sha256": row["sha256"]}
        consumed.append({"url": row["url"], "consumed": binding})
    path = observer / "cdn-map.json"
    path.write_bytes(json.dumps(mapping, sort_keys=True).encode())
    reader = SnapshotReader(root)
    held = reader.read(path.relative_to(root).as_posix())
    execution = write_json(
        root,
        cell / "native-execution.json",
        {"map": {"path": held.relative, "sha256": held.sha256}, "cdn_assets": assets, "consumed_cdn": consumed},
    )
    receipt = write_json(root, native / "receipt.json", {"original": execution})
    census = _collect(reader, scope, receipt["path"], deadline=deadline)
    assert census[held.relative] == (held.sha256, len(held.content))
    mirrors = {row["consumed"]["path"]: row["consumed"]["sha256"] for row in consumed}
    archives = {row["archive"]["path"]: row["archive"]["sha256"] for row in assets}
    assert len(mirrors) == len(archives) == 2

    def graph(label: str, strict: bool = False) -> dict[str, str]:
        return artifact_graph_paths(root, label, SnapshotReader(root), deadline=deadline, strict_bindings=strict)

    expected = {
        execution["path"]: execution["sha256"],
        receipt["path"]: receipt["sha256"],
        held.relative: held.sha256,
        **mirrors,
        **archives,
    }
    assert expected == {name: digest for name, (digest, _) in census.items()}
    for strict in (False, True):
        assert graph(held.relative, strict) == {held.relative: held.sha256, **mirrors}
        assert graph(receipt["path"], strict) == expected
    foreign = write_json(root, cell / "other/cdn-map.json", mapping)
    with pytest.raises(ValueError, match="outside public evidence"):
        graph(foreign["path"])
    first = next(iter(mirrors))
    (root / first).write_bytes(b"changed response")
    with pytest.raises(ValueError, match="differ"):
        graph(held.relative)
    first_url = assets[0]["url"]
    for wrong in ("native-cdn/0001", "native-cdn//0000", "../native-cdn/0000"):
        mapping[first_url]["path"] = wrong
        path.write_bytes(json.dumps(mapping).encode())
        with pytest.raises(ValueError, match="coordinate"):
            graph(held.relative)
    with pytest.raises(ValueError, match="lost its held Original"):
        _collect(reader, scope, receipt["path"], deadline=deadline)


def test_native_cdn_shared_slots_have_one_physical_census_and_independent_observations(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_browser_assets import compile_browser_assets, stage_browser_assets
    from infrastructure.reporting.native_format_browser_cdn import CDN_DIRECTORY, cdn_member_bytes, stage_cdn_responses
    from infrastructure.reporting.native_format_browser_driver import _offline_responses
    from tests.infra_tests.project.test_native_dependency_preparation import original_assets

    root = tmp_path.resolve()
    deadline = time.monotonic() + 30
    original_assets(root)
    native = root / "output/readiness/native"
    shared = root / CDN_DIRECTORY
    page = shared.parent / "document.html"
    script = '<script src="https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js"></script>'
    page.write_text(script)
    cells, held, executions, maps = {}, {}, [], []
    identities = []
    for scope, role in (
        ("templates/template_code_project", "observer-0004"),
        ("templates/template_active_inference", "browser-semantic-baseline/observation"),
    ):
        cells[scope] = native / scope
        directory = cells[scope] / role
        source, reader = SnapshotReader(root), SnapshotReader(root)
        contract = compile_browser_assets(root, source.read(page.relative_to(root).as_posix()), source)
        rows = contract["cdn_assets"]
        archives = {row["archive"]["path"]: row["archive"]["sha256"] for row in rows}
        assert contract["archive_only"] == sorted(archives)
        assets = stage_browser_assets(directory / "mirror", contract, source, reader)
        assert [item["consumed"] for item in assets] == contract["assets"]
        mapping, consumed = stage_cdn_responses(directory, rows, source, reader)
        maps.append(mapping)
        assert not (directory / "mirror").exists()
        slots = {(CDN_DIRECTORY / f"{i:04d}").as_posix(): row["sha256"] for i, row in enumerate(rows)}
        assert {item["consumed"]["path"]: item["consumed"]["sha256"] for item in consumed} == slots
        identities.append([reader.read(label).identity for label in slots])
        admission = {"root": str(shared), "map_sha256": mapping.sha256}
        assert _offline_responses(directory, mapping.path, shared, admission, deadline=deadline) == {
            row["url"]: cdn_member_bytes(row, source) for row in rows
        }
        for strict in (False, True):
            assert artifact_graph_paths(
                root, mapping.relative, SnapshotReader(root), deadline=deadline, strict_bindings=strict
            ) == {mapping.relative: mapping.sha256, **slots}
        executions.append(
            write_json(
                root,
                cells[scope] / "native-execution.json",
                {
                    "asset_contract": contract,
                    "consumed_assets": assets,
                    "cdn_map": {"path": mapping.relative, "sha256": mapping.sha256},
                    "consumed_cdn": consumed,
                },
            )
        )
        assert source.unchanged()
        held[scope] = held_native_bindings(reader, deadline=deadline)
    assert maps[0].path != maps[1].path and maps[0].content == maps[1].content
    assert identities[0] == identities[1] and identities[0][0] != identities[0][1]
    receipt = write_json(root, native / "receipt.json", {"originals": executions})
    census = native_hosted_bindings(
        root,
        root / "output/readiness/transport",
        cells=cells,
        held_bindings=held,
        deliverables={},
        receipt=SnapshotReader(root).read(receipt["path"]),
        deadline=deadline,
    )
    assert {name: digest for name, (digest, _) in census.items()} == artifact_graph_paths(
        root, receipt["path"], SnapshotReader(root), deadline=deadline
    )
    assert {key for key in census if "/native-cdn/" in key or key.endswith(".tgz")} == slots.keys() | archives.keys()

    # Explicit local requests still receive a byte-identical page mirror.
    direct = shared.parent / "local.html"
    direct.write_text(script + '<object data="mathjax-4.0.0.tgz"></object>')
    source = SnapshotReader(root)
    contract = compile_browser_assets(root, source.read(direct.relative_to(root).as_posix()), source)
    mirror = native / "local/mirror"
    stage_browser_assets(mirror, contract, source, SnapshotReader(root))
    assert list(mirror.rglob("*.tgz")) == [mirror / CDN_DIRECTORY.parent / "mathjax-4.0.0.tgz"]


def test_native_cdn_rejects_missing_wrong_stale_and_substituted_slots(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_browser_cdn import (
        CDN_DIRECTORY,
        compile_cdn_assets,
        stage_cdn_responses,
    )
    from infrastructure.reporting.native_format_browser_driver import _offline_responses
    from tests.infra_tests.project.test_native_dependency_preparation import original_assets

    root = tmp_path.resolve()
    original_assets(root)
    source = SnapshotReader(root)
    rows = compile_cdn_assets(source)
    shared = root / CDN_DIRECTORY
    directory = root / "output/readiness/native/templates/template_code_project/observer-0004"
    deadline = time.monotonic() + 30
    reader = SnapshotReader(root)
    mapping, _ = stage_cdn_responses(directory, rows, source, reader)
    admission = {"root": str(shared), "map_sha256": mapping.sha256}

    def load() -> dict[str, bytes]:
        return _offline_responses(directory, mapping.path, shared, admission, deadline=deadline)

    first, second = shared / "0000", shared / "0001"
    body, untouched = first.read_bytes(), second.stat().st_ino
    first.unlink()
    with pytest.raises(ValueError, match="omitted"):
        load()
    with pytest.raises(FileNotFoundError):
        artifact_graph_paths(root, mapping.relative, SnapshotReader(root), deadline=deadline)
    assert not reader.unchanged()
    next_attempt = directory.with_name("observer-0005")
    stage_cdn_responses(next_attempt, rows, source, SnapshotReader(root))
    assert first.read_bytes() == body and second.stat().st_ino == untouched
    assert load()[rows[0]["url"]] == body
    first.write_bytes(second.read_bytes())
    with pytest.raises(ValueError, match="differs"):
        stage_cdn_responses(next_attempt, rows, source, SnapshotReader(root))
    assert first.read_bytes() != body
    with pytest.raises(ValueError, match="differ"):
        load()
    with pytest.raises(ValueError, match="differ"):
        artifact_graph_paths(root, mapping.relative, SnapshotReader(root), deadline=deadline)
    first.unlink()
    first.symlink_to(second)
    with pytest.raises(ValueError, match="symlink"):
        stage_cdn_responses(next_attempt, rows, source, SnapshotReader(root))
    with pytest.raises(ValueError, match="unexpected"):
        load()
    first.unlink()
    first.write_bytes(body)
    extra = shared / "0002"
    extra.write_bytes(body)
    with pytest.raises(ValueError, match="unexpected"):
        stage_cdn_responses(next_attempt, rows, source, SnapshotReader(root))
    with pytest.raises(ValueError, match="unexpected"):
        load()
    extra.unlink()
    for wrong in ("native-cdn/0001", f"{CDN_DIRECTORY}/0000", f"{CDN_DIRECTORY}/../0001"):
        changed = mapping.json_object()
        changed[rows[1]["url"]]["path"] = wrong
        mapping.path.write_bytes(json.dumps(changed, sort_keys=True).encode())
        with pytest.raises(ValueError, match="mapping changed"):
            load()
        with pytest.raises(ValueError, match="coordinate"):
            artifact_graph_paths(root, mapping.relative, SnapshotReader(root), deadline=deadline)
        altered = {**admission, "map_sha256": hashlib.sha256(mapping.path.read_bytes()).hexdigest()}
        with pytest.raises(ValueError, match="slot"):
            _offline_responses(directory, mapping.path, shared, altered, deadline=deadline)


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


def _transport(root: Path, kind: str, commit: str, identity: str, labels: list[str]) -> Path:
    """Write a real, small single-shard transport from physical file bytes."""
    directory = root / "output/readiness" / f"{kind}-transport"
    shard = directory / "shard-0000" / f"{kind}-shard-0000.zip"
    shard.parent.mkdir(parents=True, exist_ok=True)
    chunks = {}
    files = []
    for label in labels:
        data = (root / label).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        chunks[f"chunks/{digest}"] = data
        files.append({"path": label, "sha256": digest, "bytes": len(data), "chunks": [digest]})
    archive = encode_transport_zip(chunks)
    shard.write_bytes(archive)
    members = [
        {"path": label, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        for label, data in sorted(chunks.items())
    ]
    index = {
        "schema_version": {"native": TRANSPORT_SCHEMA, "candidate": CANDIDATE_SCHEMA}.get(kind, FAILED_SCHEMA),
        "repository": "docxology/template",
        "hosted_run_id": 17,
        "source_commit": commit,
        "source_identity": identity,
        "shards": [{"filename": shard.name, "sha256": hashlib.sha256(archive).hexdigest(), "members": members}],
        "files": files,
    }
    write_json(root, directory / "index" / transport_artifact_names(kind)[0], index)
    return directory


@pytest.mark.parametrize("kind", ["native", "candidate"])
def test_hosted_upload_checks_pristine_source_and_every_regenerated_output(
    tmp_path: Path, kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    published, root = tmp_path.resolve() / "published", tmp_path.resolve() / "regenerated"
    published.mkdir()
    _git(published, "init")
    (published / ".gitignore").write_text("/output/readiness/\n")
    cell = "template_autoresearch_project"
    scope = f"templates/{cell}"
    prefix = f"projects/{scope}/output"
    authored = f"projects/{scope}/manuscript/config.yaml"
    artifact, added = prefix + "/pdf/paper.pdf", prefix + "/data/new.csv"
    reports = [
        prefix + "/reports/" + name
        for name in ("evidence_registry.json", "autoresearch_readiness.json", "autoresearch_readiness.md")
    ]
    for label in (authored, artifact, *reports):
        path = published / label
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"published\n")
    _git(published, "add", ".")
    _git(published, "commit", "-m", "Published source and deliverables")
    commit = _git(published, "rev-parse", "HEAD").decode().strip()
    _git(published, "clone", "--no-local", str(published), str(root))
    identity = source_fingerprint(published)
    (root / added).parent.mkdir()
    for label in (added, artifact, *reports):
        (root / label).write_text("regenerated " + label)
    regenerated = source_fingerprint(root)
    assert identity != regenerated
    changes = changed_native_outputs(
        SnapshotReader(root),
        scope,
        {artifact: SnapshotReader(published).read(artifact).sha256},
        deliverable_identity(root, scope),
        deadline=time.monotonic() + 30,
    )
    assert set(changes) == {artifact, added, *reports}
    directory = _transport(root, kind, commit, identity, list(changes))
    command = [
        "--repo-root",
        str(root),
        "--directory",
        str(directory),
        "--kind",
        kind,
        "--cell",
        cell if kind == "native" else "",
        "--repository",
        "docxology/template",
        "--run-id",
        "17",
        "--revision",
        commit,
        "--published-root",
        str(published),
    ]
    assert main(command) == 0
    assert "shard_count=1" in capsys.readouterr().out

    def refuse(message: str) -> None:
        assert main(command) == 2
        streams = capsys.readouterr()
        assert not streams.out and message in streams.err

    command[-1] = str(root)
    refuse("independent pristine checkout")
    command[-1] = str(published)
    original = (root / artifact).read_bytes()
    (root / artifact).write_bytes(b"X" + original[1:])
    refuse("logical body changed before upload")
    (root / artifact).write_bytes(original)
    _transport(root, kind, commit, regenerated, list(changes))
    refuse("pristine publication identity")
    _transport(root, kind, commit, identity, [label for label in changes if label != added])
    refuse("unauthenticated change")
    _transport(root, kind, commit, identity, list(changes))
    (root / authored).write_bytes(b"source drift")
    refuse("public Source trees")
    (root / authored).write_bytes((published / authored).read_bytes())
    (published / authored).write_bytes(b"changed publication")
    refuse("exact published revision")


def test_failed_diagnostic_upload_accepts_one_large_logical_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    (root / "README.md").write_text("local producer\n")
    diagnostic = "output/readiness/huge-diagnostic.json"
    (root / diagnostic).parent.mkdir(parents=True)
    (root / diagnostic).write_bytes(b'{"diagnostic":"' + b"x" * 64 + b'"}')
    identity = source_fingerprint(root)
    directory = _transport(root, "failed-native", "a" * 40, identity, [diagnostic])
    monkeypatch.setattr(workflow_transport, "LARGE_FAILED_SNAPSHOT_THRESHOLD", 16)
    monkeypatch.setattr(workflow_transport, "MAX_FAILED_MEMBER", 1024)
    monkeypatch.setattr(workflow_transport, "MAX_FAILED_CHUNKS", 8)
    plan = prepare_transport_upload(
        root,
        directory,
        kind="failed-native",
        repository="docxology/template",
        run_id=17,
        revision="a" * 40,
        published_root=root,
    )
    assert plan["shard_count"] == 1


def test_failed_and_local_uploads_keep_their_own_fingerprint(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    source = root / "README.md"
    source.write_text("local producer\n")
    diagnostic = "output/readiness/attempt.json"
    write_json(root, root / diagnostic, {"exit_code": 1})
    identity = source_fingerprint(root)
    for kind in ("native", "candidate", "failed-native", "failed-reader", "failed-handoff"):
        directory = _transport(root, kind, "a" * 40, identity, [diagnostic])
        plan = prepare_transport_upload(
            root,
            directory,
            kind=kind,
            repository="docxology/template",
            run_id=17,
            revision="a" * 40,
            published_root=root if kind.startswith("failed-") else None,
        )
        assert plan["primary_name"] == transport_artifact_names(kind)[1]
    source.write_text("changed\n")
    with pytest.raises(ValueError, match="selected Source"):
        prepare_transport_upload(
            root,
            directory,
            kind="failed-handoff",
            repository="docxology/template",
            run_id=17,
            revision="a" * 40,
            published_root=root,
        )
