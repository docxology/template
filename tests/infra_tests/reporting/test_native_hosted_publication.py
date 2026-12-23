"""Exercise published and regenerated deliverable separation on physical Git trees."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.project.public_acceptance_auxiliary_pipeline import (
    SCHEMA,
    _checked_pipeline_links,
    portable_pipeline_links,
)
from infrastructure.project.public_reference_git import committed_blobs, inventory
from infrastructure.reporting.native_hosted_original_custody import _receive_native_original_file
from infrastructure.reporting.native_hosted_publication import (
    _observed_outputs,
    committed_output,
    exact_aggregate_source,
    exact_source,
    publication_root,
)
from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
from infrastructure.reporting.readiness_receipts import deliverable_identity, source_fingerprint
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from tests.infra_tests.reporting.test_native_installed_preparation_source import _git

SCOPE = "templates/template_code_project"
OUTPUT = f"projects/{SCOPE}/output"
REPORT = f"{OUTPUT}/reports/rendered_provenance.json"
MANUSCRIPT = f"{OUTPUT}/pdf/manuscript.pdf"
EXTRA = f"{OUTPUT}/data/fresh result.json"
AUTHORED = f"projects/{SCOPE}/manuscript/config.yaml"
CELL = Path("output/readiness/auxiliary-linux/template_code_project/003")


def _checkout(tmp_path: Path) -> tuple[Path, Path, str]:
    root = (tmp_path / "source").resolve()
    mirror = tmp_path.resolve() / "mirror"
    root.mkdir()
    _git(root, "init")
    for name in (REPORT, AUTHORED, MANUSCRIPT):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"published\n")
    _git(root, "add", "--", REPORT, MANUSCRIPT, AUTHORED)
    _git(root, "commit", "-m", "Retain publication")
    commit = _git(root, "rev-parse", "HEAD").decode().strip()
    _git(root, "clone", "--no-local", str(root), str(mirror))
    assert exact_source(root, commit) and exact_aggregate_source(mirror, commit, None)
    return root, mirror, commit


def _binding(data: bytes) -> tuple[str, int]:
    return hashlib.sha256(data).hexdigest(), len(data)


def test_volatile_report_needs_exact_raw_commit_before_replacement(tmp_path: Path) -> None:
    source, mirror, commit = _checkout(tmp_path)
    blobs = committed_blobs(inventory(source, commit, time.monotonic() + 60))
    assert committed_output(source, AUTHORED, blobs[AUTHORED]) is None
    assert committed_output(source, EXTRA, None) is None
    assert committed_output(source, REPORT, blobs[REPORT]) == b"published\n"
    with pytest.raises(ValueError, match="committed publication"):
        committed_output(source, REPORT, blobs[MANUSCRIPT])
    (source / REPORT).write_bytes(b"changed after checkout\n")
    with pytest.raises(ValueError, match="committed publication"):
        committed_output(source, REPORT, blobs[REPORT])
    assert (mirror / REPORT).read_bytes() == b"published\n"


def test_regenerated_outputs_are_independent_of_the_published_fingerprint(tmp_path: Path) -> None:
    source, mirror, commit = _checkout(tmp_path)
    deadline = time.monotonic() + 60
    blobs = committed_blobs(inventory(source, commit, deadline))
    assert blobs == committed_blobs(inventory(mirror, commit, deadline))
    assert publication_root(SnapshotReader(mirror)) == mirror
    publication = source_fingerprint(source)
    assert source_fingerprint(mirror) == publication
    retained = {}
    for name in (REPORT, MANUSCRIPT, EXTRA):
        body = ("regenerated " + name).encode()
        published = committed_output(source, name, blobs.get(name))
        _receive_native_original_file(mirror, name, body, published_snapshot=published)
        retained[name] = _binding(body)
    assert source_fingerprint(mirror) != publication == source_fingerprint(source)
    assert deliverable_identity(source, SCOPE) != deliverable_identity(mirror, SCOPE)
    assert exact_source(source, commit) and not exact_aggregate_source(mirror, commit, None)
    held = _observed_outputs(mirror, blobs, retained, deadline)
    assert set(held) == set(retained)
    assert held == _observed_outputs(mirror, blobs, retained, deadline)
    (mirror / REPORT).write_bytes(b"other analysis\n")
    with pytest.raises(ValueError, match="authenticated Original"):
        _observed_outputs(mirror, blobs, retained, deadline)


@pytest.mark.parametrize("case", ["authored", "extra", "staged", "deleted", "executable", "unrelated"])
def test_publication_diff_refuses_unowned_mirror_drift(tmp_path: Path, case: str) -> None:
    source, mirror, commit = _checkout(tmp_path)
    deadline = time.monotonic() + 60
    blobs = committed_blobs(inventory(source, commit, deadline))
    name = {"authored": AUTHORED, "extra": EXTRA, "unrelated": "untracked.txt"}.get(case, REPORT)
    body = b"unrelated\n"
    path = mirror / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    if case == "staged":
        _git(mirror, "add", "--", name)
    if case == "deleted":
        path.unlink()
    if case == "executable":
        path.chmod(0o755)
    retained = {} if case == "extra" else {name: _binding(body)}
    with pytest.raises(ValueError, match="native mirror"):
        _observed_outputs(mirror, blobs, retained, deadline)
    assert exact_source(source, commit)
    assert not exact_aggregate_source(mirror, commit, None)


def _pipeline(source: Path, mirror: Path) -> dict[str, Any]:
    before = []
    for label in _git(source, "ls-files", "-z", "--", OUTPUT).decode().rstrip("\0").split("\0"):
        before.append(
            {
                "relative": label.removeprefix(OUTPUT + "/"),
                "source_binding": {"path": label, "sha256": _binding((source / label).read_bytes())[0]},
            }
        )
    relative = "data/fresh result.json"
    retained = CELL / "pipeline-outputs" / relative
    (mirror / retained).parent.mkdir(parents=True)
    body = json.dumps([before[0]["source_binding"]]).encode()
    (mirror / retained).write_bytes(body)
    binding = {"path": retained.as_posix(), "sha256": _binding(body)[0]}
    return {
        "schema_version": SCHEMA,
        "scope": SCOPE,
        "output_before": before,
        "output_after": [{"relative": relative, "sha256": binding["sha256"], "binding": binding}],
    }


@pytest.mark.parametrize("strict", [False, True])
def test_portable_pipeline_only_detaches_verified_publication_links(tmp_path: Path, strict: bool) -> None:
    source, mirror, commit = _checkout(tmp_path)
    deadline = time.monotonic() + 60
    reference = inventory(source, commit, deadline)
    custody = _pipeline(source, mirror)
    (mirror / MANUSCRIPT).write_bytes(b"regenerated\n")
    (mirror / REPORT).write_bytes(b"fresh provenance\n")
    digest, size = _binding((mirror / REPORT).read_bytes())
    custody["additional_binding"] = {"path": REPORT, "sha256": digest, "bytes": size}
    owner = (CELL / "portable-pipeline.json").as_posix()
    (mirror / owner).write_text(json.dumps(custody))

    def graph(label: str) -> dict[str, str]:
        return artifact_graph_paths(mirror, label, SnapshotReader(mirror), deadline=deadline, strict_bindings=strict)

    # A plain reader has no authority to redirect stale inputs to another checkout.
    ordinary = SnapshotReader(mirror)
    with pytest.raises(ValueError, match="published bytes"):
        portable_pipeline_links(SCOPE, mirror / owner, custody, ordinary)
    with pytest.raises(ValueError, match="differ"):
        graph(owner)
    publication = SnapshotReader(source, operation_deadline=deadline)
    links = _checked_pipeline_links(SCOPE, CELL, custody, publication, reference)
    assert set(publication.snapshots) == {source / MANUSCRIPT, source / REPORT}
    assert publication.unchanged()
    assert set(links) == set(custody) - {"output_before"}
    receipt = "output/readiness/remaining.json"
    (mirror / receipt).write_text(json.dumps(links))
    output = links["output_after"][0]["binding"]
    assert graph(receipt) == {receipt: _binding((mirror / receipt).read_bytes())[0], output["path"]: output["sha256"]}
    links["additional_binding"]["bytes"] += 1
    (mirror / receipt).write_text(json.dumps(links))
    with pytest.raises(ValueError, match="size"):
        graph(receipt)
    (source / MANUSCRIPT).write_bytes(b"published\n")
    assert not publication.unchanged()


def test_portable_baseline_requires_the_complete_ordered_commit_and_matching_bytes(tmp_path: Path) -> None:
    source, mirror, commit = _checkout(tmp_path)
    reference = inventory(source, commit, time.monotonic() + 60)
    custody = _pipeline(source, mirror)
    first, second = custody["output_before"]
    for rows in (
        [first],
        [first, first],
        [second, first],
        [first, {**second, "relative": "reports/./rendered_provenance.json"}],
        [first, {**second, "source_binding": first["source_binding"]}],
        [first, {**second, "source_binding": {**second["source_binding"], "bytes": 10}}],
        [first, {**second, "other": first["source_binding"]}],
    ):
        with pytest.raises(ValueError, match="portable pipeline"):
            _checked_pipeline_links(SCOPE, CELL, {**custody, "output_before": rows}, SnapshotReader(source), reference)
    (source / MANUSCRIPT).write_bytes(b"mutated\n")
    first["source_binding"]["sha256"] = _binding((source / MANUSCRIPT).read_bytes())[0]
    with pytest.raises(ValueError, match="published bytes"):
        _checked_pipeline_links(SCOPE, CELL, custody, SnapshotReader(source), reference)


def test_portable_outputs_require_exact_cell_and_relative_labels(tmp_path: Path) -> None:
    source, mirror, commit = _checkout(tmp_path)
    reference = inventory(source, commit, time.monotonic() + 60)
    custody = _pipeline(source, mirror)
    row = custody["output_after"][0]
    for alias in ("", ".", "/data", "C:/d", "out/../a", "out/./a", "out//a", "out\\a", "out/a/"):
        row["relative"] = alias
        row["binding"]["path"] = (CELL / "pipeline-outputs" / alias).as_posix()
        with pytest.raises(ValueError, match="canonical relative"):
            _checked_pipeline_links(SCOPE, CELL, custody, SnapshotReader(source), reference)
    row["relative"] = "data/file"
    row["binding"]["path"] = (CELL.parent / "004/pipeline-outputs/data/file").as_posix()
    with pytest.raises(ValueError, match="retained path"):
        _checked_pipeline_links(SCOPE, CELL, custody, SnapshotReader(source), reference)
