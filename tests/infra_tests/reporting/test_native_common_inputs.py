"""Original transfer and pipeline bytes must survive the two hosted readback steps."""

from __future__ import annotations

import hashlib
from pathlib import Path
import time
from zipfile import ZipFile

import pytest

from infrastructure.project.auxiliary_matrix_validation import _authenticate_graph
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_portable_output import is_pipeline_output, pipeline_scope
from infrastructure.reporting.native_readiness_input_copy import copy_original_common_readiness
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

READINESS = Path("output/readiness")
CELL = READINESS / "auxiliary-linux/template_code_project"
LANE = CELL / "003"


def _transfer(root: Path) -> tuple[Path, Path, Path]:
    readiness = root / READINESS
    upload = readiness / "export-upload-outputs.json"
    download = readiness / "sandbox-download/source.zip"
    receipt = readiness / "sandbox-transfer/transfer-facts.json"
    download.parent.mkdir(parents=True)
    with ZipFile(download, "x") as archive:
        archive.writestr("README.md", "Root export")
    uploaded = write_json(root, upload, {"artifact-id": "17"})
    retrieved = {
        "path": download.relative_to(root).as_posix(),
        "sha256": hashlib.sha256(download.read_bytes()).hexdigest(),
    }
    write_json(root, receipt, {"upload_outputs_artifact": uploaded, "retrieved_artifact": retrieved})
    return upload, download, receipt


def test_reader_mirror_carries_the_transfer_observations_without_copying_unrelated_files(tmp_path: Path) -> None:
    source, mirror = tmp_path / "source", tmp_path / "mirror"
    source.mkdir()
    mirror.mkdir()
    deadline = time.monotonic() + 30
    copy_original_common_readiness(source, mirror, deadline=deadline)
    paths = _transfer(source)
    (source / READINESS / "unrelated.json").write_bytes(b"{}")
    copy_original_common_readiness(source, mirror, deadline=deadline)
    assert {p.relative_to(mirror) for p in mirror.rglob("*") if p.is_file()} == {p.relative_to(source) for p in paths}
    reader = SnapshotReader(mirror)
    observations = reader.read(paths[2].relative_to(source).as_posix()).json_object()
    for binding in observations.values():
        assert reader.read(binding["path"]).sha256 == binding["sha256"]
    with pytest.raises(ValueError, match="cannot overwrite"):
        copy_original_common_readiness(source, mirror, deadline=deadline)
    assert reader.unchanged()


def test_reader_refuses_missing_substituted_or_multiple_transfer_files(tmp_path: Path) -> None:
    source, mirror = tmp_path / "source", tmp_path / "mirror"
    source.mkdir()
    mirror.mkdir()
    upload, download, _ = _transfer(source)
    deadline = time.monotonic() + 30
    extra = download.with_name("second.zip")
    extra.write_bytes(download.read_bytes())
    with pytest.raises(ValueError, match="single original"):
        copy_original_common_readiness(source, mirror, deadline=deadline)
    extra.unlink()
    download.rename(source / "external.zip")
    download.symlink_to(source / "external.zip")
    with pytest.raises(ValueError, match="single original"):
        copy_original_common_readiness(source, mirror, deadline=deadline)
    upload.unlink()
    with pytest.raises(ValueError, match="upload observation"):
        copy_original_common_readiness(source, mirror, deadline=deadline)
    assert not list(mirror.iterdir())


def test_portable_output_namespace_requires_a_declared_hosted_project_and_canonical_lane(tmp_path: Path) -> None:
    manifest = "portable-pipeline.json"
    leaf = Path("pipeline-outputs/data/result.json")
    assert pipeline_scope(tmp_path, tmp_path / LANE / manifest) == "templates/template_code_project"
    assert is_pipeline_output(tmp_path, tmp_path / LANE / leaf)
    for directory in (
        READINESS / "auxiliary-linux/root/003",
        READINESS / "auxiliary-linux/template_unknown/003",
        READINESS / "native/template_code_project/003",
        CELL / "3",
        CELL / "00x",
        LANE / "nested",
        LANE / "../004",
    ):
        assert pipeline_scope(tmp_path, tmp_path / directory / manifest) is None
        assert not is_pipeline_output(tmp_path, tmp_path / directory / leaf)
    assert not is_pipeline_output(tmp_path, tmp_path / LANE / "pipeline-outputs/../gate.json")


def test_matrix_authenticates_project_json_as_bytes_and_walks_only_receipt_links(tmp_path: Path) -> None:
    deadline = time.monotonic() + 30
    data = tmp_path / LANE / "pipeline-outputs/data"
    array = write_json(tmp_path, data / "compiled_plans.json", [{"stage": 1}])
    # A project may use labels that look like readiness references.
    link = {"path": "output/readiness/foreign.json", "sha256": "a" * 64}
    figure = write_json(tmp_path, data / "native_figure.json", {"png": link})
    report = {"observations": [array, figure]}
    members = {entry["path"]: entry["sha256"] for entry in (array, figure)}
    _authenticate_graph(SnapshotReader(tmp_path), report, CELL, members, deadline)
    binding = write_json(tmp_path, tmp_path / LANE / "facts.json", report)
    for strict in (False, True):
        paths = artifact_graph_paths(
            tmp_path, binding["path"], SnapshotReader(tmp_path), deadline=deadline, strict_bindings=strict
        )
        assert paths == {binding["path"]: binding["sha256"], **members}
    with pytest.raises(ValueError, match="authenticated archive"):
        _authenticate_graph(SnapshotReader(tmp_path), report, CELL, {}, deadline)
    receipt = write_json(tmp_path, tmp_path / LANE / "gate.json", {"nested": link})
    members[receipt["path"]] = receipt["sha256"]
    with pytest.raises(ValueError, match="authenticated archive"):
        _authenticate_graph(SnapshotReader(tmp_path), receipt, CELL, members, deadline)
    (tmp_path / array["path"]).write_bytes(b"[]")
    with pytest.raises(ValueError, match="evidence changed"):
        _authenticate_graph(SnapshotReader(tmp_path), report, CELL, members, deadline)
