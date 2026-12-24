"""Check the workflow's native attempt data and the installed reader CLI."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from infrastructure.project._hosted_protocol import MAX_ARCHIVE
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting._native_hosted_launch import _reader_values
from infrastructure.reporting.native_format_pdf_source_decode_bounds import (
    MAX_SOURCE_DECODED_PIXELS,
    MAX_SOURCE_IMAGE_OCCURRENCES,
    MAX_SOURCE_IMAGE_PIXELS,
)
from infrastructure.reporting.native_cell_selection import cell_artifact_names
from infrastructure.reporting.native_hosted_original_custody import (
    _native_artifact,
    _native_target,
    _validate_native_producer,
)
from infrastructure.reporting.native_installed_launcher import main
from infrastructure.reporting.native_reader_collection import (
    _MAX_PROOF,
    _check_budget,
    _reader_archive,
    _reader_targets,
)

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
    run: dict[str, Any] = dict(id=11, run_attempt=2, head_sha="b" * 40, repository={"id": 17})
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
    producer.update(completed_at="2026-10-18T01:00:41Z")
    upload.update(started_at="2026-10-18T01:00:42Z", completed_at="2026-10-18T01:01:32Z")
    for changed in (
        dict(upload, started_at=None),
        dict(upload, completed_at="2026-10-18T01:02:01Z"),
        dict(upload, started_at="2026-10-18T01:00:40Z"),
    ):
        with pytest.raises(ValueError):
            _validate_native_producer(run, [dict(job, steps=[producer, changed])], artifacts, cell=cell)
    index, prefix = cell_artifact_names(cell)
    origin = dict(id=11, repository_id=17, head_repository_id=17, head_sha=run["head_sha"])
    entry = dict(
        id=12,
        name=index,
        workflow_run=origin,
        size_in_bytes=321,
        created_at=created_at,
        digest="sha256:" + "f" * 64,
        expired=False,
    )
    shard = dict(entry, id=13, name=prefix + "0000")
    held = _native_target(run, [job], [entry, shard], cell)
    for bad in (
        [entry, entry, shard],
        [dict(entry, expired=True), shard],
        [entry, dict(shard, workflow_run=dict(origin, repository_id=42))],
        [entry, dict(shard, created_at="2026-10-18T00:59:59Z")],
    ):
        with pytest.raises(ValueError):
            _native_target(run, [job], bad, cell)
    assert _native_artifact(entry, 17, 11, run["head_sha"]) == held[index]
    entry["size_in_bytes"] = 322
    assert _native_artifact(entry, 17, 11, run["head_sha"]) != held[index]
    shard["id"] = 14
    assert held[prefix + "0000"].artifact_id == 13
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
        for created in ("2026-10-18T01:00:41Z", "2026-10-18T01:01:33Z", "2026-10-18T01:01:00", 1, None):
            with pytest.raises(ValueError):
                _validate_native_producer(run, [job], {**artifacts, name: {"created_at": created}}, cell=cell)


def test_reader_cell_preserves_all_providers_and_is_exclusive_before_preparation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reader = ["--mode", "reader", "--source-root", str(tmp_path)]
    scopes = ["--print-preparation-scopes"]
    cell = ["--reader-cell", CELL]
    for selection in (["--native-cell-union"], cell):
        assert main([*reader, *scopes, *selection]) == 0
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
        "--timeout",
        "600",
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
        for mode in ("original", "handoff", "preflight", "unknown"):
            with pytest.raises(SystemExit) as refusal:
                main(["--mode", mode, "--source-root", str(tmp_path), *args, *cell])
            assert refusal.value.code == 2
        for invalid in (
            ["--reader-cell", "templates/" + CELL],
            ["--reader-cell", "template_absent"],
            ["--reader-cell", ""],
            [*cell, "--reader-cell=" + CELL],
            [*cell, "--mode=reader"],
            [*cell, "--matrix-cell", CELL],
            [*cell, "--native-cell-union"],
            [*cell, "--stage-bundle"],
            [*cell, "--receipt=one"],
            [*cell, "--root-receipt", "two"],
            [*cell, "--auxiliary-receipt", "three"],
            [*cell, "--acceptance-artifact-id", "42"],
            [*cell, "--acceptance-receipt-sha256", "a" * 64],
            ["--help", *cell],
            [*cell, "-h"],
        ):
            with pytest.raises(SystemExit) as refusal:
                main([*reader, *args, *invalid])
            assert refusal.value.code == 2
        assert not list(tmp_path.iterdir())


def test_fixed_reader_cell_accepts_provider_closure_but_no_second_role_or_authority() -> None:
    cell = ("--reader-cell", CELL)
    providers = tuple(item for scope in PUBLIC_PROJECT_NAMES for item in ("--provider-wheel", f"{scope}=/a.whl"))
    assert _reader_values((*cell, *providers))["--reader-cell"] == CELL
    assert _reader_values(("--native-cell-union", "--stage-bundle"))["--stage-bundle"] == "present"
    for invalid in (
        ("--reader-cell", "../" + CELL),
        ("--reader-cell", "template_absent"),
        ("--reader-cell",),
        ("--reader-cell", "--stage-bundle"),
        (*cell, *cell),
        (*cell, "--mode", "reader"),
        (*cell, "--revision", "a" * 40, "--revision", "a" * 40),
        (*cell, "--implementation-input", "/a", "--implementation-input", "/b"),
        (*cell, "--matrix-cell", CELL),
        (*cell, "--receipt", "a"),
        (*cell, "--root-receipt", "b"),
        (*cell, "--auxiliary-receipt", "c"),
        (*cell, "--stage-bundle"),
        (*cell, "--native-cell-union"),
        (*cell, "--acceptance-artifact-id", "12"),
        (*cell, "--acceptance-receipt-sha256", "d" * 64),
        (*cell, "--help"),
        ("--help", *cell),
    ):
        with pytest.raises(ValueError, match="fixed hosted reader"):
            _reader_values(invalid)


def test_reader_targets_bind_each_exact_upload_to_one_successful_job_and_attempt() -> None:
    run: dict[str, Any] = dict(id=11, run_attempt=2, head_sha="b" * 40, repository={"id": 17})
    origin = dict(id=11, repository_id=17, head_repository_id=17, head_sha=run["head_sha"])
    success = dict(status="completed", conclusion="success")
    read = dict(
        **success,
        name="Read one authenticated native Original with the installed SDK",
        started_at="2026-10-18T01:00:01Z",
        completed_at="2026-10-18T01:00:58Z",
    )
    upload = dict(
        **success,
        name="Upload verified reader proof",
        started_at="2026-10-18T01:01:00Z",
        completed_at="2026-10-18T01:01:30Z",
    )
    jobs: list[dict[str, Any]] = []
    artifacts: list[dict[str, Any]] = []
    for number, scope in enumerate(PUBLIC_PROJECT_NAMES, 1):
        cell = scope.removeprefix("templates/")
        jobs.append(
            dict(
                **success,
                id=number,
                name=f"native-reader-cell ({cell})",
                run_id=11,
                run_attempt=2,
                head_sha=run["head_sha"],
                started_at="2026-10-18T01:00:00Z",
                completed_at="2026-10-18T01:02:00Z",
                steps=[read, upload],
            )
        )
        artifacts.append(
            dict(
                id=100 + number,
                name="required-source-reader-cell-" + cell,
                size_in_bytes=321,
                digest="sha256:" + "d" * 64,
                expired=False,
                created_at="2026-10-18T01:01:12Z",
                workflow_run=origin,
            )
        )
    selected = _reader_targets(run, [*jobs, {"name": "unrelated"}], list(reversed(artifacts)))
    assert {scope: row.artifact_id for scope, row in selected.items()} == {
        scope: 100 + number for number, scope in enumerate(PUBLIC_PROJECT_NAMES, 1)
    }
    job, artifact = jobs[0], artifacts[0]
    for changed_jobs, changed_artifacts in (
        (jobs[1:], artifacts),
        (jobs, artifacts[1:]),
        ([job, *jobs], artifacts),
        (jobs, [artifact, *artifacts]),
        ([job, *jobs[:-1]], artifacts),
        (jobs, [artifact, *artifacts[:-1]]),
    ):
        with pytest.raises(ValueError, match="roster"):
            _reader_targets(run, changed_jobs, changed_artifacts)
    for changes in (
        dict(run_id=12),
        dict(run_attempt=1),
        dict(run_attempt=2.0),
        dict(head_sha="c" * 40),
        dict(status="in_progress"),
        dict(conclusion="failure"),
        dict(steps=[read]),
        dict(steps=[read, upload, upload]),
        dict(steps=[upload, read]),
        dict(steps=[dict(read, conclusion="skipped"), upload]),
        dict(steps=[read, dict(upload, status="in_progress")]),
        dict(steps=[dict(read, completed_at="2026-10-18T01:01:01Z"), upload]),
        dict(completed_at="2026-10-18T01:01:20Z"),
    ):
        with pytest.raises(ValueError):
            _reader_targets(run, [dict(job, **changes), *jobs[1:]], artifacts)
    for artifact_changes in (
        dict(expired=True),
        dict(size_in_bytes=MAX_ARCHIVE + 1),
        dict(created_at="2026-10-18T01:00:59Z"),
        dict(created_at="2026-10-18T01:01:31Z"),
        dict(created_at="2026-10-18T01:01:12"),
        dict(workflow_run=dict(origin, id=12)),
        dict(workflow_run=dict(origin, repository_id=99)),
        dict(workflow_run=dict(origin, head_repository_id=99)),
        dict(workflow_run=dict(origin, head_sha="a" * 40)),
    ):
        with pytest.raises(ValueError):
            _reader_targets(run, jobs, [dict(artifact, **artifact_changes), *artifacts[1:]])


def test_reader_archive_requires_exactly_one_bounded_regular_proof() -> None:
    proof = b'{"replay":{}}'

    def archive(
        *names: str, body: bytes = proof, kind: int = stat.S_IFREG, compression: int = zipfile.ZIP_STORED
    ) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as target:
            for name in names:
                entry = zipfile.ZipInfo(name)
                entry.external_attr = kind << 16
                target.writestr(entry, body, compress_type=compression)
        return buffer.getvalue()

    original = archive("reader.json")
    assert _reader_archive(original) == proof
    assert _reader_archive(archive("reader.json", compression=zipfile.ZIP_DEFLATED)) == proof
    for raw in (
        archive(),
        archive("reader.json", "extra.json"),
        archive("subdir/reader.json"),
        archive("reader.json.more").replace(b"reader.json.more", b"reader.json\x00more"),
        archive("reader.json", kind=stat.S_IFLNK),
        archive("reader.json", body=b""),
        archive("reader.json", body=bytes(_MAX_PROOF + 1), compression=zipfile.ZIP_DEFLATED),
        original.replace(b"replay", b"alterd"),
        b"prefix" + original,
        original[:-10],
    ):
        with pytest.raises(ValueError):
            _reader_archive(raw)
    with pytest.raises(ValueError, match="transport bound"):
        _reader_archive(bytes(MAX_ARCHIVE + 1))


def test_reader_replays_charge_one_shared_decode_budget_across_the_complete_roster() -> None:
    origin: dict[str, Any] = dict(
        repository="diagnostic/local", run_id=11, run_attempt=2, revision="b" * 40, source_identity="c" * 64
    )
    packets: dict[str, dict[str, Any]] = {
        scope: {"replay": dict(origin, scope=scope, admitted_occurrences=0, decoded_pixels=0)}
        for scope in PUBLIC_PROJECT_NAMES
    }
    first, second = PUBLIC_PROJECT_NAMES[:2]
    _check_budget(packets, **origin)
    with pytest.raises(ValueError, match="roster"):
        _check_budget({scope: row for scope, row in packets.items() if scope != first}, **origin)
    for changes in (
        dict(scope=second),
        dict(repository="foreign/local"),
        dict(run_id=12),
        dict(run_attempt=1),
        dict(run_attempt=2.0),
        dict(revision="a" * 40),
        dict(source_identity="d" * 64),
        dict(admitted_occurrences=False),
        dict(decoded_pixels=0.0),
        dict(admitted_occurrences=-1),
        dict(admitted_occurrences=1, decoded_pixels=0),
        dict(admitted_occurrences=1, decoded_pixels=MAX_SOURCE_IMAGE_PIXELS + 1),
    ):
        altered = {"replay": dict(packets[first]["replay"], **changes)}
        with pytest.raises(ValueError):
            _check_budget({**packets, first: altered}, **origin)

    # Both cells are individually legal even after either shared limit is exceeded by one.
    packets[first]["replay"].update(
        admitted_occurrences=MAX_SOURCE_IMAGE_OCCURRENCES - 1, decoded_pixels=MAX_SOURCE_DECODED_PIXELS - 2
    )
    packets[second]["replay"].update(admitted_occurrences=1, decoded_pixels=2)
    _check_budget(packets, **origin)
    for extra in (dict(admitted_occurrences=2), dict(decoded_pixels=3)):
        altered = {"replay": dict(packets[second]["replay"], **extra)}
        with pytest.raises(ValueError, match="shared Source"):
            _check_budget({**packets, second: altered}, **origin)


def test_installed_replay_fixes_the_exact_contract_phases_and_independent_run_ids() -> None:
    from infrastructure.reporting.native_oracle_phase_residuals import PHASE_RESIDUAL_SCHEMA
    from infrastructure.reporting.native_reader_matrix import _ROLES, _checked_replay

    source = dict(
        scope=PUBLIC_PROJECT_NAMES[-1],
        revision="a" * 40,
        source_identity="b" * 64,
        original_run_id="1" * 32,
        contract_digest="d" * 64,
        artifacts=[dict(id="manuscript:pdf", format="pdf", path="body.pdf", sha256="e" * 64)],
    )
    graphs = dict(
        schema_version=PHASE_RESIDUAL_SCHEMA,
        scope=source["scope"],
        original_run_id=source["original_run_id"],
        source_binding=[source["revision"], source["source_identity"]],
        artifact_contract_digest=source["contract_digest"],
        original=[],
        reader=[],
    )
    observations = dict.fromkeys((*_ROLES, "office_diagram_cohorts"), "4" * 64)
    passed = dict(
        source,
        observations=observations,
        phases=graphs,
        reader_run_id="2" * 32,
        current_run_id="3" * 32,
        admitted_occurrences=1,
        decoded_pixels=5,
        implementation_sha256="5" * 64,
    )
    _checked_replay(passed, source)
    changed: dict[str, Any]
    for changed in (
        dict(artifacts=[]),
        dict(reader_run_id=source["original_run_id"]),
        dict(reader_run_id="3" * 32),
        dict(phases=dict(graphs, original=[{"reason": "missing sign"}])),
        dict(phases=dict(graphs, reader=[{"reason": "replaced figure"}])),
        dict(scope=PUBLIC_PROJECT_NAMES[0]),
        dict(revision="c" * 40),
        dict(observations=dict(observations, current_native_artifacts="")),
        dict(observations={key: value for key, value in observations.items() if key != "current_pitch_controls"}),
        dict(decoded_pixels=True),
        dict(admitted_occurrences=2.0),
        dict(accepted=True),
    ):
        with pytest.raises(ValueError):
            _checked_replay(dict(passed, **changed), source)


def test_installed_reader_transport_rejects_failed_os_results_and_changed_code(tmp_path: Path) -> None:
    import hashlib
    import time

    from infrastructure.project.public_acceptance_evidence import write_json
    from infrastructure.reporting.native_reader_matrix import _CLOSURE, _RESULT, _sdk_files, seal_reader_cell
    from infrastructure.reporting.native_source_provider_bootstrap import CLOSURE_SCHEMA

    implementation = b'{"files":{"infrastructure/test.py":"held"}}'
    digest = hashlib.sha256(implementation).hexdigest()
    deadline = time.monotonic() + 60
    cell = PUBLIC_PROJECT_NAMES[-1].removeprefix("templates/")
    context: dict[str, Any] = dict(repository="owner/repo", run_id=10, revision="a" * 40, source_identity="b" * 64)
    replay = dict(
        context,
        scope=PUBLIC_PROJECT_NAMES[-1],
        sdk_files_sha256=_sdk_files(implementation),
        implementation_sha256=digest,
    )
    staged = write_json(tmp_path, tmp_path / _RESULT, replay)
    write_json(
        tmp_path,
        tmp_path / _CLOSURE,
        dict(
            schema_version=CLOSURE_SCHEMA,
            status="pass",
            errors=[],
            original_operation_deadline=deadline,
            implementation_bytes=dict(sha256=digest),
        ),
    )
    marker = "installed_reader_sha256=" + staged["sha256"] + "\n"
    passed: dict[str, Any] = dict(accepted=True, timed_out=False, original_exit_code=0, stdout=marker)
    destination = tmp_path / "output/readiness/reader-cell-transport/reader.json"
    for changed in (
        dict(original_exit_code=1),
        dict(original_exit_code=-9),
        dict(original_exit_code=False),
        dict(timed_out=True),
        dict(accepted=False),
        dict(stdout=""),
        dict(stdout=marker * 2),
        dict(stdout=marker + "bad"),
    ):
        with pytest.raises(ValueError):
            seal_reader_cell(
                tmp_path,
                cell=cell,
                deadline=deadline,
                result=dict(passed, **changed),
                implementation=implementation,
                **context,
            )
        assert not destination.exists()
    with pytest.raises(ValueError):
        seal_reader_cell(
            tmp_path, cell=cell, deadline=deadline, result=passed, implementation=implementation + b" ", **context
        )
    assert not destination.exists()
    write_json(tmp_path, tmp_path / _RESULT, dict(replay, admitted_occurrences=0))
    with pytest.raises(ValueError, match="exact pending bytes"):
        seal_reader_cell(
            tmp_path, cell=cell, deadline=deadline, result=passed, implementation=implementation, **context
        )
    assert not destination.exists()


def test_full_workflow_pairs_an_installed_reader_with_each_original_before_packing() -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/platform-required-acceptance.yml").read_bytes())["jobs"]
    original, replay, aggregate = (jobs[name] for name in ("native-original-cell", "native-reader-cell", "complete"))
    assert replay["strategy"] == original["strategy"]
    assert "inputs.diagnostic == ''" in replay["if"] and "inputs.profile == 'full'" in replay["if"]
    assert "native-original-cell" in replay["needs"] and "native-reader-cell" in aggregate["needs"]
    assert "needs.native-reader-cell.result" in str(aggregate["steps"][0])
    reader = next(step for step in replay["steps"] if step.get("id") == "reader")
    assert reader["name"] == "Read one authenticated native Original with the installed SDK"
    assert '--mode reader --reader-cell "${{ matrix.cell }}"' in reader["run"]
    assert "--stage-bundle" not in reader["run"] and "--receipt" not in reader["run"]
    upload = next(step for step in replay["steps"] if step.get("name") == "Upload verified reader proof")
    assert upload["with"]["name"] == "required-source-reader-cell-${{ matrix.cell }}"
    assert upload["with"]["path"].endswith("reader-cell-transport/reader.json")
    assert upload.get("if") is None and upload["with"]["if-no-files-found"] == "error"
    for job in (original, replay, aggregate):
        setup = next(s for s in job["steps"] if s.get("uses") == "./.github/actions/setup-native-installed-readiness")
        assert ("matrix-cell" in setup["with"]) is (job is original)


def test_only_source_enabled_cells_forward_epub_tools_across_hosts(tmp_path: Path) -> None:
    from infrastructure.reporting.native_installed_launcher import _epub_arguments

    for path in ("original", "fresh"):
        jar, java = tmp_path / path / "tool.jar", tmp_path / path / "java"
        expected = ("--epubcheck-jar", str(jar), "--java-executable", str(java))
        assert _epub_arguments(ROOT, None, jar, java) == expected
        for scope in PUBLIC_PROJECT_NAMES:
            config = yaml.safe_load((ROOT / "projects" / scope / "manuscript/config.yaml").read_bytes())
            declared = config.get("render", {}).get("formats", {}).get("epub", False)
            cell = scope.removeprefix("templates/")
            assert _epub_arguments(ROOT, cell, jar, java) == (expected if declared else ())
        with pytest.raises(ValueError):
            _epub_arguments(ROOT, CELL, None, java)
