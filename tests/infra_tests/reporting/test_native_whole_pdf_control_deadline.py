"""PDF and Office control phases stay inside their original caller deadlines.

The hosted native inventory truncated a control phase at 600.7 s while the
original caller clock still held 4,418 s; its nested child was squeezed to
241.2 s and timed out. This pins the replacement arithmetic and the provisioned
cell fit as DATA predicates rather than re-testing the launch path.
"""

from __future__ import annotations

import time

import pytest

from infrastructure.reporting.native_format_acceptance_contracts import (
    OFFICE_CONTROL_PHASE_CEILING_SECONDS,
    office_control_phase_deadline,
)
from infrastructure.reporting.native_pdf_whole_control_supervisor import (
    CONTROL_PHASE_CEILING_SECONDS,
    control_phase_deadline,
)


def test_control_phase_uses_the_ceiling_when_the_caller_clock_is_farther() -> None:
    now = time.monotonic()
    assert control_phase_deadline(12_000.0, now=0.0) == CONTROL_PHASE_CEILING_SECONDS
    assert control_phase_deadline(now + 60_000.0, now=now) == now + CONTROL_PHASE_CEILING_SECONDS
    # A hosted Code Project census spent 81.77 of 120 seconds before launching the Office child.
    start = 5106.913733836
    assert office_control_phase_deadline(14933.403174619, now=start) == start + OFFICE_CONTROL_PHASE_CEILING_SECONDS
    assert OFFICE_CONTROL_PHASE_CEILING_SECONDS > 120


def test_control_phase_never_extends_the_original_caller_clock() -> None:
    assert control_phase_deadline(100.0, now=0.0) == 100.0
    assert control_phase_deadline(0.0, now=0.0) == 0.0
    assert control_phase_deadline(-5.0, now=10.0) == -5.0
    for parent in (100.0, 10.0, 0.0, -5.0):
        assert office_control_phase_deadline(parent, now=10.0) == parent
    for invalid in (True, float("nan"), float("inf"), -float("inf")):
        with pytest.raises(ValueError, match="finite"):
            office_control_phase_deadline(invalid, now=0.0)
        with pytest.raises(ValueError, match="finite"):
            office_control_phase_deadline(100.0, now=invalid)


def test_control_ceiling_fits_the_provisioned_per_project_cell() -> None:
    """Three phases fit the minimum 12,000 s cell and stay below stage policy."""
    assert CONTROL_PHASE_CEILING_SECONDS * 3 <= 12_000.0
    assert CONTROL_PHASE_CEILING_SECONDS < 86_400.0
    assert CONTROL_PHASE_CEILING_SECONDS > 600.7
