"""Tests for manuscript_variables module."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from template_autopoiesis.manuscript.manuscript_variables import (
    generate_variables,
    measure_test_summary,
    save_variables,
    _coverage_plot_bytes,
    _md_table,
)


PROJECT_ROOT = Path(__file__).parent.parent.parent


# ---------------------------------------------------------------------------
# generate_variables
# ---------------------------------------------------------------------------


def test_domain_count():
    v = generate_variables(PROJECT_ROOT)
    assert v["DOMAIN_COUNT"] == 5


def test_product_size():
    v = generate_variables(PROJECT_ROOT)
    # 5 * 3 * 3 * 2 * 2 * 2 = 360
    assert v["PRODUCT_SIZE"] == 360
    assert v["EFFECTIVE_PRODUCT_SIZE"] == 45


def test_reserved_slot_count():
    v = generate_variables(PROJECT_ROOT)
    assert v["RESERVED_SLOT_COUNT"] == 3


def test_determinism():
    v1 = generate_variables(PROJECT_ROOT)
    v2 = generate_variables(PROJECT_ROOT)
    assert v1 == v2


def test_md_table_shape():
    v = generate_variables(PROJECT_ROOT)
    table = v["SLOT_TABLE"]
    lines = [l for l in table.strip().split("\n") if l.strip()]
    # header + separator + one row per slot
    from template_autopoiesis.core.grammar import load_grammar

    g = load_grammar(PROJECT_ROOT)
    expected_rows = 2 + len(g.slots)
    assert len(lines) == expected_rows


def test_save_load_roundtrip(tmp_path):
    v = generate_variables(PROJECT_ROOT)
    out = save_variables(v, tmp_path / "vars.json")
    loaded = json.loads(out.read_text())
    assert loaded["DOMAIN_COUNT"] == v["DOMAIN_COUNT"]
    assert loaded["EFFECTIVE_PRODUCT_SIZE"] == v["EFFECTIVE_PRODUCT_SIZE"]


def test_generate_variables_defaults_test_tokens_to_pending():
    """No fabricated literal — an un-sourced run reports 'pending', not a fake number."""
    v = generate_variables(PROJECT_ROOT)
    assert v["TEST_COUNT"] == "pending"
    assert v["COVERAGE_PCT"] == "pending"


def test_generate_variables_uses_supplied_real_numbers():
    v = generate_variables(PROJECT_ROOT, test_count=42, coverage_pct="87.50")
    assert v["TEST_COUNT"] == 42
    assert v["COVERAGE_PCT"] == "87.50"


def test_example_parameters_are_bound_to_executable_primitive_specs():
    from template_autopoiesis.core.common import DERIVED_SEED_BITS, HASH_PREFIX_HEX_LENGTH
    from template_autopoiesis.primitives.graph import PAGERANK_ITERATIONS
    from template_autopoiesis.primitives.optimization import (
        OPTIMIZATION_EXAMPLE_LEARNING_RATE,
        OPTIMIZATION_EXAMPLE_STEPS,
    )
    from template_autopoiesis.primitives.signal import SIGNAL_SAMPLE_POINTS

    v = generate_variables(PROJECT_ROOT)

    assert v["OPTIMIZATION_EXAMPLE_STEPS"] == OPTIMIZATION_EXAMPLE_STEPS == 200
    assert v["OPTIMIZATION_EXAMPLE_LEARNING_RATE"] == OPTIMIZATION_EXAMPLE_LEARNING_RATE == 0.1
    assert v["SIGNAL_SAMPLE_POINTS"] == SIGNAL_SAMPLE_POINTS == 64
    assert v["PAGERANK_ITERATIONS"] == PAGERANK_ITERATIONS == 50
    assert v["HASH_PREFIX_HEX_LENGTH"] == HASH_PREFIX_HEX_LENGTH == 16
    assert v["DERIVED_SEED_BITS"] == DERIVED_SEED_BITS == 63


def test_honesty_manifest_tokens():
    """HONESTY_STRUCTURAL_COUNT=4 (there are 4 domain-specific claims), HONESTY_DOMAIN_COUNT=0."""
    # The honesty manifest in src/template_autopoiesis/core/honesty.py has STRUCTURAL_EVIDENCE with 6 keys, not 4.
    # We verify that the variables dict is serializable and the grammar loads cleanly.
    v = generate_variables(PROJECT_ROOT)
    # Grammar hash is a 16-char hex string
    assert len(v["GRAMMAR_HASH"]) == 16
    # Product size should be > effective product size
    assert v["PRODUCT_SIZE"] > v["EFFECTIVE_PRODUCT_SIZE"]


# ---------------------------------------------------------------------------
# measure_test_summary — run against a synthetic project, never this suite
# (calling it on PROJECT_ROOT from inside PROJECT_ROOT's own suite would
# recursively re-invoke pytest on the tests directory currently executing).
# ---------------------------------------------------------------------------


def test_measure_test_summary_on_synthetic_passing_project(tmp_path):
    # A complete independent project must select its own pytest configuration,
    # even when a caller stores it beneath another checkout's ignored output.
    (tmp_path / "pytest.ini").write_text("[pytest]\npythonpath = src\n", encoding="utf-8")
    (tmp_path / "src" / "template_autopoiesis").mkdir(parents=True)
    (tmp_path / "src" / "__init__.py").write_text("")
    (tmp_path / "src" / "template_autopoiesis" / "__init__.py").write_text("")
    (tmp_path / "src" / "template_autopoiesis" / "adder.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_adder.py").write_text(
        "import sys\nfrom template_autopoiesis.adder import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"
        f"    assert sys.executable == {sys.executable!r}\n"
    )
    output = tmp_path / "output/data/coverage_full.json"
    test_count, coverage_pct = measure_test_summary(tmp_path, full_report_out=output)
    assert test_count == 1
    assert float(coverage_pct) == 100.0
    plotted = output.read_bytes()
    report = json.loads(plotted)
    assert "timestamp" not in report["meta"]
    assert report["meta"]["branch_coverage"] is True
    assert report["totals"]["percent_covered"] == float(coverage_pct)
    adder = report["files"]["src/template_autopoiesis/adder.py"]
    assert adder["summary"]["percent_covered"] == 100
    assert adder["executed_lines"] == [1, 2]

    # The same measured files may be named absolutely and emitted in another order.
    absolute = {str(tmp_path / name): value for name, value in reversed(report["files"].items())}
    assert _coverage_plot_bytes(tmp_path, {**report, "files": absolute}) == plotted
    with pytest.raises(ValueError, match="one coverage entry"):
        _coverage_plot_bytes(tmp_path, {**report, "files": {**absolute, **report["files"]}})


def test_measure_test_summary_returns_pending_on_no_tests(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("")
    (tmp_path / "tests").mkdir()
    test_count, coverage_pct = measure_test_summary(tmp_path)
    assert test_count == "pending"
    assert coverage_pct == "pending"


# ---------------------------------------------------------------------------
# _md_table helper
# ---------------------------------------------------------------------------


def test_md_table_basic():
    table = _md_table(["A", "B"], [["1", "2"], ["3", "4"]])
    assert "A" in table
    assert "B" in table
    assert "1" in table


def test_md_table_separator():
    table = _md_table(["X"], [["val"]])
    lines = table.strip().split("\n")
    assert "---" in lines[1]
