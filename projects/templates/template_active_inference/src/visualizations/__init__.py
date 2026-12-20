"""Load plotting code only when a public figure writer is requested."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from visualizations.figures import (
        figure_free_energy_curve,
        figure_ising_mi_curve,
        figure_si_tmaze_actions,
        generate_all_figures,
        run_figure,
    )

__all__ = [
    "figure_free_energy_curve",
    "figure_ising_mi_curve",
    "figure_si_tmaze_actions",
    "generate_all_figures",
    "run_figure",
]


def __getattr__(name: str) -> Any:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(".figures", __name__), name)


def __dir__() -> list[str]:
    return sorted(set(globals()).union(__all__))
