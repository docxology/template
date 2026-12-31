"""Local, pre-launch SIA contracts, independent of Docker and Ollama."""

import json
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from template_sia.loop.approval import APPROVAL_SCHEMA, validate_approval_contract
from template_sia.loop.live_proposals import ProposalSettings, request_proposal, run_live_proposals
from template_sia.loop.loop_config import load_sia_settings
from template_sia.loop.proposal_domain import LiveCapabilityBlocked, LiveProposalFailed, score_predictions
from template_sia.loop.proposal_sandbox import run_target
from template_sia.loop.proposal_transport import ollama_generate
from template_sia.loop.proposal_watchdog import ControllerHeartbeat


@pytest.mark.parametrize(
    ("settings", "exception", "status", "message"),
    [
        (ProposalSettings(" ", ""), LiveCapabilityBlocked, "blocked", "explicitly selected"),
        (ProposalSettings("local", ""), LiveCapabilityBlocked, "blocked", "pinned local"),
        (ProposalSettings("local", "python:latest"), ValueError, "failed", "immutable"),
        (ProposalSettings("local", "", run_timeout_sec=45), LiveCapabilityBlocked, "blocked", "cleanup allowance"),
    ],
)
def test_failed_preflight_records_reason_without_applying_source(tmp_path, settings, exception, status, message):
    directory = tmp_path / "output" / "run"
    with pytest.raises(exception, match=message):
        run_live_proposals(tmp_path, directory, settings)
    receipt = directory / "live_proposal_receipt.json"
    assert list(directory.iterdir()) == [receipt]
    result = json.loads(receipt.read_text(encoding="utf-8"))
    assert result["status"] == status and message in result["diagnostic"]
    assert result["elapsed_sec"] >= 0 and result["generations"] == []
    assert result["production_source_applied"] is False
    assert result["rollback_verified"] is False


def test_preflight_rejects_escaped_or_reused_output(tmp_path: Path) -> None:
    out = tmp_path / "output"
    out.mkdir()
    (out / "escape").symlink_to(tmp_path, target_is_directory=True)
    settings = ProposalSettings("", "")
    with pytest.raises(ValueError, match="confined"):
        run_live_proposals(tmp_path, out / "escape" / "private", settings)
    assert not (tmp_path / "private").exists()
    receipt = out / "live_proposal_receipt.json"
    receipt.write_bytes(b"prior evidence")
    with pytest.raises(ValueError, match="already exists"):
        run_live_proposals(tmp_path, out, settings)
    assert receipt.read_bytes() == b"prior evidence"


@pytest.mark.parametrize("timeout", [False, 0, 61])
def test_invalid_deadline_rejected_before_workspace_creation(tmp_path, timeout):
    directory = tmp_path / "output"
    with pytest.raises(ValueError, match="target timeout"):
        run_target("", "", "", (), directory, timeout)
    assert not directory.exists()


@pytest.mark.parametrize("obstruct", [False, True])
def test_controller_heartbeat_progress_and_write_failure(tmp_path: Path, obstruct: bool) -> None:
    heartbeat = ControllerHeartbeat(tmp_path)
    assert heartbeat.path.read_bytes() == b"0"
    if obstruct:
        heartbeat.path.with_suffix(".next").mkdir()
    heartbeat.start()
    try:
        deadline = time.monotonic() + 5
        while heartbeat.thread.is_alive() and heartbeat.path.read_bytes() == b"0" and time.monotonic() < deadline:
            heartbeat.thread.join(timeout=0.05)
        if obstruct:
            assert not heartbeat.thread.is_alive()
            assert heartbeat.path.read_bytes() == b"0"
        else:
            assert int(heartbeat.path.read_bytes()) > 0
    finally:
        heartbeat.stop()
    assert not heartbeat.thread.is_alive()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("task_name", " "),
        ("run_id", 0),
        ("max_generations", -1),
        ("target_timeout_sec", 0),
        ("approval_mode", "implicit"),
        ("live", "maybe"),
        ("live", 1),
    ],
)
def test_invalid_loop_config_reports_field(tmp_path, field, value):
    config = tmp_path / "manuscript" / "config.yaml"
    config.parent.mkdir()
    config.write_text(json.dumps({"project_config": {"sia": {field: value}}}), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"sia\.{field}"):
        load_sia_settings(tmp_path)


def test_string_opt_in_is_distinct_from_approval(tmp_path: Path) -> None:
    config = tmp_path / "manuscript" / "config.yaml"
    config.parent.mkdir()
    config.write_text('project_config:\n  sia:\n    live: " ON "\n', encoding="utf-8")
    settings = load_sia_settings(tmp_path)
    assert settings.live and settings.approval_mode == "fixture_replay"


def test_approval_claims_require_matching_evidence() -> None:
    fixture = {"schema_version": APPROVAL_SCHEMA, "mode": "fixture_replay"}
    assert not validate_approval_contract(fixture)
    for change in (
        {"approval_status": "approved"},
        {"schema_version": ""},
        {"approval_status": "ok"},
        {"mode": "auto"},
    ):
        assert validate_approval_contract(fixture | change)
    proposal = fixture | {
        "mode": "live_proposal",
        "sandbox_root": "output/test",
        "diff_sha256": "a" * 64,
        "rollback_sha256": "b" * 64,
        "approval_status": "pending",
    }
    assert not validate_approval_contract(proposal)
    approved = proposal | {"approval_status": "approved"}
    assert validate_approval_contract(approved) == ("approved live proposals require an approval_receipt_id",)
    assert not validate_approval_contract(approved | {"approval_receipt_id": "review-1"})


def test_score_uses_all_labelled_predictions(tmp_path: Path) -> None:
    rows = ({"id": "1", "label": "positive"}, {"id": "2", "label": "negative"})
    predictions = tmp_path / "predictions.csv"
    predictions.write_text("id,label\n2,negative\n1,negative\n", encoding="utf-8")
    assert score_predictions(rows, predictions) == 0.5


def test_empty_model_rejected_before_inventory_request() -> None:
    with pytest.raises(ValueError, match="nonempty selected model"):
        ollama_generate("http://127.0.0.1", {"model": " "})


def test_target_launch_failure_cannot_certify_cleanup(tmp_path: Path) -> None:
    client = tmp_path / "vanished-client"
    directory = tmp_path / "evidence"
    rows = ({"id": "1", "feature_0": "0.1", "label": "negative"},)
    with pytest.raises((FileNotFoundError, LiveProposalFailed)):
        run_target(str(client), "sha256:" + "0" * 64, "", rows, directory, 5)
    record = json.loads((directory / "execution.json").read_text(encoding="utf-8"))
    assert record["status"] in {"launching", "failed"}
    assert not record["cleanup_verified"]
    assert not Path(record["sandbox_root"]).exists()
    assert not (directory / "predictions.csv").exists()


def test_inaccessible_or_invalid_inventory_never_produces_a_proposal(tmp_path: Path) -> None:
    """Serve static files over real loopback HTTP, without selecting a live provider."""
    web = tmp_path / "inventory"
    api = web / "api"
    api.mkdir(parents=True)
    request = {"model": "local"}
    handler = partial(SimpleHTTPRequestHandler, directory=str(web))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            endpoint = f"http://127.0.0.1:{server.server_port}"
            with pytest.raises(ConnectionError, match="HTTP 404"):
                ollama_generate(endpoint, request)
            with pytest.raises(LiveCapabilityBlocked, match="unavailable"):
                request_proposal(ProposalSettings("local", "", endpoint), "public", tmp_path, timeout=10)
            execution = json.loads((tmp_path / "model_execution.json").read_text(encoding="utf-8"))
            assert execution["returncode"] == 75 and "HTTP 404" in execution["stdout"]
            assert not (tmp_path / "model_response.json").exists()
            cases = [
                (b" " * 65537, ValueError, "64KiB"),
                (b"{}", ConnectionError, "unavailable"),
                (b'{"models":[]}', ConnectionError, "exactly one"),
                (b'{"models":[{"name":"local","digest":"unknown"}]}', ValueError, "SHA-256"),
            ]
            for raw, error, message in cases:
                (api / "tags").write_bytes(raw)
                with pytest.raises(error, match=message):
                    ollama_generate(endpoint, request)
        finally:
            server.shutdown()
            thread.join(timeout=5)
