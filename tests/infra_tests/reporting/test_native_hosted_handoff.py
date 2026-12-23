"""Real retention clocks and Original evidence paths, without minting launch authority."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_cell_selection import native_cell_directories
from infrastructure.reporting.native_hosted_handoff import (
    NativeHostedHandoff,
    _ReceiptDirectory,
    _require_launch_clocks,
)
from infrastructure.reporting.native_hosted_original_producer import (
    NativeHostedTransportRequest,
    pack_native_hosted_originals,
)
from infrastructure.reporting.native_preflight_budget import WORKER_RETENTION_RESERVE_SECONDS
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _cell(root: Path, position: int) -> tuple[Path, Path]:
    cell = PUBLIC_PROJECT_NAMES[position].split("/")[-1]
    original, transport = native_cell_directories(cell)
    directory = root / original
    directory.mkdir(parents=True, mode=0o700)
    return directory, root / transport


def test_transport_accepts_completed_worker_inside_retention_tail_but_never_renews_parent() -> None:
    # Packing may legitimately happen after the worker clock. Its observed
    # completion must still precede that clock, with the parent clock live.
    worker = time.monotonic() - 0.5
    outer = worker + WORKER_RETENTION_RESERVE_SECONDS
    completed = worker - 1
    _require_launch_clocks(outer, worker, outer, completed)
    for child, provider, observed in (
        (outer, outer, completed),
        (worker - 1, outer, completed),
        (worker, worker, completed),
        (worker, outer + 1, completed),
        (worker, outer, worker),
    ):
        with pytest.raises(ValueError, match="supervised worker"):
            _require_launch_clocks(outer, child, provider, observed)
    with pytest.raises(TimeoutError, match="deadline exhausted"):
        _require_launch_clocks(worker, worker - WORKER_RETENTION_RESERVE_SECONDS, worker, completed)


def test_receipt_binding_refuses_swapped_cells_and_changed_bytes(tmp_path: Path) -> None:
    deadline = time.monotonic() + 30
    directory, _ = _cell(tmp_path, 0)
    sibling, _ = _cell(tmp_path, 1)
    held = _ReceiptDirectory(tmp_path, directory, deadline)
    first = write_json(tmp_path, directory / "receipt.json", {"result": 0})
    second = write_json(tmp_path, sibling / "receipt.json", {"result": 0})
    assert first["sha256"] == second["sha256"]
    actual = held.read(SnapshotReader(tmp_path), first, deadline)
    assert actual.path == directory / "receipt.json" and actual.sha256 == first["sha256"]
    with pytest.raises(ValueError, match="just-written Original receipt"):
        held.read(SnapshotReader(tmp_path), second, deadline)
    write_json(tmp_path, directory / "receipt.json", {"result": 1})
    with pytest.raises(ValueError, match="just-written Original receipt"):
        held.read(SnapshotReader(tmp_path), first, deadline)


def test_receipt_directory_replacement_refused_even_for_identical_bytes(tmp_path: Path) -> None:
    deadline = time.monotonic() + 30
    directory, _ = _cell(tmp_path, 0)
    held = _ReceiptDirectory(tmp_path, directory, deadline)
    first = write_json(tmp_path, directory / "receipt.json", {"result": 0})
    directory.rename(directory.with_name("replaced"))
    directory.mkdir(mode=0o700)
    assert write_json(tmp_path, directory / "receipt.json", {"result": 0}) == first
    with pytest.raises(ValueError, match="changed physical identity"):
        held.read(SnapshotReader(tmp_path), first, deadline)


def test_transport_request_and_decoded_receipt_cannot_replace_live_supervision(tmp_path: Path) -> None:
    deadline = time.monotonic() + 30
    directory, target = _cell(tmp_path, 0)
    selection = (PUBLIC_PROJECT_NAMES[0],)
    request = NativeHostedTransportRequest(target, "docxology/template", 1)
    binding = write_json(tmp_path, directory / "receipt.json", {"selected_projects": list(selection)})
    decoded = SnapshotReader(tmp_path).read(binding["path"]).json_object()
    with pytest.raises(ValueError, match="live Source producer"):
        NativeHostedHandoff(decoded, selection, [], request, directory=directory, deadline=deadline)
    with pytest.raises(ValueError, match="genuine Original handoff"):
        pack_native_hosted_originals(
            decoded, {}, request, deadline=deadline, receipt_binding=binding, handoff=decoded, held_bindings={}
        )
    assert not target.exists()
