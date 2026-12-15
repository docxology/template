"""Typed receipts for self-referential metrics and figure contracts."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml

METRICS_SCHEMA_VERSION = "template-template/metrics/1"
METRICS_RECEIPT_SCHEMA_VERSION = "template-template/metrics-receipt/1"
MATRIX_SCHEMA_VERSION = "template-template/comparative-matrix/1"
STEGANOGRAPHY_RECEIPT_SCHEMA_VERSION = "template-template/steganography-defaults/1"


def _canonical(payload: object) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def validate_metrics_payload(metrics: dict[str, Any]) -> None:
    """Validate the stable envelope without constraining dynamic metric keys."""
    if metrics.get("metrics_schema_version") != METRICS_SCHEMA_VERSION:
        raise ValueError("metrics payload has unsupported or missing schema version")
    for key in ("generated_at", "public_exemplar_list"):
        if not isinstance(metrics.get(key), str) or not metrics[key].strip():
            raise ValueError(f"metrics payload requires non-empty {key}")
    for key in ("module_count", "project_count", "infra_test_count"):
        value = metrics.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"metrics payload requires positive integer {key}")


def build_metrics_receipt(metrics: dict[str, Any]) -> dict[str, object]:
    """Return a deterministic digest receipt for a generated metrics payload."""
    validate_metrics_payload(metrics)
    return {
        "schema_version": METRICS_RECEIPT_SCHEMA_VERSION,
        "metrics_schema_version": METRICS_SCHEMA_VERSION,
        "metrics_sha256": hashlib.sha256(_canonical(metrics)).hexdigest(),
        "public_exemplar_count": metrics["public_exemplar_list"].count("`") // 2,
    }


def validate_metrics_receipt(metrics: dict[str, Any], receipt: dict[str, Any]) -> None:
    """Reject a metrics receipt unless it matches the current payload digest."""
    expected = build_metrics_receipt(metrics)
    if receipt != expected:
        raise ValueError("metrics receipt is stale or schema-incompatible")


# The heatmap wraps labels and includes versions that the two print tables omit.
_MATRIX_HEADERS = {
    "template/": "`template/`",
    "Snakemake\n9.x": "Snakemake",
    "Nextflow\n25.x": "Nextflow",
    "CWL\n1.2": "CWL",
    "Quarto\n1.x": "Quarto",
    "Jupyter\nBook 2.x": "Jupyter Book",
    "R\nMarkdown": "R Markdown",
    "DVC\n3.x": "DVC",
    "Overleaf\n(2025)": "Overleaf",
    "OpenAI\nPrism": "OpenAI Prism",
}
_MATRIX_NOTES = (
    (
        "Cryptographic provenance",
        "Nextflow",
        "records lineage at the workflow level. A citation graph for each rendered document falls outside that scope.",
    ),
    (
        "Cryptographic provenance",
        "DVC",
        "provides content-addressed versioning for data artifacts via its object store.",
    ),
    (
        "Distributed execution",
        "DVC",
        "integrates with remote storage (S3, GCS, Azure) but does not natively orchestrate distributed compute.",
    ),
)


def _matrix_tables(text: str) -> list[list[list[str]]]:
    """Read only the appendix's flat, blank-delimited six-column pipe tables."""
    tables = []
    for block in re.split(r"\n[ \t]*\n", text):
        lines = block.strip("\n").splitlines()
        if not any(line.lstrip().startswith("|") for line in lines):
            continue
        if any(not line.startswith("|") or not line.rstrip().endswith("|") or line.count("|") != 7 for line in lines):
            raise ValueError("comparative matrix requires complete six-column pipe rows")
        rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in lines]
        if len(rows) < 2 or not all(re.fullmatch(r":?-+:?", cell) for cell in rows[1]):
            raise ValueError("comparative matrix requires a Markdown header separator")
        tables.append(rows)
    if len(tables) != 2:
        raise ValueError("comparative matrix requires exactly two tables")
    return tables


def validate_comparative_matrix_lockstep(manuscript_path: Path) -> dict[str, object]:
    """Compare every ordered appendix rating and numbered note with the figure."""
    from ..figures.figure_comparative_matrix import comparative_feature_matrix_data

    data, tools, capabilities = comparative_feature_matrix_data()
    if (
        data.shape != (14, 10)
        or len(capabilities) != 14
        or len(set(capabilities)) != 14
        or tools != list(_MATRIX_HEADERS)
    ):
        raise ValueError("comparative matrix data shape does not match declared axes")
    if capabilities[11] != "Container support" or float(data[11, 0]) != 0.5:
        raise ValueError("container partial-support marker is out of lockstep")
    headers = [_MATRIX_HEADERS[tool] for tool in tools]
    ratings = {0.0: "N", 0.5: "P", 1.0: "Y"}
    expected = {
        (capability, tool): ratings.get(float(data[i, j]))
        for i, capability in enumerate(capabilities)
        for j, tool in enumerate(headers)
    }
    text = manuscript_path.read_text(encoding="utf-8")
    legend = "**Y** means full native support, **P** means partial or plugin-based support, and **N** means absent."
    if sum(line.startswith(legend) for line in text.splitlines()) != 1:
        raise ValueError("comparative matrix legend differs from the approved rating meanings")
    notes = [line.rstrip() for line in text.splitlines() if line.startswith("Note ")]
    if len(notes) != len(_MATRIX_NOTES):
        raise ValueError("comparative matrix requires all three numbered notes exactly once")
    for number, (capability, tool, topic) in enumerate(_MATRIX_NOTES, 1):
        statement = f"Note {number}. {tool} {topic}"
        if expected.get((capability, tool)) != "P" or notes[number - 1] != statement:
            raise ValueError(f"comparative matrix note {number} differs from its partial rating or tool")
        expected[capability, tool] = f"P{number}"
    for offset, rows in zip((0, 5), _matrix_tables(text), strict=True):
        columns = headers[offset : offset + 5]
        if rows[0] != ["Capability", *columns]:
            raise ValueError("comparative matrix tool headers differ from the figure")
        labels = [row[0] for row in rows[2:]]
        if labels != capabilities:
            missing = [name for name in capabilities if name not in labels]
            raise ValueError(f"comparative matrix has missing rows {missing}, extra rows or incorrect row order")
        for capability, *values in rows[2:]:
            for tool, value in zip(columns, values, strict=True):
                if value != expected[capability, tool]:
                    raise ValueError(f"comparative matrix rating differs for {capability} and {tool}")
    return {
        "schema_version": MATRIX_SCHEMA_VERSION,
        "rows": len(capabilities),
        "columns": len(tools),
        "missing_rows": (),
        "status": "pass",
    }


def build_steganography_defaults_receipt(config_path: Path) -> dict[str, object]:
    """Digest the executable steganography defaults used by the manuscript."""
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    section = payload.get("steganography")
    if not isinstance(section, dict):
        raise ValueError("steganography config section is missing")
    keys = ("overlay_mode", "overlay_text", "overlay_opacity", "hashing_enabled", "barcodes_enabled")
    values = {key: section.get(key) for key in keys}
    if any(value is None for value in values.values()):
        raise ValueError("steganography defaults are incomplete")
    return {
        "schema_version": STEGANOGRAPHY_RECEIPT_SCHEMA_VERSION,
        "config_path": config_path.name,
        "defaults_sha256": hashlib.sha256(_canonical(values)).hexdigest(),
        "defaults": values,
    }


def validate_steganography_defaults_receipt(config_path: Path, receipt: dict[str, object]) -> None:
    """Reject a steganography receipt when executable defaults have changed."""
    if receipt != build_steganography_defaults_receipt(config_path):
        raise ValueError("steganography defaults receipt is stale")


__all__ = [
    "MATRIX_SCHEMA_VERSION",
    "METRICS_RECEIPT_SCHEMA_VERSION",
    "METRICS_SCHEMA_VERSION",
    "STEGANOGRAPHY_RECEIPT_SCHEMA_VERSION",
    "build_metrics_receipt",
    "build_steganography_defaults_receipt",
    "validate_comparative_matrix_lockstep",
    "validate_metrics_payload",
    "validate_metrics_receipt",
    "validate_steganography_defaults_receipt",
]
