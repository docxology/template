# Reproducibility Certification {#sec:reproducibility}

This section records the configuration, generated artifacts, and numerical checks used for reproduction.

## Configuration Provenance

| Property                          | Value                 |
| --------------------------------- | --------------------- |
| Config hash (SHA-256, truncated)  | `{{CONFIG_HASH}}`     |
| Paper version                     | {{CONFIG_VERSION}}    |
| First author                      | {{CONFIG_FIRST_AUTHOR}} |
| Keywords                          | {{CONFIG_KEYWORDS}}   |

The configuration hash identifies the YAML read by manuscript hydration. Re-run `scripts/optimization_analysis.py` before hydrating after an experiment change. Strict hydration checks that the CSV follows the configured step-size order and iteration cap.

## Generated Artifact Registry

The analysis pipeline produced the following artifacts, each validated by `infrastructure.validation.output.validator`:

| Category                           | Count                  |
| ---------------------------------- | ---------------------- |
| Publication-quality figures        | {{ARTIFACT_FIGURES}}   |
| Structured data files (CSV/JSON)   | {{ARTIFACT_DATA_FILES}} |
| Analysis reports                   | {{ARTIFACT_REPORTS}}   |
| **Total artifacts**                | **{{ARTIFACT_TOTAL}}** |

## Numerical Validation Summary

### Convergence Verification

Within the configured grid, **{{RESULT_NUM_CONVERGED}}** of **{{CONFIG_NUM_STEP_SIZES}}** runs satisfied `gradient_descent()` convergence (`{{RESULT_ALL_CONVERGED}}` indicates whether every row in `optimization_results.csv` converged).

- Converged step sizes: {{RESULT_CONVERGED_STEP_SIZES}}
- Non-convergent or hit-iteration-cap step sizes: {{RESULT_DIVERGED_STEP_SIZES}}
- Smallest recorded iteration count: {{RESULT_MIN_ITERATIONS}} (at $\alpha = {{RESULT_BEST_STEP_SIZE}}$)
- Largest recorded iteration count: {{RESULT_MAX_ITERATIONS}} (at $\alpha = {{RESULT_WORST_STEP_SIZE}}$)
- Mean iterations across all rows: {{RESULT_AVG_ITERATIONS}}

### Numerical Stability

Stability score from `infrastructure.scientific.stability`: **{{STABILITY_SCORE}}** (out of 1.00)

The stability analysis tested {{CONFIG_STABILITY_CELLS}} parameter combinations ({{CONFIG_NUM_STABILITY_STARTS}} starting points $\times$ {{CONFIG_NUM_STABILITY_STEPS}} step sizes), recording termination accuracy across this finite gradient-descent grid. This is distinct from the reported stability score, which checks scalar objective evaluations and does not certify convergence of every optimization trajectory.

### Benchmark Demonstration

This exemplar also demonstrates `infrastructure.benchmark`. The thin orchestrator `scripts/04_benchmark_stage.py` calls `src/template_code_project/core/benchmark_support.py`, which evaluates the pure `quadratic_function` across fixed seeded inputs and turns reproducible completion, finiteness, and output-stability facts into boolean rubric checks. Those checks are scored through `infrastructure.benchmark.score_rubric` against a weighted `RubricSet`, then rendered with `scores_to_markdown` into the byte-stable `output/reports/benchmark_report.json` with a deterministic objective-value figure. Real timing still executes as a runtime diagnostic, but it is not serialized into tracked evidence.

## Madlib Injection Verification

The manuscript uses generated variables for measured outcomes. The formulas and methods come from the authored source.

- **Configuration variables**: Drawn from `manuscript/config.yaml` (`experiment:` section)
- **Result variables**: Computed from `output/data/optimization_results.csv`
- **Stability variables**: Extracted from `output/reports/stability_analysis.json`
- **Provenance variables**: Generated at substitution time (timestamps, hashes, versions)

After changing an experiment setting, regenerate the analysis and hydrate the manuscript from those outputs before running the reader and publication checks.
