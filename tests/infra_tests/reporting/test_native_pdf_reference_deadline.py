"""Bounded whole-reference and nested PDF observation clocks."""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.reporting.native_format_pdf_projection import (
    observe_pdf_source_projection,
    pdf_reference_elapsed,
    pdf_reference_phase_deadline,
)
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_format_pdf_whole_reference import observe_pdf_whole_reference


def test_hosted_pdf_reuses_one_hour_across_projection_and_semantics() -> None:
    started = 128.0
    owner = started + 14_400
    phase = pdf_reference_phase_deadline(owner, started=started)
    assert phase == started + 3600
    for now in (started + 1, started + 1800, phase - 1):
        assert pdf_reference_phase_deadline(owner, started=now, inherited=phase) == phase
    assert pdf_reference_elapsed(started, phase - 1, phase) == 3599
    with pytest.raises(ValueError):
        pdf_reference_phase_deadline(owner, started=phase, inherited=phase)
    for finished in (started - 1, phase, phase + 1, math.nan):
        with pytest.raises(TimeoutError):
            pdf_reference_elapsed(started, finished, phase)


def test_pdf_caller_wins_over_all_phase_limits() -> None:
    assert pdf_reference_phase_deadline(101.0, started=100.0) == 101.0
    for invalid in (True, 100.0, 99.0, math.inf, -math.inf, math.nan):
        with pytest.raises(ValueError):
            pdf_reference_phase_deadline(invalid, started=100.0)
        with pytest.raises(ValueError):
            pdf_reference_phase_deadline(101.0, started=100.0, inherited=invalid)
    with pytest.raises(ValueError):
        pdf_reference_phase_deadline(101.0, started=100.0, inherited=102.0)
    with pytest.raises(ValueError):
        pdf_reference_phase_deadline(14_500.0, started=100.0, inherited=3701.0)


def test_unscoped_reference_and_unowned_projection_cannot_claim_the_cell_clock(tmp_path: Path) -> None:
    inputs = PDFSourceInputs(b"body", (), ("config.yaml", b"{}"), None, (), ())
    deadline = time.monotonic() + 14_400
    leaf = tmp_path / "unowned"
    with pytest.raises(ValueError, match="finite budget"):
        observe_pdf_whole_reference(tmp_path, leaf, inputs, b"{}", env={}, deadline=deadline, run_id="a" * 32)
    with pytest.raises(ValueError, match="unchanged owner clock"):
        observe_pdf_source_projection(
            tmp_path,
            leaf,
            inputs,
            env={},
            deadline=deadline,
            phase_deadline=deadline - 10_800,
            source_scope="example",
            run_id="a" * 32,
        )
    with pytest.raises(ValueError, match="unchanged owner clock"):
        observe_pdf_whole_reference(
            tmp_path, leaf, inputs, b"{}", env={}, deadline=deadline, source_scope="example", run_id="a" * 32
        )
    assert not leaf.exists()


def test_retained_pdf_measurements_must_share_one_finite_phase() -> None:
    from infrastructure.reporting.native_pdf_whole_reference_replay import _reference_timing

    part = {"execution_budget_seconds": 3500.0, "elapsed_seconds": 70.0}
    whole = {"execution_budget_seconds": 3600.0, "elapsed_seconds": 185.0, "projection": part}
    version = {"caller_deadline_monotonic": 4100.0, "original_deadline_monotonic": 720.0}
    parser = {"caller_deadline_monotonic": 4100.0, "original_deadline_monotonic": 800.0}

    def process(start: float, end: float, limit: float) -> dict[str, Any]:
        utc = "2026-12-15T20:00:00+00:00"
        return {
            "operation_begin": {"utc": utc, "monotonic": start},
            "operation_end": {"utc": utc, "monotonic": end},
            "original_deadline_monotonic": limit,
        }

    crossref = process(601, 602, 720)
    pandoc = process(671, 679, 800)
    _reference_timing(whole, version, parser, crossref, pandoc)
    shifted = {**whole, "execution_budget_seconds": 200, "projection": {**part, "execution_budget_seconds": 100}}
    with pytest.raises(ValueError, match="outside the retained phase"):
        _reference_timing(shifted, version, parser, crossref, pandoc)
    for before, after in (
        (process(599, 603, 720), pandoc),
        (process(600, 671, 720), pandoc),
        (crossref, process(669, 674, 800)),
        (crossref, process(671, 686, 800)),
        (crossref, process(671, 674, 790)),
    ):
        with pytest.raises(ValueError, match="outside the retained phase"):
            _reference_timing(whole, version, parser, before, after)
    for wrong in (True, float("nan"), float("inf"), -1.0, 3600.0):
        with pytest.raises(ValueError):
            _reference_timing({**whole, "elapsed_seconds": wrong}, version, parser, crossref, pandoc)
    for wrong in ({"execution_budget_seconds": 3601.0}, {"elapsed_seconds": 90.0}, {"execution_budget_seconds": 40.0}):
        with pytest.raises(ValueError):
            _reference_timing({**whole, "projection": {**part, **wrong}}, version, parser, crossref, pandoc)
    for key in ("original_deadline_monotonic", "caller_deadline_monotonic"):
        with pytest.raises(ValueError):
            _reference_timing(whole, {**version, key: 4101.0}, parser, crossref, pandoc)
