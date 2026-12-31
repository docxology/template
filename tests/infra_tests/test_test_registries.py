"""Tests for the test-suite registry and pytest selector (no mocks)."""

from __future__ import annotations

import pytest

from infrastructure.core.testing.pytest_marker_exprs import repository_marker_expression
from tests._suite_registry import SUITE_REGISTRY, SuiteSpec, get_suite_spec, list_suites
from tests._test_selector import TestSelector, select_tests


class TestSuiteRegistry:
    def test_three_known_suites(self) -> None:
        assert set(list_suites()) == {"infra_tests", "integration", "regression"}

    def test_infra_floor_is_60(self) -> None:
        spec = get_suite_spec("infra_tests")
        assert isinstance(spec, SuiteSpec)
        assert spec.coverage_floor == 60
        assert spec.coverage_package == "infrastructure"

    def test_paths_point_at_real_dirs(self) -> None:
        for spec in SUITE_REGISTRY.values():
            assert spec.path.startswith("tests/")

    def test_unknown_suite_raises(self) -> None:
        with pytest.raises(KeyError):
            get_suite_spec("does_not_exist")


class TestSelectorBuild:
    def test_suite_resolves_to_path(self) -> None:
        assert TestSelector(suite="integration").build() == ["tests/integration"]

    @pytest.mark.parametrize("suite", ["integration", "infra_tests"])
    def test_exclusions_extend_and_deduplicate_defaults(self, suite: str) -> None:
        argv = select_tests(suite=suite, exclude_markers=["requires_ollama", "gpu", "gpu"])
        assert argv == [get_suite_spec(suite).path, "-m", f"{repository_marker_expression()} and not gpu"]
        for name in get_suite_spec(suite).default_markers_excluded:
            assert argv[2].split(" and ").count(f"not {name}") == 1

    def test_markers_and_exclusions_combine(self) -> None:
        argv = select_tests(markers=["integration"], exclude_markers=["slow"], paths=["tests/x"])
        assert argv == ["tests/x", "-m", f"integration and {repository_marker_expression()}"]

    def test_explicit_opt_in_keeps_unrelated_defaults(self) -> None:
        expr = select_tests(suite="infra_tests", markers=["slow"])[2]
        assert expr.split(" and ") == [
            "slow",
            *(term for term in repository_marker_expression().split(" and ") if term != "not slow"),
        ]

    def test_compound_filters_cannot_bypass_exclusions(self) -> None:
        expr = select_tests(markers=["unit or integration"], exclude_markers=["gpu or live"])[1]
        assert expr == f"(unit or integration) and {repository_marker_expression()} and not (gpu or live)"

    def test_blank_marker_rejected(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            select_tests(exclude_markers=[" "])

    def test_extra_args_appended(self) -> None:
        argv = select_tests(suite="infra_tests", extra_args=["-q", "--no-header"])
        assert argv[-2:] == ["-q", "--no-header"]

    def test_unknown_suite_raises(self) -> None:
        with pytest.raises(KeyError):
            TestSelector(suite="nope").build()

    def test_no_markers_no_dash_m(self) -> None:
        assert "-m" not in TestSelector(paths=["tests/a"]).build()
