"""Exercise published and regenerated deliverable separation on physical Git trees."""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

import pytest

from infrastructure.project.public_reference_git import committed_blobs, inventory
from infrastructure.reporting.native_hosted_original_custody import _receive_native_original_file
from infrastructure.reporting.native_hosted_publication import (
    _observed_outputs,
    committed_output,
    exact_aggregate_source,
    exact_source,
    publication_root,
)
from infrastructure.reporting.readiness_receipts import deliverable_identity, source_fingerprint
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from tests.infra_tests.reporting.test_native_installed_preparation_source import _git

SCOPE = "templates/template_code_project"
OUTPUT = f"projects/{SCOPE}/output"
REPORT = f"{OUTPUT}/reports/rendered_provenance.json"
MANUSCRIPT = f"{OUTPUT}/pdf/manuscript.pdf"
EXTRA = f"{OUTPUT}/data/fresh result.json"
AUTHORED = f"projects/{SCOPE}/manuscript/config.yaml"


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
