# Results {#sec:results}

The results come from `scripts/optimization_analysis.py` and are read from its CSV, figures, and JSON reports. The manuscript inserts the quantitative tables and summaries during hydration.

## Convergence Analysis

### Convergence Trajectories

[@fig:convergence] compares gradient-descent trajectories from the configured initial point $x_0 = 0.0$. The update is $x_{k+1} = x_k - \alpha \nabla f(x_k)$.

![Objective value $f(x_k)$ versus iteration $k$ at 4 configured step sizes. The plot uses the objective histories returned by the same `gradient_descent()` runs recorded in [@tbl:opt_results]. The y-axis limits keep the contracting trajectories visible. The dashed reference marks the analytic optimum $f(x^\ast)=-0.5$.](../figures/convergence_plot.png){#fig:convergence}

**Key observations from [@fig:convergence]:**

1. **Fastest termination**. The row for $\alpha=1.0$ records 1 iteration(s). [@tbl:opt_results] gives the convergence flag and reason for every termination.
2. **Agency categories**. The grid samples conservative ($\alpha<0.3$), near-optimal ($0.3\leq\alpha\leq1$), aggressive ($1<\alpha<2$), and unstable ($\alpha\geq2$) settings.
3. **Stability boundary**. On the unit Hessian, $0<\alpha<2$ contracts. At $\alpha=2$ a nonzero error oscillates without decay, and for $\alpha>2$ it grows.

### Step Size Sensitivity Analysis

[@fig:step_sensitivity] examines how the choice of step size affects the convergence path and solution quality. The analysis reveals the trade-off between convergence speed and numerical stability.

![Sensitivity sweep on the separate stable grid defined in `src/template_code_project/core/sweeps.py`. Left, iterations at termination compared with the configured cap $N_{\max}=80$. Reaching the cap can leave a nonzero error. Right, final objective values against the initial and analytic optimum references.](../figures/step_size_sensitivity.png){#fig:step_sensitivity}

## Quantitative Results

The optimization analysis writes `output/data/optimization_results.csv` through `template_code_project.analysis.experiments.save_optimization_results`, orchestrated by `projects/templates/template_code_project/scripts/optimization_analysis.py`. That CSV is the source of truth for [@tbl:opt_results]; the supported [`infrastructure.reporting`](https://github.com/docxology/template/blob/main/infrastructure/reporting/__init__.py) API supplies reusable pipeline and cross-project summaries. Rows follow `experiment.step_sizes` in `config.yaml`; the body rows below are injected at render time from that CSV (`RESULT_TABLE_ROWS` in `scripts/z_generate_manuscript_variables.py`).

| Step Size (α) | Final Solution | Objective Value | Iterations | Converged | Termination |
|---------------|----------------|-----------------|------------|-----------|-------------|
| 0.25          | 1.0000           | -0.5000          | 65         | Yes       | converged        |
| 1.00          | 1.0000           | -0.5000          | 1          | Yes       | converged        |
| 1.50          | 1.0000           | -0.5000          | 27         | Yes       | converged        |
| 2.50          | -1.2226e+14      | 7.4743e+27          | 80         | No        | max_iterations   |

: Gradient descent outcomes per configured step size: state at termination, iteration count capped by $N_{\max} = 80$, the `converged` flag from `gradient_descent()` using $\|\nabla f\| < 10^{-8}$, and its structured termination reason. A `non_finite` row stops before an overflowing update is serialized and retains the last finite iterate. {#tbl:opt_results}

## Convergence Rate Analysis

### Theoretical vs Empirical Convergence

Modern convergence analysis builds on foundational work in gradient methods [@nesterov2013gradient].

[@fig:convergence_rate] provides a comparative analysis of convergence rates across different step sizes, validating theoretical predictions against empirical results.

![Absolute objective error $|f(x_k)-f(x^\ast)|$ on a logarithmic y-axis. For the unit-Hessian example, a nonzero error has slope $2\log_{10}\rho(\alpha)$ until numerical precision limits the comparison. The exact step $\alpha=1$ makes the error zero in one update. The dashed line shows the configured plotting reference $\varepsilon=10^{-8}$.](../figures/convergence_rate_comparison.png){#fig:convergence_rate}

For the scalar problem with $A = 1$ and optimum $x^\ast = b$, one step of gradient descent with fixed $\alpha$ gives
$$
x_{k+1} - x^\ast = (1 - \alpha)(x_k - x^\ast),
$$ {#eq:scalar_linear_update}
so the distance to the minimizer contracts by $\rho(\alpha) = |1 - \alpha|$ per iteration whenever $\rho < 1$. Equivalently, for the objective (which is a translated quadratic in $x$),
$$
|f(x_{k+1}) - f(x^\ast)| \approx \rho(\alpha)^2 \, |f(x_k) - f(x^\ast)|
$$ {#eq:convergence_bound}
in the neighbourhood of $x^\ast$ for this model (the per-iteration objective contraction in [@eq:convergence_bound]), which explains the straight-line segments on the log--error plot in [@fig:convergence_rate] for stable $\alpha$.

Our experimental grid uses $\alpha \in \{0.25, 1.0, 1.5, 2.5\}$, spanning conservative, near-optimal, aggressive, and divergent regimes for $H = I$.

### Error Bounds

For the unit Hessian, the exact-arithmetic iterate error follows [@eq:scalar_linear_update]. For $k\geq 1$,

$$
|x_k-x^\ast| = |1-\alpha|^k\,|x_0-x^\ast|.
$$ {#eq:error_bound}

For $0<\alpha<1$, the error decreases without a sign change. For $1<\alpha<2$, the sign alternates as the magnitude decreases. The boundary $\alpha=2$ preserves the error magnitude, and $\alpha>2$ increases it for a nonzero initial error. [@tbl:opt_results] records the actual termination status under the configured cap.

### Performance Metrics

**Iteration complexity.** For $0<\rho(\alpha)<1$, reducing the iterate error to at most a fraction $\epsilon$ of its initial magnitude requires

$$
k \geq \frac{\log(\epsilon)}{\log(\rho)}
$$ {#eq:iteration_complexity}

Here $\rho(\alpha)=|1-\alpha|$ and $0<\epsilon<1$. When $\rho=0$, one update reaches the minimizer.

Per-step contraction factors $\rho = |1-\alpha|$ and qualitative iteration demand for small fixed $\epsilon$ (see [@eq:iteration_complexity]) are:

- $\alpha = 0.25$: $\rho \approx 0.75$, requiring ~49 iterations for $\epsilon = 10^{-6}$
- $\alpha = 1.0$: $\rho \approx 0.00$, converges in one step ($\rho = 0$)
- $\alpha = 1.5$: $\rho \approx 0.50$, requiring ~20 iterations for $\epsilon = 10^{-6}$
- $\alpha = 2.5$: $\rho \approx 1.50$, **divergent**

## Performance Analysis

### Convergence Speed

Among contractive step sizes for the unit Hessian, those closer to $\alpha=1$ reduce the error faster. The recorded iteration counts also reflect the gradient tolerance and iteration cap.

### Solution Accuracy

3 of 4 tested step sizes satisfied the configured gradient tolerance:

- Target solution: $x = 1.0$ (relative error $< 10^{-4}$ for converged settings)
- Target objective: $f(x) = -0.5$ (absolute error $< 10^{-8}$ for converged settings)

For a positive-definite quadratic, contraction requires $0 < \alpha < 2/\lambda_{\max}$. At the unit-Hessian boundary $\alpha=2$, the error alternates without contracting; for $\alpha>2$, it grows when the initial point is not already the optimum. The configured divergent runs therefore illustrate the instability region rather than uniform convergence.

## Algorithm Characteristics

### Strengths

- **Simplicity**: Easy to implement and understand
- **Generality**: Applicable to any differentiable objective function
- **Reliability**: Converges for convex functions under appropriate conditions

### Limitations

- **Step size sensitivity**: Performance depends critically on step size selection
- **Local convergence**: May converge to local minima in non-convex problems
- **Fixed step size**: No adaptation to problem characteristics

## Computational Performance

### Algorithm Complexity Visualization

[@fig:complexity] provides a visualization of the algorithm's computational characteristics, including time and space complexity analysis across different problem scales.

![Six-panel diagnostic from `generate_complexity_visualization()` (3×2 grid).](../figures/algorithm_complexity.png){#fig:complexity}

The panels in [@fig:complexity] encode the following diagnostics:

- **Top left**. Each bar records the termination iteration for a configured step size. [@tbl:opt_results] lists the convergence flag and termination reason.
- **Top right**. Each bar gives the final log-scale objective error. The dashed reference uses `experiment.convergence_tolerance`.
- **Middle left**: empirical iterations (solid) versus the smooth proxy $1/(2\alpha(1-\alpha))$ (dashed) on log axes — a shape comparison, not a tight count prediction for every $\alpha$.
- **Middle right**: per-step error contraction factor $\rho=|1-\alpha|$ from the unit-Hessian linear recurrence ([@eq:scalar_linear_update]); the dashed reference at $\rho=1$ separates stable bars (left of it) from divergent ones (right).
- **Bottom left**: stable step-size region width $2/L$ per backend profile ($H=I,2I,5I,10I$) with the optimal $\alpha^\ast=1/L$ overlaid.
- **Bottom right**: cross-profile contraction curves $\rho(\alpha)=|1-\alpha L|$ with dotted verticals at each $2/L$ stability boundary.

The algorithm demonstrates efficient performance for small-scale optimization problems:

- **Time complexity**. The scalar example uses constant work per iteration. The dimensional benchmark uses a dense matrix-vector multiply, which takes $O(d^2)$ work per iteration.
- **Space complexity**. The dense matrix uses $O(d^2)$ storage. The optimizer also stores an objective history with one scalar per iteration.
- **Convergence**: Fastest at $\alpha = 1.0$ (1 iteration), average 43 iterations

The benchmark illustrates these relationships over the configured small dimensions.

### Performance Benchmarking

[@fig:benchmark] shows deterministic computational work and convergence iterations for `gradient_descent()` on identity-Hessian quadratics of dimension $d \in \{1, 2, 5\}$.

![Deterministic dimensional benchmark from `generate_benchmark_visualization()`. Dimensions $d \in \{1, 2, 5\}$ run on identity-Hessian quadratics with $\alpha=0.1$ and gradient tolerance $10^{-10}$. **Left**: the work proxy $d \times \text{iterations}$ counts the vector dimensions across the recorded iterations. **Right**: exact iterations to convergence. Wall-clock microseconds are intentionally excluded because they vary with hardware and host load. The similar iteration counts are expected because $\kappa(I_d)=1$ and the contraction factor $\rho=|1-\alpha|=0.9$ is dimension-independent.](../figures/performance_benchmark.png){#fig:benchmark}

### Numerical Stability Analysis

[@fig:stability] maps the final objective error across 3 configured starting points and 3 configured step sizes.

![Numerical stability heatmap. Each of the 9 cells shows $\log_{10}|f(x)-f(x^\ast)|$ at termination for one starting point and step size, with a lower floor for plotting. The configured iteration cap applies to every cell. The right panel shows the separate scalar objective stability score, 1.00 out of 1.00.](../figures/stability_analysis.png){#fig:stability}

### Performance Metrics Summary

**Iteration statistics (configured grid, including non-converged runs):**

- Smallest iteration count recorded: 1
- Largest iteration count recorded: 80
- Mean iterations across rows in [@tbl:opt_results]: 43

**Numerical Accuracy:**

- Solution precision: $< 10^{-4}$ relative error (for converged step sizes)
- Objective accuracy: $< 10^{-8}$ absolute error (for converged step sizes)
- Gradient tolerance: $< 10^{-8}$ achieved for converged cases

## Validation

The implementation was validated through the comprehensive `tests/` suite:

- **Integration tests** verifying algorithm convergence and visualization pipelines.
- **Infrastructure tests** covering all underlying mechanisms across `infrastructure.reporting`, `infrastructure.validation`, and `infrastructure.rendering`.
- **Numerical accuracy** checks verified systematically using PyTest.

Passing the declared suite and its 90% coverage floor provides evidence for the tested core logic, convergence detection, and logging pathways. It does not prove correctness for every input or replace scientific validation.

## Discussion

The results report the convergence flag and termination reason for each configured step size. For the unit Hessian, $\rho(\alpha)=|1-\alpha|$ decreases toward $\alpha=1$ and increases after it. [@tbl:opt_results] and the figures document this finite sweep under the configured tolerance and cap.

Successful generation and reference resolution establish this artifact path for the tested candidate; they do not establish absolute renderer reliability or replace visual inspection of its output.
