# Experimental Setup {#sec:experimental_setup}

The default experiment is a small deterministic scalar quadratic. The configuration and generated outputs supply the numeric values for this study.

## Problem Definition

The optimization target is the quadratic objective function defined in [@eq:quadratic_objective]:

$$
f(x) = \frac{1}{2} x^T A x - b^T x
$$ {#eq:quadratic_objective}

with $A = [(1.0,)]$ and $b = [1.0]$, yielding the analytical optimum at $x^* = 1.0$ with $f(x^*) = -0.5$.

## Parameter Space

The experiment systematically varies the gradient descent step size across 4 values:

- $\alpha = 0.25$ (conservative)
- $\alpha = 1.0$ (near-optimal)
- $\alpha = 1.5$ (aggressive)
- $\alpha = 2.5$ (divergent (expected unstable for H = I))

The configured step-size comparison starts from the initial point $x_0 = 0.0$ and uses a convergence tolerance of $\|{\nabla f}\| < 10^{-8}$ with a maximum iteration limit of $N_{\max} = 80$.

## Numerical Stability Grid

To validate robustness, the optimizer is exercised across a grid of 3 starting points and 3 step sizes, producing 9 total evaluations. This finite sweep measures sensitivity to the selected initial points and step sizes; it does not establish convergence outside the contractive region or before every iteration cap. The stability metric is computed for the `quadratic_function` objective via `infrastructure.scientific.stability.check_numerical_stability()`.

## Dimensional Scaling

Performance benchmarking spans problem dimensions $d \in \{1, 2, 5\}$, from the scalar case ($d = 1$) to moderate dimensionality ($d = 5$), using identity-Hessian quadratics to isolate algorithmic scaling from problem conditioning effects. The tracked `output/reports/performance_benchmark.json` records fixed inputs, exact objective values, and validation checks. Wall-clock timing is retained only as a runtime diagnostic because host load and hardware make microsecond values unsuitable as pinned reproducibility claims.

## Computational Environment

- **Python**: 3.14.10
- **NumPy**: 2.4.2
- **Platform**: Darwin arm64
- **Generated**: 2026-12-08T20:41:10Z

## Pipeline ordering

Typical `template_code_project` analysis order (see `scripts/pipeline/stage_02_analysis.py` discovery) is:

1. `optimization_analysis.py` — writes `output/data/optimization_results.csv`, `output/figures/*.png`, and JSON reports under `output/reports/`.
2. `z_generate_manuscript_variables.py` — reads the CSV and YAML, emits `output/data/manuscript_variables.json`, and writes substituted copies to `output/manuscript/` for rendering.
3. `generate_api_docs.py` — refreshes API markdown consumed by documentation targets.

PDF compilation then reads from `output/manuscript/` so that figure paths and numeric tables match the analysis that just completed.

## Relation to figures

| Figure ([@sec:results]) | Primary inputs |
|--------------------|------------------|
| Convergence trajectories | `experiment.step_sizes`, `initial_point`, `tolerance`, `max_iterations` |
| Step-size sensitivity | Stable step sizes in `src/template_code_project/core/sweeps.py` and the configured iteration cap |
| Convergence rate | Same trajectories as above; tolerance line uses `convergence_tolerance` |
| Complexity diagnostic | Iteration counts and objective errors from the configured sweep, plus theoretical curves |
| Stability heatmap | `stability_starting_points` $\times$ `stability_step_sizes` |
| Dimensional benchmark | `benchmark_dimensions`, fixed $\alpha=0.1$, internal tol $10^{-10}$ |

This table is descriptive documentation only; it is not executed as code during the build.
