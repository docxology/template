"""Programmatic builder for ``pytest`` invocations.

An explicit ``-m`` replaces pytest's configured expression. Reapply the
repository defaults from
:func:`infrastructure.core.testing.pytest_marker_exprs.repository_marker_expression`
and the selected suite's exclusions whenever a marker filter is requested.
Pass an individual marker name in ``markers`` to opt into that marker.
Compound expressions are grouped and retain the default exclusions.

Example::

    from tests._test_selector import TestSelector
    TestSelector(suite="integration", exclude_markers=["gpu"]).build()
    # -> ["tests/integration", "-m", "not requires_ollama and ... and not gpu"]
"""

from __future__ import annotations

from dataclasses import dataclass, field

from infrastructure.core.testing.pytest_marker_exprs import repository_marker_expression
from tests._suite_registry import SUITE_REGISTRY

__all__ = ["TestSelector", "select_tests"]


@dataclass
class TestSelector:
    """Declarative description of a pytest selection.

    Attributes:
        suite: Optional registered suite name (resolves to its path).
        paths: Explicit test paths (combined with the suite path if both given).
        markers: Marker names or expressions to require together.
        exclude_markers: Markers to exclude (each becomes ``and not <marker>``).
        extra_args: Extra raw pytest args appended verbatim (e.g. ``-q``).
    """

    suite: str | None = None
    paths: list[str] = field(default_factory=list)
    markers: list[str] = field(default_factory=list)
    exclude_markers: list[str] = field(default_factory=list)
    extra_args: list[str] = field(default_factory=list)

    def _resolved_paths(self) -> list[str]:
        resolved: list[str] = []
        if self.suite is not None:
            if self.suite not in SUITE_REGISTRY:
                raise KeyError(f"unknown suite: {self.suite!r}; known: {sorted(SUITE_REGISTRY)}")
            resolved.append(SUITE_REGISTRY[self.suite].path)
        resolved.extend(self.paths)
        return resolved

    def _marker_expression(self) -> str | None:
        if not self.markers and not self.exclude_markers:
            return None  # Let pytest apply addopts unchanged.

        required = [marker.strip() for marker in self.markers]
        excluded = [marker.strip() for marker in self.exclude_markers]
        if "" in required or "" in excluded:
            raise ValueError("marker filters cannot be empty")

        def grouped(marker: str) -> str:
            return marker if marker.isidentifier() else f"({marker})"

        defaults = repository_marker_expression().split(" and ")
        if self.suite is not None:
            defaults.extend(f"not {name}" for name in SUITE_REGISTRY[self.suite].default_markers_excluded)
        parts = [grouped(marker) for marker in required]
        parts.extend(term for term in defaults if term.removeprefix("not ") not in required)
        parts.extend(f"not {grouped(marker)}" for marker in excluded)
        return " and ".join(dict.fromkeys(parts))

    def build(self) -> list[str]:
        """Return a ``pytest`` argv list (paths, ``-m EXPR`` if any, extra args)."""
        argv: list[str] = list(self._resolved_paths())
        expr = self._marker_expression()
        if expr:
            argv += ["-m", expr]
        argv += self.extra_args
        return argv


def select_tests(
    *,
    suite: str | None = None,
    paths: list[str] | None = None,
    markers: list[str] | None = None,
    exclude_markers: list[str] | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    """Functional shorthand for ``TestSelector(...).build()``."""
    return TestSelector(
        suite=suite,
        paths=paths or [],
        markers=markers or [],
        exclude_markers=exclude_markers or [],
        extra_args=extra_args or [],
    ).build()
