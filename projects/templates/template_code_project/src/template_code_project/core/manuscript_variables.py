"""Manuscript variable generation for the template_code_project exemplar.

Reads:
- ``manuscript/config.yaml``          — experiment parameters and paper metadata
- ``output/data/optimization_results.csv``  — per-step-size convergence data
- ``output/reports/stability_analysis.json``

Returns a flat ``dict[str, str]`` of UPPERCASE_KEY → value for
``{{TOKEN}}`` substitution via
:func:`infrastructure.rendering.manuscript_injection.write_resolved_manuscript_tree`.

Called exclusively by ``scripts/z_generate_manuscript_variables.py``
(thin orchestrator).
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import stat
import sys
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any

import numpy as np
import yaml

try:
    from ._runtime import (
        analysis_metadata_observation,
        get_logger,
        project_root,
        read_analysis_bytes,
        retain_analysis_metadata,
        write_analysis_bytes,
    )
    from .experiment_config import load_experiment_config
    from .optimizer import quadratic_optimum
except ImportError:  # pragma: no cover — standalone load (no package context)
    from template_code_project.core._runtime import get_logger, project_root, write_analysis_bytes  # type: ignore[no-redef]
    from template_code_project.core._runtime import read_analysis_bytes  # type: ignore[no-redef]
    from template_code_project.core._runtime import analysis_metadata_observation, retain_analysis_metadata  # type: ignore[no-redef]
    from template_code_project.core.experiment_config import load_experiment_config  # type: ignore[no-redef]
    from template_code_project.core.optimizer import quadratic_optimum  # type: ignore[no-redef]

logger = get_logger(__name__)


# Only producer-owned Stage 02 analysis artifacts belong in the manuscript's
# inventory. Hydration-self outputs plus render, test, validation, provenance,
# and copy-stage receipts are downstream consumers of the analysis; counting
# them would make a later render change ARTIFACT_* without new research
# evidence. Keep these registries aligned with docs/output_inventory.md.
_ANALYSIS_FIGURE_FILENAMES: frozenset[str] = frozenset(
    {
        "algorithm_complexity.png",
        "benchmark_timings.png",
        "convergence_plot.png",
        "convergence_rate_comparison.png",
        "performance_benchmark.png",
        "stability_analysis.png",
        "step_size_sensitivity.png",
    }
)
_ANALYSIS_DATA_FILENAMES: frozenset[str] = frozenset(
    {
        "convergence_plot.json",
        "dashboard_payload.json",
        "optimization_results.csv",
    }
)
_ANALYSIS_REPORT_FILENAMES: frozenset[str] = frozenset(
    {
        "benchmark_report.json",
        "dashboard_invariants.txt",
        "dashboard_summary.txt",
        "output_validation.json",
        "performance_benchmark.json",
        "stability_analysis.json",
    }
)


def _build_timestamp(*, observation: dict[str, Any] | None = None) -> str:
    """Build timestamp, honoring ``SOURCE_DATE_EPOCH`` for reproducible builds.

    Domain ``src/`` must stay standalone (no ``infrastructure`` import — enforced
    by the template-drift gate), so this reads the cross-ecosystem
    ``SOURCE_DATE_EPOCH`` env var directly. The pipeline's deterministic mode
    (``infrastructure.core.determinism``) sets that var, so byte-stable builds
    work end-to-end without coupling the exemplar to Layer 1. Falls back to
    wall-clock UTC when unset.
    """
    raw_epoch = os.environ.get("SOURCE_DATE_EPOCH", "")
    epoch = raw_epoch.strip()
    before = datetime.now(timezone.utc) if observation is not None else None
    if epoch.isdigit():
        returned = datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        returned = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if observation is not None and before is not None:
        observation["timestamp"] = {
            "source_date_epoch": raw_epoch,
            "before_utc": before.isoformat(),
            "after_utc": datetime.now(timezone.utc).isoformat(),
            "returned_utc": returned,
        }
    return returned


# ---------------------------------------------------------------------------
# I/O helpers — thin readers, no business logic
# ---------------------------------------------------------------------------


def _load_config(project_root: Path) -> dict[str, Any]:
    config_path = project_root / "manuscript" / "config.yaml"
    if not config_path.exists():
        logger.warning("Config file not found: %s", config_path)
        return {}
    return yaml.safe_load(read_analysis_bytes(project_root, config_path)) or {}


class RequiredAnalysisInputUnavailable(FileNotFoundError):
    """The strict manuscript generator reached its missing or empty analysis input."""

    def __init__(self, path: Path, message: str, *, empty_sha256: str | None = None) -> None:
        super().__init__(message)
        self.path = path
        self.empty_sha256 = empty_sha256


_OPTIMIZATION_FIELDS = (
    "step_size",
    "solution",
    "objective_value",
    "iterations",
    "converged",
    "gradient_norm",
    "termination_reason",
)


def _load_optimization_results(project_root: Path, *, required: bool = False) -> list[dict[str, str]]:
    csv_path = project_root / "output" / "data" / "optimization_results.csv"
    unavailable = (
        f"Analysis outputs required but missing or empty: {csv_path}. "
        "Run projects/templates/template_code_project/scripts/optimization_analysis.py first."
    )
    try:
        csv_path.stat()
    except FileNotFoundError as error:
        if required:
            raise RequiredAnalysisInputUnavailable(csv_path, unavailable) from error
        logger.warning("Optimization results not found: %s", csv_path)
        return []
    raw = read_analysis_bytes(project_root, csv_path)
    reader = csv.DictReader(StringIO(raw.decode(), newline=""), strict=required)
    rows = list(reader)
    if required and not rows:
        if tuple(reader.fieldnames or ()) != _OPTIMIZATION_FIELDS:
            raise ValueError(f"Malformed optimization results CSV header: {csv_path}")
        raise RequiredAnalysisInputUnavailable(csv_path, unavailable, empty_sha256=hashlib.sha256(raw).hexdigest())
    return rows


def _load_json_report(project_root: Path, name: str) -> dict[str, Any]:
    report_path = project_root / "output" / "reports" / name
    if not report_path.exists():
        logger.warning("Report not found: %s", report_path)
        return {}
    result: dict[str, Any] = json.loads(read_analysis_bytes(project_root, report_path))
    return result


def _compute_config_hash(project_root: Path) -> str:
    config_path = project_root / "manuscript" / "config.yaml"
    if not config_path.exists():
        return "N/A"
    return hashlib.sha256(read_analysis_bytes(project_root, config_path)).hexdigest()[:16]


def _count_output_artifacts(project_root: Path, *, observation: dict[str, Any] | None = None) -> dict[str, int]:
    """Count registered Stage 02 artifacts without downstream feedback."""
    filenames_by_category: dict[str, frozenset[str]] = {
        "figures": _ANALYSIS_FIGURE_FILENAMES,
        "data": _ANALYSIS_DATA_FILENAMES,
        "reports": _ANALYSIS_REPORT_FILENAMES,
    }
    counts: dict[str, int] = {}
    output_dir = project_root / "output"
    for subdir, filenames in filenames_by_category.items():
        dir_path = output_dir / subdir
        if observation is None:
            if dir_path.is_dir():
                counts[subdir] = sum(1 for path in dir_path.iterdir() if path.is_file() and path.name in filenames)
            else:
                counts[subdir] = 0
            continue
        parent_is_dir = dir_path.is_dir()
        parent_before = dir_path.stat() if parent_is_dir else None
        # Preserve the actual original basename-membership policy, including
        # on case-insensitive hosts; direct lookup of a differently cased
        # filename would count a name the original iterator did not select.
        paths = {path.name: path for path in dir_path.iterdir() if path.name in filenames} if parent_is_dir else {}
        rows = []
        for name in sorted(filenames):
            path = paths.get(name)
            if path is None:
                rows.append({"path": f"output/{subdir}/{name}", "kind": "absent", "is_file": False})
                continue
            before = path.lstat()
            is_file = path.is_file()
            after = path.lstat()
            if (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            ) != (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("Code selected artifact changed during its actual metadata type observation")
            kind = (
                "regular"
                if stat.S_ISREG(before.st_mode)
                else "directory"
                if stat.S_ISDIR(before.st_mode)
                else "symlink"
                if stat.S_ISLNK(before.st_mode)
                else "other"
            )
            rows.append({"path": f"output/{subdir}/{name}", "kind": kind, "is_file": is_file})
        if parent_before is not None:
            parent_after = dir_path.stat()
            if (
                parent_before.st_dev,
                parent_before.st_ino,
                parent_before.st_mode,
                parent_before.st_mtime_ns,
                parent_before.st_ctime_ns,
            ) != (
                parent_after.st_dev,
                parent_after.st_ino,
                parent_after.st_mode,
                parent_after.st_mtime_ns,
                parent_after.st_ctime_ns,
            ):
                raise ValueError("Code selected artifact directory changed during its actual census")
        counts[subdir] = sum(1 for row in rows if row["is_file"])
        observation.setdefault("artifact_census", []).append(
            {
                "category": subdir,
                "parent_is_dir": parent_is_dir,
                "parent_is_symlink": dir_path.is_symlink(),
                "records": rows,
            }
        )
    return counts


# ---------------------------------------------------------------------------
# Pure computation helpers
# ---------------------------------------------------------------------------


def _format_sci(value: float) -> str:
    """Format a small float as LaTeX scientific notation, e.g. ``1e-6`` → ``10^{-6}``."""
    if value == 0:
        return "0"
    exp = int(np.floor(np.log10(abs(value))))
    coeff = value / (10**exp)
    if abs(coeff - 1.0) < 1e-9:
        return f"10^{{{exp}}}"
    return f"{coeff:.1f} \\times 10^{{{exp}}}"


def _step_agency_label(alpha: float) -> str:
    if alpha < 0.3:
        return "conservative"
    if alpha <= 1.0:
        return "near-optimal"
    if alpha < 2.0:
        return "aggressive"
    return "divergent (expected unstable for H = I)"


def _parse_solution_vector(value: str) -> list[float]:
    """Parse the semicolon-delimited solution format emitted by the CSV writer."""
    parts = [part.strip() for part in value.split(";")]
    if not parts or any(not part for part in parts):
        raise ValueError(f"solution must contain one or more numeric values, got {value!r}")
    try:
        solution = [float(part) for part in parts]
    except ValueError as exc:
        raise ValueError(f"solution must contain numeric values, got {value!r}") from exc
    if not all(np.isfinite(component) for component in solution):
        raise ValueError(f"solution must contain finite values, got {value!r}")
    return solution


def _format_table_number(value: float, *, precision: int = 4) -> str:
    """Keep large finite research values readable without changing their data."""
    return f"{value:.{precision}e}" if math.isfinite(value) and abs(value) >= 1e6 else f"{value:.{precision}f}"


def _format_solution_vector(solution: list[float], *, precision: int = 4, compact_large: bool = False) -> str:
    """Format scalar solutions compactly and vector solutions unambiguously."""
    formatted = [
        _format_table_number(value, precision=precision) if compact_large else f"{value:.{precision}f}"
        for value in solution
    ]
    return formatted[0] if len(formatted) == 1 else "[" + ", ".join(formatted) + "]"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_variables(project_root: Path, *, require_analysis_outputs: bool = False) -> dict[str, str]:
    """Generate all manuscript variables from config and analysis outputs.

    Reads ``manuscript/config.yaml`` and analysis outputs from ``output/``.
    Returns a flat mapping of UPPERCASE_KEY → string value for ``{{TOKEN}}``
    substitution.  When data files are absent and *require_analysis_outputs*
    is False (draft mode), fallback sentinel values (``"N/A"``) are used so the
    manuscript renders without crashing.  Pipeline callers should pass
    ``require_analysis_outputs=True`` so missing analysis outputs fail before
    render.

    Args:
        project_root: Root directory of the code project (the directory
            containing ``manuscript/`` and ``output/``).
        require_analysis_outputs: When True, raise if
            ``output/data/optimization_results.csv`` is missing, empty, or
            inconsistent with the configured step-size grid and iteration cap.

    Returns:
        ``dict[str, str]`` with plain UPPERCASE_KEY keys (no surrounding
        braces), ready for
        :func:`infrastructure.rendering.manuscript_injection.write_resolved_manuscript_tree`.
    """
    config = _load_config(project_root)
    exp_cfg = load_experiment_config(project_root)
    results = _load_optimization_results(project_root, required=require_analysis_outputs)
    if require_analysis_outputs:
        refresh = "Run scripts/optimization_analysis.py with the current experiment configuration."
        try:
            reported_steps = tuple(float(row["step_size"]) for row in results)
            iterations = tuple(int(row["iterations"]) for row in results)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid step sizes or iteration counts in optimization_results.csv. {refresh}"
            ) from exc
        if reported_steps != exp_cfg.step_sizes or any(
            count < 0
            or count > exp_cfg.max_iterations
            or (row.get("termination_reason") == "max_iterations" and count != exp_cfg.max_iterations)
            for row, count in zip(results, iterations, strict=True)
        ):
            raise ValueError(
                f"optimization_results.csv does not match the configured step sizes or iteration cap. {refresh}"
            )
    stability = _load_json_report(project_root, "stability_analysis.json")
    metadata_observation = analysis_metadata_observation(project_root)
    artifact_counts = _count_output_artifacts(project_root, observation=metadata_observation)

    variables: dict[str, str] = {}

    # ---- Configuration-derived ----
    paper = config.get("paper", {})
    variables["CONFIG_VERSION"] = paper.get("version", "1.0")

    step_sizes = list(exp_cfg.step_sizes)
    variables["CONFIG_NUM_STEP_SIZES"] = str(len(step_sizes))
    variables["CONFIG_STEP_SIZES_CSV"] = ", ".join(str(s) for s in step_sizes)
    variables["CONFIG_MIN_STEP_SIZE"] = str(min(step_sizes))
    variables["CONFIG_MAX_STEP_SIZE"] = str(max(step_sizes))

    bullets = [f"- $\\alpha = {float(s)}$ ({_step_agency_label(float(s))})" for s in step_sizes]
    variables["CONFIG_STEP_SIZES_BULLETS"] = "\n".join(bullets)

    variables["CONFIG_INITIAL_POINT"] = str(exp_cfg.initial_point)
    variables["CONFIG_MAX_ITERATIONS"] = str(exp_cfg.max_iterations)
    variables["CONFIG_TOLERANCE"] = _format_sci(float(exp_cfg.tolerance))
    variables["CONFIG_CONVERGENCE_TOL"] = _format_sci(float(exp_cfg.convergence_tolerance))

    variables["CONFIG_QUADRATIC_A"] = str(list(exp_cfg.quadratic_A))
    variables["CONFIG_QUADRATIC_B"] = str(list(exp_cfg.quadratic_b))

    stability_starts = list(exp_cfg.stability_starting_points)
    stability_steps = list(exp_cfg.stability_step_sizes)
    variables["CONFIG_NUM_STABILITY_STARTS"] = str(len(stability_starts))
    variables["CONFIG_NUM_STABILITY_STEPS"] = str(len(stability_steps))
    variables["CONFIG_STABILITY_CELLS"] = str(len(stability_starts) * len(stability_steps))
    variables["CONFIG_STABILITY_MIN_STEP"] = str(min(stability_steps))
    variables["CONFIG_STABILITY_MAX_STEP"] = str(max(stability_steps))

    dims = list(exp_cfg.benchmark_dimensions)
    variables["CONFIG_BENCHMARK_DIMS"] = ", ".join(str(d) for d in dims)
    variables["CONFIG_BENCHMARK_MIN_DIM"] = str(min(dims)) if dims else "1"
    variables["CONFIG_BENCHMARK_MAX_DIM"] = str(max(dims)) if dims else "50"

    # ---- Results-derived ----
    if results:
        x_star, f_star = quadratic_optimum(exp_cfg.A_array(), exp_cfg.b_array())
        variables["RESULT_OPTIMUM_X"] = _format_solution_vector([float(v) for v in x_star], precision=1)
        variables["RESULT_OPTIMUM_F"] = f"{f_star:.1f}"

        iterations_list = [int(r["iterations"]) for r in results]
        converged_list = [r["converged"] for r in results]

        variables["RESULT_MIN_ITERATIONS"] = str(min(iterations_list))
        variables["RESULT_MAX_ITERATIONS"] = str(max(iterations_list))
        variables["RESULT_AVG_ITERATIONS"] = f"{np.mean(iterations_list):.0f}"
        variables["RESULT_ALL_CONVERGED"] = "Yes" if all(c == "True" for c in converged_list) else "No"

        n_converged = sum(1 for c in converged_list if c == "True")
        variables["RESULT_NUM_CONVERGED"] = str(n_converged)
        variables["RESULT_CONVERGED_STEP_SIZES"] = ", ".join(
            r["step_size"] for r in results if r["converged"] == "True"
        )
        variables["RESULT_DIVERGED_STEP_SIZES"] = ", ".join(r["step_size"] for r in results if r["converged"] != "True")

        table_rows = []
        for r in results:
            sol = _format_solution_vector(_parse_solution_vector(r["solution"]), compact_large=True)
            obj = float(r["objective_value"])
            iters = int(r["iterations"])
            conv = "Yes" if r["converged"] == "True" else "No"
            termination_reason = r.get("termination_reason") or ("converged" if conv == "Yes" else "unknown")
            table_rows.append(
                f"| {float(r['step_size']):.2f}          "
                f"| {sol:<16} "
                f"| {_format_table_number(obj)}          "
                f"| {iters:<10} "
                f"| {conv:<9} | {termination_reason:<16} |"
            )
        variables["RESULT_TABLE_ROWS"] = "\n".join(table_rows)

        factor_bullets = []
        for r in results:
            alpha = float(r["step_size"])
            rho = abs(1 - alpha)
            if 0 < rho < 1:
                iters_for_eps = int(np.ceil(np.log(1e-6) / np.log(rho)))
                status = f"requiring ~{iters_for_eps} iterations for $\\epsilon = 10^{{-6}}$"
            elif rho >= 1:
                status = "**divergent**"
            else:
                status = "converges in one step ($\\rho = 0$)"
            factor_bullets.append(f"- $\\alpha = {alpha}$: $\\rho \\approx {rho:.2f}$, {status}")
        variables["RESULT_CONVERGENCE_FACTORS"] = "\n".join(factor_bullets)

        best_idx = iterations_list.index(min(iterations_list))
        worst_idx = iterations_list.index(max(iterations_list))
        variables["RESULT_BEST_STEP_SIZE"] = str(float(results[best_idx]["step_size"]))
        variables["RESULT_WORST_STEP_SIZE"] = str(float(results[worst_idx]["step_size"]))
    else:
        logger.warning("No optimization results available — using fallback sentinel values")
        for key in (
            "RESULT_OPTIMUM_X",
            "RESULT_OPTIMUM_F",
            "RESULT_MIN_ITERATIONS",
            "RESULT_MAX_ITERATIONS",
            "RESULT_AVG_ITERATIONS",
            "RESULT_ALL_CONVERGED",
            "RESULT_NUM_CONVERGED",
            "RESULT_CONVERGED_STEP_SIZES",
            "RESULT_DIVERGED_STEP_SIZES",
            "RESULT_BEST_STEP_SIZE",
            "RESULT_WORST_STEP_SIZE",
        ):
            variables[key] = "N/A"
        variables["RESULT_TABLE_ROWS"] = "| N/A | N/A | N/A | N/A | N/A | N/A |"
        variables["RESULT_CONVERGENCE_FACTORS"] = "- No data available"

    # ---- Stability-derived ----
    variables["STABILITY_SCORE"] = f"{float(stability.get('stability_score', 0.0)):.2f}"
    variables["STABILITY_FUNCTION"] = str(stability.get("function_name", "N/A"))

    # ---- Artifact counts ----
    variables["ARTIFACT_FIGURES"] = str(artifact_counts.get("figures", 0))
    variables["ARTIFACT_DATA_FILES"] = str(artifact_counts.get("data", 0))
    variables["ARTIFACT_REPORTS"] = str(artifact_counts.get("reports", 0))
    variables["ARTIFACT_TOTAL"] = str(sum(artifact_counts.values()))

    # ---- Provenance ----
    variables["CONFIG_HASH"] = _compute_config_hash(project_root)
    # Deterministic when SOURCE_DATE_EPOCH is set (pipeline deterministic mode)
    # so the rendered manuscript is byte-stable; wall-clock otherwise.
    variables["GENERATION_TIMESTAMP"] = _build_timestamp(observation=metadata_observation)
    variables["PYTHON_VERSION"] = platform.python_version()
    variables["NUMPY_VERSION"] = np.__version__
    system, machine = platform.system(), platform.machine()
    variables["PLATFORM"] = f"{system} {machine}"
    if metadata_observation is not None:
        metadata_observation["runtime"] = {
            "python_version": variables["PYTHON_VERSION"],
            "python_runtime_version": sys.version,
            "numpy_version": variables["NUMPY_VERSION"],
            "system": system,
            "machine": machine,
        }
        # Retain the actual calls under the real completed write/read scope.
        # The independent native join checks this companion and the eventual
        # flat variables write. The companion is deliberately outside the
        # fixed Stage02 artifact-name census, so hydration cannot count itself.
        retain_analysis_metadata(project_root, metadata_observation)

    # ---- Author / keyword metadata ----
    authors = config.get("authors", [])
    variables["CONFIG_FIRST_AUTHOR"] = authors[0].get("name", "Unknown") if authors else "Unknown"
    variables["CONFIG_KEYWORDS"] = ", ".join(config.get("keywords", []))

    logger.info("Generated %d manuscript variables", len(variables))
    return variables


def save_variables(variables: dict[str, str], output_path: Path) -> Path:
    """Persist *variables* as JSON for downstream rendering and debugging.

    Args:
        variables: The flat UPPERCASE_KEY → value mapping from
            :func:`generate_variables`.
        output_path: Destination ``.json`` file (parent is created if absent).

    Returns:
        Resolved path to the written file.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_analysis_bytes(
        project_root(),
        output_path,
        json.dumps(variables, indent=2, sort_keys=True, ensure_ascii=False).replace("\n", os.linesep).encode("utf-8"),
    )
    logger.info("Saved %d variables to %s", len(variables), output_path)
    return output_path
