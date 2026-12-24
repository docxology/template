"""Check manuscript measurements directly against the supervised SIA run."""

from __future__ import annotations

import math
from typing import Any


def require_sia_metrics(summary: dict[str, Any], values: dict[str, Any]) -> None:
    """Reconstruct the numeric table and signed change without importing the project writer."""
    generations = summary.get("generations")
    limit = summary.get("max_generations")
    if (
        type(summary.get("run_id")) is not int
        or summary["run_id"] != 1
        or type(summary.get("live")) is not bool
        or type(limit) is not int
        or not isinstance(generations, list)
        or not 0 < len(generations) <= limit
    ):
        raise ValueError("SIA metrics require the measured run and its generation inventory")
    expected = {
        "SIA_RUN_ID": str(summary["run_id"]),
        "SIA_LIVE_MODE": str(summary["live"]).lower(),
        "SIA_MAX_GENERATIONS": str(limit),
        "SIA_GENERATION_COUNT": str(len(generations)),
    }
    table = ["| Gen | Metric | Value | N |", "| --- | --- | ---: | ---: |"]
    scores: list[float] = []
    for index, row in enumerate(generations, 1):
        if not isinstance(row, dict) or type(row.get("generation")) is not int or row["generation"] != index:
            raise ValueError("SIA metric generations must be complete and ordered")
        observation = row.get("evaluation")
        if not isinstance(observation, dict):
            raise ValueError("SIA generation lacks its measured evaluation")
        name = observation.get("metric_name")
        score = observation.get("metric_value")
        count = observation.get("n_samples")
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(score, (float, int))
            or isinstance(score, bool)
            or type(count) is not int
            or count <= 0
        ):
            raise ValueError("SIA generation has invalid metric or sample data")
        try:
            current = float(score)
        except OverflowError as error:
            raise ValueError("SIA generation has invalid metric magnitude") from error
        if not math.isfinite(current):
            raise ValueError("SIA generation has invalid metric magnitude")
        if scores and name != expected["SIA_GEN1_METRIC_NAME"]:
            raise ValueError("SIA metric change requires comparable evaluations")
        scores.append(current)
        rendered = f"{current:.4f}"
        table.append(f"| {index} | {name} | {rendered} | {count} |")
        prefix = f"SIA_GEN{index}"
        expected[f"{prefix}_METRIC_NAME"] = name
        expected[f"{prefix}_METRIC_VALUE"] = rendered
        expected[f"{prefix}_N_SAMPLES"] = str(count)
    for field in ("METRIC_NAME", "METRIC_VALUE", "N_SAMPLES"):
        expected[f"SIA_FINAL_{field}"] = expected[f"SIA_GEN{len(generations)}_{field}"]
    delta = scores[-1] - scores[0]
    if not math.isfinite(delta):
        raise ValueError("SIA metric change is not finite")
    expected["SIA_METRIC_DELTA"] = f"{delta:.4f}"
    expected["SIA_METRICS_TABLE"] = "\n".join(table)
    for key, value in expected.items():
        if values.get(key) != value:
            raise ValueError(f"SIA manuscript {key} differs from the observed run")
