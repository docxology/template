"""Step-size sensitivity figure generator."""

from __future__ import annotations

from typing import Any

import matplotlib.pyplot as plt

from ..core.experiment_config import ExperimentConfig
from ..core._runtime import save_analysis_figure
from ..core.optimizer import quadratic_optimum
from ..core.sweeps import sensitivity_sweep
from .viz_config import VIZ_CONFIG
from ..core._runtime import experiment_config, get_logger, project_root


def generate_step_size_sensitivity_plot(results: Any, config: ExperimentConfig | None = None) -> Any:
    """Plot termination iterations and objective values across the sensitivity grid."""
    del results  # sweep uses unified α grid from sweeps.sensitivity_sweep
    logger = get_logger()
    logger.info("Generating step size sensitivity plot...")

    cfg = config or experiment_config()
    A = cfg.A_array()
    b = cfg.b_array()
    _, f_star = quadratic_optimum(A, b)

    sweep = sensitivity_sweep(cfg)
    sweep_alphas = sweep.alphas
    sweep_iters = sweep.iterations
    sweep_obj_vals = sweep.final_obj

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=VIZ_CONFIG["figure"]["figsize_double"])
    color_primary = VIZ_CONFIG["colors"]["primary"]
    color_secondary = VIZ_CONFIG["colors"]["secondary"]
    color_success = VIZ_CONFIG["colors"]["success"]

    ax1.plot(
        sweep_alphas,
        sweep_iters,
        color=color_primary,
        linewidth=VIZ_CONFIG["lines"]["linewidth"],
        marker="o",
        markersize=VIZ_CONFIG["lines"]["markersize"],
        markerfacecolor="white",
        markeredgewidth=VIZ_CONFIG["lines"]["markeredgewidth"],
    )
    ax1.set_xlabel("Step Size (α)")
    ax1.set_ylabel("Iterations at Termination")
    ax1.set_title("Termination vs Step Size", pad=12)
    ax1.set_xscale("log")
    ax1.set_yscale("log")

    ax1.axhline(cfg.max_iterations, linestyle="--", color=color_secondary, label="Iteration cap")
    ax1.legend(loc="best")
    middle = len(sweep_alphas) // 2
    for x, y in [
        (sweep_alphas[0], sweep_iters[0]),
        (sweep_alphas[middle], sweep_iters[middle]),
        (sweep_alphas[-1], sweep_iters[-1]),
    ]:
        ax1.annotate(
            f"{y}",
            (x, y),
            textcoords="offset points",
            xytext=(0, 10),
            ha="center",
            fontsize=VIZ_CONFIG["fonts"]["annotation"],
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="white", alpha=0.8, edgecolor="none"),
        )

    ax2.plot(
        sweep_alphas,
        sweep_obj_vals,
        color=color_secondary,
        linewidth=VIZ_CONFIG["lines"]["linewidth"],
        marker="s",
        markersize=VIZ_CONFIG["lines"]["markersize"],
        markerfacecolor="white",
        markeredgewidth=VIZ_CONFIG["lines"]["markeredgewidth"],
        label="Achieved f(x)",
    )
    ax2.axhline(
        y=f_star,
        color=color_success,
        linestyle="--",
        linewidth=2.5,
        alpha=0.9,
        label=f"Optimal f(x*) = {f_star:.4g}",
    )
    ax2.axhline(
        y=0.0,
        color=VIZ_CONFIG["colors"]["neutral"],
        linestyle=":",
        linewidth=1,
        alpha=0.5,
        label="Initial f(x₀) = 0",
    )
    ax2.set_xlabel("Step Size (α)")
    ax2.set_ylabel("Final Objective Value")
    ax2.set_title("Final Objective by Step Size", pad=12)
    ax2.legend(loc="upper right", fontsize=VIZ_CONFIG["fonts"]["legend"])
    ax2.set_xscale("log")
    ax2.set_ylim(f_star - 0.1, 0.1)
    plt.tight_layout()

    output_dir = project_root("src.figures") / "output" / "figures"
    output_dir.mkdir(parents=True, exist_ok=True)
    plot_path = output_dir / "step_size_sensitivity.png"
    dpi = VIZ_CONFIG["figure"]["dpi"]
    if not save_analysis_figure(project_root("src.figures"), plot_path, fig, dpi=dpi):
        plt.savefig(plot_path, dpi=dpi, bbox_inches="tight", facecolor="white", edgecolor="none")
    plt.close()

    logger.info("Saved step size sensitivity plot to: %s", plot_path)
    return plot_path


__all__ = ["generate_step_size_sensitivity_plot"]
