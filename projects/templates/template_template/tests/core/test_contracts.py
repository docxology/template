"""Schema, lockstep, and deterministic-default controls for the meta-template."""

from __future__ import annotations

from pathlib import Path

import pytest

from template_template.core.contracts import (
    build_metrics_receipt,
    build_steganography_defaults_receipt,
    validate_comparative_matrix_lockstep,
    validate_metrics_receipt,
    validate_steganography_defaults_receipt,
)
from template_template.metrics.metrics import build_manuscript_metrics_dict

from helpers import PROJECT_DIR, REPO_ROOT

MATRIX = PROJECT_DIR / "manuscript" / "08f_appendix_matrix.md"


def test_metrics_receipt_is_deterministic_and_rejects_stale_payload() -> None:
    metrics = build_manuscript_metrics_dict(REPO_ROOT)
    receipt = build_metrics_receipt(metrics)
    validate_metrics_receipt(metrics, receipt)
    changed = dict(metrics)
    changed["module_count"] = int(changed["module_count"]) + 1
    with pytest.raises(ValueError, match="stale"):
        validate_metrics_receipt(changed, receipt)


def test_comparative_matrix_is_lockstep_with_manuscript() -> None:
    assert validate_comparative_matrix_lockstep(MATRIX) == {
        "schema_version": "template-template/comparative-matrix/1",
        "status": "pass",
        "rows": 14,
        "columns": 10,
        "missing_rows": (),
    }


def test_comparative_matrix_missing_row_is_rejected(tmp_path: Path) -> None:
    source = MATRIX.read_text(encoding="utf-8")
    path = tmp_path / "matrix.md"
    path.write_text(source.replace("Testing enforcement", "Removed row", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="missing rows"):
        validate_comparative_matrix_lockstep(path)


def test_each_comparative_rating_and_note_marker_is_checked(tmp_path: Path) -> None:
    lines = MATRIX.read_text(encoding="utf-8").splitlines()
    rows = [i for i, line in enumerate(lines) if line.startswith("|")]
    assert len(rows) == 32
    wrong = {"N": "Y", "Y": "N", "P": "Y", "P1": "P2", "P2": "P3", "P3": "P"}
    path = tmp_path / "matrix.md"
    for index in rows[2:16] + rows[18:]:
        for column in range(2, 7):
            cells = lines[index].split("|")
            cells[column] = wrong[cells[column].strip()]
            changed = lines.copy()
            changed[index] = "|".join(cells)
            path.write_text("\n".join(changed), encoding="utf-8")
            with pytest.raises(ValueError, match="rating differs"):
                validate_comparative_matrix_lockstep(path)


def test_comparative_matrix_rejects_malformed_or_reordered_tables(tmp_path: Path) -> None:
    lines = MATRIX.read_text(encoding="utf-8").splitlines()
    rows = [i for i, line in enumerate(lines) if line.startswith("|")]
    path = tmp_path / "matrix.md"
    header = lines[rows[16]].split("|")
    header[2], header[3] = header[3], header[2]
    for index, replacement in (
        (rows[0], lines[rows[0]].replace("`template/`", "template/")),
        (rows[16], "|".join(header)),
        (rows[17], lines[rows[17]].replace("-", "x", 1)),
        (rows[18], lines[rows[19]]),
        (rows[22], lines[rows[22]] + " N |"),
        (rows[31], lines[rows[31]] + "\n\n" + "\n".join(lines[rows[0] : rows[15] + 1])),
    ):
        changed = lines.copy()
        changed[index] = replacement
        path.write_text("\n".join(changed), encoding="utf-8")
        with pytest.raises(ValueError):
            validate_comparative_matrix_lockstep(path)


@pytest.mark.parametrize(
    ("label", "replacement"),
    [
        ("Note 1. Nextflow", "Note 1. DVC"),
        ("Note 2. DVC provides", "Note 2. DVC integrates"),
        ("Note 3. DVC", "Note 2. DVC"),
        ("Note 3. DVC", "DVC"),
        ("does not natively", "does natively"),
    ],
)
def test_comparative_matrix_requires_distinct_attributed_notes(tmp_path: Path, label: str, replacement: str) -> None:
    path = tmp_path / "matrix.md"
    path.write_text(MATRIX.read_text(encoding="utf-8").replace(label, replacement, 1), encoding="utf-8")
    with pytest.raises(ValueError, match="note"):
        validate_comparative_matrix_lockstep(path)


def test_comparative_matrix_refuses_reversed_legend(tmp_path: Path) -> None:
    path = tmp_path / "matrix.md"
    text = MATRIX.read_text(encoding="utf-8")
    path.write_text(
        text.replace("**P** means partial", "**N** means partial").replace("**N** means absent", "**P** means absent"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="legend"):
        validate_comparative_matrix_lockstep(path)


def test_steganography_defaults_receipt_detects_default_drift(tmp_path: Path) -> None:
    config = tmp_path / "secure.yaml"
    config.write_text(
        "steganography:\n  overlay_mode: text\n  overlay_text: CONFIDENTIAL\n"
        "  overlay_opacity: 0.08\n  hashing_enabled: true\n  barcodes_enabled: true\n",
        encoding="utf-8",
    )
    receipt = build_steganography_defaults_receipt(config)
    validate_steganography_defaults_receipt(config, receipt)
    config.write_text(config.read_text(encoding="utf-8").replace("0.08", "0.09"), encoding="utf-8")
    with pytest.raises(ValueError, match="stale"):
        validate_steganography_defaults_receipt(config, receipt)
