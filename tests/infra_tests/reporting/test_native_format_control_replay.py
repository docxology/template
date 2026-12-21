"""Actual portable custody and source fixture controls; no simulated native passes."""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from io import BytesIO
from pathlib import Path
from typing import Any
import zipfile

import pytest

from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record, parse_native_bytes
from infrastructure.reporting.native_format_control_replay import (
    SCHEMA,
    _check_fixture,
    _closure,
    _current_fixture,
    _office_members,
    validate_format_controls,
)
from infrastructure.reporting.native_projection_checks import PROJECTION_CONTROL_CODES, projection_control_fixture
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

UNADMITTED = "externally admitted source and original launch custody"


def test_current_source_projection_fixtures_exact_repeat_and_real_parse() -> None:
    for name in PROJECTION_CONTROL_CODES:
        first, pages = projection_control_fixture(name)
        second, repeated = projection_control_fixture(name)
        assert first == second and pages == repeated
        parsed = parse_native_bytes("pdf", first)
        assert parsed["pages"] == 1
    assert projection_control_fixture("changed-number")[0] != projection_control_fixture("baseline")[0]
    with pytest.raises(ValueError):
        projection_control_fixture("unknown")


def test_original_executable_deleted_portable_actual_tool_closure(tmp_path: Path) -> None:
    """A relocated closure walks to its nested tool but never self-authorizes it.

    Admission of the original tool receipt needs the externally held original
    launch custodian; a bare relocated reader refuses even unchanged DATA.
    """
    producer = tmp_path / "producer"
    directory = producer / "output/readiness/controls"
    directory.mkdir(parents=True)
    executable = producer / "tool/native-fixture"
    executable.parent.mkdir()
    executable.write_text(f"#!/bin/sh\nexec '{sys.executable}' -I -c 'print(42)'\n")
    executable.chmod(0o700)
    env = {**os.environ, "PATH": str(executable.parent) + os.pathsep + os.environ.get("PATH", "")}
    result = native_tool_record(
        producer,
        directory,
        "native-fixture",
        [],
        env=env,
        deadline=time.monotonic() + 20,
        run_id="actual-control-custody",
        purpose="fixture",
    )
    assert result["exit_code"] == result["original_exit_code"] == 0
    reader_root = tmp_path / "reader"
    shutil.copytree(producer, reader_root)
    shutil.rmtree(producer)
    relocated = reader_root / "output/readiness/controls"
    assert not executable.exists()
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        _closure(result["artifact"], SnapshotReader(reader_root), relocated, "actual-control-custody")
    path = reader_root / result["artifact"]["path"]
    original = json.loads(path.read_text())
    # Receipt DATA checked before custody is consulted is refused for its own
    # reason, never merely by the custody refusal that also refuses genuine DATA.
    for change, run_id, reason in (
        ({"unknown": True}, "actual-control-custody", "exact shared original receipt fields"),
        (
            {"executable_observation_after": {**original["executable_observation_after"], "sha256": "e" * 64}},
            "actual-control-custody",
            "original executable observation changed",
        ),
        ({}, "different-run", "command/run/outcome differs"),
    ):
        binding = write_json(reader_root, path, {**original, **change})
        with pytest.raises(ValueError, match=reason) as refused:
            _closure(binding, SnapshotReader(reader_root), relocated, run_id)
        assert not isinstance(refused.value, ProjectionSourceUnsupported)
    # The custody diagnostic is compared only after original launch custody
    # admits the receipt. Here the changed diagnostic fails closed at that gate;
    # its DATA predicate is tested separately below without native admission.
    binding = write_json(reader_root, path, {**original, "diagnostic": "custody lost"})
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        _closure(binding, SnapshotReader(reader_root), relocated, "actual-control-custody")


def test_changed_custody_diagnostic_rejection_needs_original_launch_custody(tmp_path: Path) -> None:
    """Real process candidate DATA checks the predicate without granting custody."""
    from infrastructure.reporting.native_format_control_replay import _validate_control_candidate_run_diagnostic

    directory = tmp_path / "output/readiness/controls"
    directory.mkdir(mode=0o700, parents=True)
    result = native_tool_record(
        tmp_path,
        directory,
        sys.executable,
        ["-I", "-c", "print(42)"],
        env=os.environ.copy(),
        deadline=time.monotonic() + 20,
        run_id="actual-control-custody",
        purpose="fixture",
    )
    assert result["exit_code"] == result["original_exit_code"] == 0
    raw = SnapshotReader(tmp_path).read(result["artifact"]["path"]).json_object()
    assert raw["stdout"] == "42\n"
    _validate_control_candidate_run_diagnostic(raw, "actual-control-custody")
    for changed, run_id in (({**raw, "diagnostic": "custody lost"}, "actual-control-custody"), (raw, "different-run")):
        with pytest.raises(ValueError, match="run or custody diagnostic changed") as refused:
            _validate_control_candidate_run_diagnostic(changed, run_id)
        assert not isinstance(refused.value, ProjectionSourceUnsupported)
    binding = write_json(tmp_path, tmp_path / result["artifact"]["path"], {**raw, "diagnostic": "custody lost"})
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        _closure(binding, SnapshotReader(tmp_path), directory, "actual-control-custody")


def test_source_suite_cannot_be_missing_duplicate_unknown_or_bare_pass(tmp_path: Path) -> None:
    from infrastructure.reporting.native_office_observer import OFFICE_CONTROL_CODES

    directory = tmp_path / "output/readiness/controls"
    directory.mkdir(parents=True)
    kwargs: dict[str, Any] = {
        "run_id": "a" * 32,
        "custody": {},
        "runtime": {},
        "versions": {},
        "deadline": time.monotonic() + 20,
        "original_deadline": 100.0,
        "env": os.environ.copy(),
    }
    for raw in (
        {"schema_version": SCHEMA},
        {"schema_version": SCHEMA, "docx": []},
        {"schema_version": SCHEMA, "docx": [{"name": "baseline"}] * 7},
        {"schema_version": SCHEMA, "docx": [], "passed": True},
    ):
        with pytest.raises(ValueError):
            validate_format_controls(raw, ("docx",), SnapshotReader(tmp_path), directory, **kwargs)

    # A complete legacy roster cannot stand in for a sealed child. Even all
    # six artifact fields do not let a bare reader mint launch authority.
    binding = write_json(tmp_path, directory / "observation.json", {"status": "pass"})
    records = [
        {
            "name": name,
            "process_artifact": binding,
            "artifact": binding,
            "original_exit_code": int(code is not None),
        }
        for name, code in OFFICE_CONTROL_CODES.items()
    ]
    for roster, error, reason in (
        ([{**record, "kind": "docx"} for record in records], ValueError, "malformed native control fields"),
        (
            [{**record, "specification_artifact": binding, "closure_artifact": binding} for record in records],
            ProjectionSourceUnsupported,
            UNADMITTED,
        ),
    ):
        with pytest.raises(error, match=reason):
            validate_format_controls(
                {"schema_version": SCHEMA, "docx": roster},
                ("docx",),
                SnapshotReader(tmp_path),
                directory,
                scope="templates/template_template",
                **kwargs,
            )
    with pytest.raises(ValueError, match="current reader's live Source owner"):
        with _current_fixture(SnapshotReader(tmp_path), time.monotonic() + 20):
            pytest.fail("unadmitted control reconstruction")


def test_office_exact_member_identity_preserves_content_changes() -> None:
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("word/document.xml", b"actual member")
    assert _office_members(stream.getvalue()) == {"word/document.xml": b"actual member"}
    with pytest.warns(UserWarning):
        with zipfile.ZipFile(stream, "a") as archive:
            archive.writestr("word/document.xml", b"changed member")
    with pytest.raises(ValueError):
        _office_members(stream.getvalue())


def test_actual_pandoc_deterministic_clock_preserves_every_docx_member(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_control_replay import _fixture_tools
    from infrastructure.reporting.native_office_observer import reconstruct_office_control_fixture

    env = {**os.environ, "SOURCE_DATE_EPOCH": "1700000000"}
    observed = []
    for name in ("original", "separate-reader"):
        root = tmp_path / name
        directory = root / "output/readiness/fixture"
        directory.mkdir(parents=True)
        content, contract, pages, tool = reconstruct_office_control_fixture(
            root, directory, "docx", "baseline", env=env, deadline=time.monotonic() + 30, run_id=name
        )
        assert tool is not None and tool["exit_code"] == tool["original_exit_code"] == 0
        assert contract is not None and not pages
        reader = SnapshotReader(root)
        retained = reader.read(tool["artifact"]["path"])
        assert retained.path == directory / "docx-control-producer.json"
        assert retained.json_object()["owner_pid"] == os.getpid()
        specification = {
            "kind": "docx",
            "name": "baseline",
            "directory": directory.relative_to(root).as_posix(),
            "expected_exit": 0,
            "epub_arguments": [],
        }
        raw = {
            "kind": "docx",
            "schema_version": "template-native-office-valid-control-v1",
            "name": "baseline",
            "expected_code": None,
        }
        with pytest.raises(ValueError, match="exact artifact binding"):
            _check_fixture(tool, raw, specification, "docx", "baseline", None, reader, {})
        raw["producer_artifact"] = tool["artifact"]
        _check_fixture(tool, raw, specification, "docx", "baseline", None, reader, {})
        with pytest.raises(ValueError, match="another original child"):
            _check_fixture(
                tool, raw, {**specification, "directory": "another-child"}, "docx", "baseline", None, reader, {}
            )
        with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
            _closure(raw, reader, directory, name)
        # A syntactically valid tool from this run still needs membership in
        # this particular child's signed closure, even after reconstruction.
        empty = _closure({}, reader, directory, name)
        command = retained.json_object()["command"][1:]
        request = (tool["artifact"], "pandoc", "docx-control-producer", command)
        with pytest.raises(ValueError, match="authenticated child roster"):
            _fixture_tools(reader, name, empty, request)
        with pytest.raises(ValueError, match="command/run/outcome"):
            _fixture_tools(reader, name, empty, (*request[:3], command[:-1]))
        observed.append(_office_members(content))
    assert observed[0] == observed[1]
    assert b"2023-11-14T22:13:20Z" in observed[0]["docProps/core.xml"]


def test_all_epub_source_fixtures_have_exact_deterministic_archive_bytes(tmp_path: Path) -> None:
    from infrastructure.reporting.native_epub_observer import EPUB_CONTROL_CODES, epub_control_bytes

    for name in EPUB_CONTROL_CODES:
        first, chapters = epub_control_bytes(name)
        second, repeated = epub_control_bytes(name)
        assert first == second and chapters == repeated
        parse_native_bytes("epub", first)
        with zipfile.ZipFile(BytesIO(first)) as archive:
            assert all(info.date_time == (2020, 1, 1, 0, 0, 0) for info in archive.infolist())
    assert epub_control_bytes("changed-number")[0] != epub_control_bytes("baseline")[0]

    arguments = [
        "--epubcheck-jar",
        "/engine/check.jar",
        "--java-executable",
        "/runtime/bin/java",
        "--frozen-engine",
        "/producer/output/readiness/controls/epubcheck-engine",
    ]
    specification = {"kind": "epub", "name": "baseline", "expected_exit": 0, "epub_arguments": arguments}
    payload = {
        "schema_version": "template-native-epub-valid-control-v1",
        "name": "baseline",
        "expected_code": None,
        "conversion": {
            "engine": {"jar": arguments[1], "java": arguments[3]},
            "consumed_jar": {"path": "output/readiness/controls/epubcheck-engine/check.jar"},
        },
    }
    reader = SnapshotReader(tmp_path)
    _check_fixture(
        {"original_exit_code": 0}, payload, specification, "epub", "baseline", None, reader, {"root": "/producer"}
    )
    for index in (1, 3, 5):
        changed = arguments.copy()
        changed[index] += "-stale"
        with pytest.raises(ValueError, match="original engine arguments differ"):
            _check_fixture(
                {"original_exit_code": 0},
                payload,
                {**specification, "epub_arguments": changed},
                "epub",
                "baseline",
                None,
                reader,
                {"root": "/producer"},
            )


def test_child_file_identity_and_directory_stay_held_through_later_controls(tmp_path: Path) -> None:
    """Derived filenames need the same lasting custody as explicit JSON links."""
    from infrastructure.reporting.native_hosted_bindings import held_native_bindings

    directory = tmp_path / "output/readiness/controls/docx-control-0"
    directory.mkdir(parents=True)
    fixture = directory / "fixture.md"
    fixture.write_text("Measured offset −2 mV.\n")
    label = fixture.relative_to(tmp_path).as_posix()
    child = SnapshotReader(tmp_path)
    captured = child.read(label)
    child.hold_exact_directory(captured)
    parent = SnapshotReader(tmp_path)
    parent.retain_child_snapshots(child)
    assert held_native_bindings(parent, deadline=time.monotonic() + 10)[label] == (
        captured.sha256,
        len(captured.content),
    )
    assert parent.native_operation is None and parent.native_control_operation is None
    (directory / "unexpected.md").write_text("extra input\n")
    assert not parent.unchanged()
    (directory / "unexpected.md").unlink()
    child = SnapshotReader(tmp_path)
    child.read(label)
    parent = SnapshotReader(tmp_path)
    parent.retain_child_snapshots(child)
    replacement = tmp_path / "replacement"
    replacement.write_bytes(fixture.read_bytes())
    replacement.replace(fixture)
    assert not parent.unchanged()
    with pytest.raises(ValueError, match="changed or foreign"):
        parent.retain_child_snapshots(child)
    another = SnapshotReader(tmp_path)
    another.read(label)
    with pytest.raises(ValueError, match="disagree"):
        parent.retain_child_snapshots(another)


def test_epub_shared_jar_and_linux_runtime_have_distinct_confined_roles(tmp_path: Path) -> None:
    """Exercise transport coordinates only. A bundle cannot grant tool custody."""
    import hashlib
    from infrastructure.project.native_linux_calibre_custody import SCHEMA as LINUX_CALIBRE
    from infrastructure.reporting.native_format_acceptance_contracts import shared_epub_engine_label

    run_id = "a" * 32
    scope = "templates/template_template"
    directory = Path("output/readiness/original") / scope
    leaf = tmp_path / directory / "epub-control-0"
    leaf.mkdir(parents=True)
    label = "output/readiness/original/epubcheck-engine"
    assert shared_epub_engine_label(directory, scope, label) == label
    with pytest.raises(ValueError, match="different Original directory"):
        shared_epub_engine_label(directory, scope, label.replace("original", "other"))
    jar = tmp_path / label / "check.jar"
    jar.parent.mkdir()
    with zipfile.ZipFile(jar, "w") as archive:
        archive.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\r\n\r\n")
    digest = hashlib.sha256(jar.read_bytes()).hexdigest()
    main = {"path": jar.relative_to(tmp_path).as_posix(), "sha256": digest}
    inventory = [{"category": "epubcheck-bundle", "path": jar.name, "sha256": digest, "bytes": jar.stat().st_size}]
    manifest = tmp_path / "output/readiness/native-reader-runtimes" / run_id / f"{digest}.json"
    manifest.parent.mkdir(parents=True)
    runtime = write_json(tmp_path, manifest, {"schema_version": LINUX_CALIBRE, "digest": digest})
    conversion: dict[str, Any] = {
        "schema_version": "template-native-epub-reader-v3",
        "engine": {"jar": "/engine/check.jar", "files": inventory},
        "consumed_jar": main,
        "consumed_jars": [dict(main)],
        "reader_runtime_before": runtime,
        "reader_runtime_after": dict(runtime),
    }
    from infrastructure.reporting.native_format_control_replay import _shared_fixture_members

    raw = {"schema_version": "template-native-epub-valid-control-v1", "conversion": conversion}
    reader = SnapshotReader(tmp_path)
    assert len(_shared_fixture_members(raw, reader, run_id, label)) == 4
    assert set(reader.snapshots) == {jar, manifest} and reader.unchanged()
    with pytest.raises(ValueError, match="another platform, format or run"):
        _shared_fixture_members(raw, reader, "b" * 32, label)
    with pytest.raises(ValueError, match="bundle roster"):
        _shared_fixture_members(raw, reader, run_id, label.replace("original", "other"))
    changed = {**raw, "conversion": {**conversion, "consumed_jars": [main, main]}}
    with pytest.raises(ValueError, match="bundle roster"):
        _shared_fixture_members(changed, reader, run_id, label)
    jar.write_bytes(b"changed")
    with pytest.raises(ValueError, match="bytes differ"):
        _shared_fixture_members(raw, SnapshotReader(tmp_path), run_id, label)
