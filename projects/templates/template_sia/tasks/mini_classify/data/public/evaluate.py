#!/usr/bin/env python3
"""Evaluate mini_classify predictions against private labels."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def _load_cases(path: Path) -> dict[str, str]:
    """Read exactly one nonblank label for each unique case."""
    cases: dict[str, str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or sorted(reader.fieldnames) != ["id", "label"]:
            raise ValueError("Expected id and label columns")
        for row in reader:
            key = (row["id"] or "").strip()
            label = (row["label"] or "").strip()
            if None in row or not key or not label:
                raise ValueError("Expected one case ID and label per row")
            if key in cases:
                raise ValueError("Duplicate case ID")
            cases[key] = label
    return cases


def load_labels(path: Path) -> dict[str, str]:
    """Read the complete set of expected labels."""
    return _load_cases(path)


def load_predictions(path: Path) -> dict[str, str]:
    """Read predictions without silently collapsing repeated IDs."""
    return _load_cases(path)


def accuracy(truth: dict[str, str], predicted: dict[str, str]) -> tuple[float, int]:
    """Score only complete submissions against all expected cases."""
    if not truth or truth.keys() != predicted.keys():
        raise ValueError("Predictions must cover the complete set of cases exactly once")
    correct = sum(predicted[key] == label for key, label in truth.items())
    return correct / len(truth), len(truth)


def main() -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gen-dir", type=Path, required=True)
    args = parser.parse_args()
    gen_dir = args.gen_dir.resolve()
    task_root = Path(__file__).resolve().parents[2]
    truth = load_labels(task_root / "data" / "private" / "labels.csv")
    predictions_path = gen_dir / "working" / "predictions.csv"
    if not predictions_path.is_file():
        raise SystemExit(f"Missing predictions: {predictions_path}")
    predicted = load_predictions(predictions_path)
    value, n_samples = accuracy(truth, predicted)
    payload = {
        "metric_name": "accuracy",
        "metric_value": value,
        "n_samples": n_samples,
    }
    out = gen_dir / "results.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
