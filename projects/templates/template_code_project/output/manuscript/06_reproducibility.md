# Reproducibility Certification {#sec:reproducibility}

This section records the configuration, generated artifacts, and numerical checks used for reproduction.

## Configuration Provenance

| Property                          | Value                 |
| --------------------------------- | --------------------- |
| Config hash (SHA-256, truncated)  | `2164234994012192`     |
| Paper version                     | 3.0.0    |
| First author                      | Daniel Ari Friedman |
| Keywords                          | optimization algorithms, gradient descent, convergence analysis, numerical methods, mathematical programming, reproducible research, infrastructure automation   |

The configuration hash identifies the YAML read by manuscript hydration. Re-run `scripts/optimization_analysis.py` before hydrating after an experiment change. Strict hydration checks that the CSV follows the configured step-size order and iteration cap.

## Generated Artifact Registry

The analysis pipeline produced the following artifacts, each validated by `infrastructure.validation.output.validator`:

| Category                           | Count                  |
| ---------------------------------- | ---------------------- |
| Publication-quality figures        | 7   |
| Structured data files (CSV/JSON)   | 3 |
| Analysis reports                   | 6   |
| **Total artifacts**                | **16** |

## Numerical Validation Summary

### Convergence Verification

Within the configured grid, **3** of **4** runs satisfied `gradient_descent()` convergence (`No` indicates whether every row in `optimization_results.csv` converged).

- Converged step sizes: 0.25, 1.0, 1.5
- Non-convergent or hit-iteration-cap step sizes: 2.5
- Smallest recorded iteration count: 1 (at $\alpha = 1.0$)
- Largest recorded iteration count: 80 (at $\alpha = 2.5$)
- Mean iterations across all rows: 43

### Numerical Stability

Stability score from `infrastructure.scientific.stability`: **1.00** (out of 1.00)

The stability analysis tested 9 parameter combinations (3 starting points $\times$ 3 step sizes), recording termination accuracy across this finite gradient-descent grid. This is distinct from the reported stability score, which checks scalar objective evaluations and does not certify convergence of every optimization trajectory.

### Benchmark Demonstration

This exemplar also demonstrates `infrastructure.benchmark`. The thin orchestrator `scripts/04_benchmark_stage.py` calls `src/template_code_project/core/benchmark_support.py`, which evaluates the pure `quadratic_function` across fixed seeded inputs and turns reproducible completion, finiteness, and output-stability facts into boolean rubric checks. Those checks are scored through `infrastructure.benchmark.score_rubric` against a weighted `RubricSet`, then rendered with `scores_to_markdown` into the byte-stable `output/reports/benchmark_report.json` with a deterministic objective-value figure. Real timing still executes as a runtime diagnostic, but it is not serialized into tracked evidence.

## Madlib Injection Verification

The manuscript uses generated variables for measured outcomes. The formulas and methods come from the authored source.

- **Configuration variables**: Drawn from `manuscript/config.yaml` (`experiment:` section)
- **Result variables**: Computed from `output/data/optimization_results.csv`
- **Stability variables**: Extracted from `output/reports/stability_analysis.json`
- **Provenance variables**: Generated at substitution time (timestamps, hashes, versions)

After changing an experiment setting, regenerate the analysis and hydrate the manuscript from those outputs before running the reader and publication checks.
