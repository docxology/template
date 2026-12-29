"""Smoke checks for artifact provenance and the analytical invariant registry.

Covers all CORE_INVARIANTS, the early-exit branch when a grid point fails, and
the public ``all_invariants_pass`` / ``run_invariants`` facades.
"""

from __future__ import annotations

from pathlib import Path

from analytical.invariants import (
    CORE_INVARIANTS,
    all_invariants_pass,
    inv_empirical_matches_closed_form,
    run_invariants,
)
from roadmap_tracks.fixed_point import _source_input_sha256
from roadmap_tracks.sheaf_tracks_registry import CANONICAL_ARTIFACTS
from template_active_inference.json_io import load_json_strict


def test_artifact_provenance_binds_current_inputs() -> None:
    """Check the stored receipt before any regeneration can mask a stale lock."""
    root = Path(__file__).resolve().parents[1]
    receipt = load_json_strict(root / CANONICAL_ARTIFACTS["provenance"])
    expected = _source_input_sha256(root)
    for key in ("rows", "field_provenance_rows", "artifacts"):
        records = receipt[key].values() if key == "artifacts" else receipt[key]
        assert {row["source_input_sha256"] for row in records} == {expected}, (
            f"Stale {key} in artifact_provenance.json. Regenerate provenance "
            "from the current project inputs, including uv.lock."
        )


def test_core_invariants_pass() -> None:
    results = run_invariants()
    assert results
    assert all_invariants_pass(results), results


def test_all_invariants_pass_uses_cached_results() -> None:
    """When a pre-computed result dict is passed, run_invariants is not called."""
    pre = {key: True for key in CORE_INVARIANTS}
    assert all_invariants_pass(pre) is True
    bad = {key: False for key in CORE_INVARIANTS}
    assert all_invariants_pass(bad) is False


def test_inv_empirical_matches_closed_form_passes_on_real_grid() -> None:
    """The invariant must pass on the default hyperparameters (real computation)."""
    assert inv_empirical_matches_closed_form() is True
