"""Replay the actual published SIA measurements and distrust inconsistent projections."""

import json
from pathlib import Path

import pytest

from infrastructure.reporting.native_sia_metrics import require_sia_metrics

OUTPUT = Path(__file__).resolve().parents[3] / "projects/templates/template_sia/output"


def test_sia_observations_bind_individual_generations_the_table_and_final_measurement() -> None:
    summary = json.loads((OUTPUT / "runs/run_1/run_summary.json").read_bytes())
    values = json.loads((OUTPUT / "data/manuscript_variables.json").read_bytes())
    require_sia_metrics(summary, values)
    for key in ("SIA_GEN1_METRIC_VALUE", "SIA_FINAL_METRIC_NAME", "SIA_FINAL_N_SAMPLES", "SIA_METRICS_TABLE"):
        with pytest.raises(ValueError, match=key):
            require_sia_metrics(summary, {**values, key: values[key] + "0"})
    for invalid in (True, float("nan"), float("inf"), 10**400):
        summary["generations"][0]["evaluation"]["metric_value"] = invalid
        with pytest.raises(ValueError, match="invalid metric"):
            require_sia_metrics(summary, values)
    summary["generations"][0]["evaluation"]["metric_value"] = 1.0
    summary["generations"][-1]["evaluation"]["metric_name"] = "another metric"
    with pytest.raises(ValueError, match="comparable"):
        require_sia_metrics(summary, values)
    summary["generations"].reverse()
    with pytest.raises(ValueError, match="ordered"):
        require_sia_metrics(summary, values)


def test_sia_delta_uses_unrounded_endpoints_and_preserves_its_sign() -> None:
    summary = json.loads((OUTPUT / "runs/run_1/run_summary.json").read_bytes())
    values = json.loads((OUTPUT / "data/manuscript_variables.json").read_bytes())
    first, last = summary["generations"][0], summary["generations"][-1]
    first["evaluation"]["metric_value"] = 0.99996
    last["evaluation"]["metric_value"] = 0.50004
    index = last["generation"]
    values[f"SIA_GEN{index}_METRIC_VALUE"] = values["SIA_FINAL_METRIC_VALUE"] = "0.5000"
    values["SIA_METRICS_TABLE"] = values["SIA_METRICS_TABLE"].replace(
        f"| {index} | accuracy | 1.0000 |", f"| {index} | accuracy | 0.5000 |"
    )
    values["SIA_METRIC_DELTA"] = "-0.4999"
    require_sia_metrics(summary, values)
    for substituted in ("0.4999", "+0.4999", "-0.5000"):
        with pytest.raises(ValueError, match="SIA_METRIC_DELTA"):
            require_sia_metrics(summary, {**values, "SIA_METRIC_DELTA": substituted})
