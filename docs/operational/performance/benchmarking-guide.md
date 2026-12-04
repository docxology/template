# Performance Benchmarking Guide

**Purpose:** Establish standards for measuring, reporting, and optimizing performance in the Research Project Template.

**Audience:** Developers optimizing infrastructure modules, project algorithms, and pipeline execution.

---

## 1. When to Benchmark

Benchmark when:

- Adding new computational functionality to `infrastructure/` or `projects/*/src/`
- Changing algorithmic complexity (e.g., O(n²) → O(n log n))
- Modifying I/O patterns or data processing
- Observing slowdowns in pipeline stage execution
- Comparing alternative implementations

---

## 2. Tooling

### Built-in Profiling

Use `@monitor_performance(...)` for wall time, process CPU time, and optional
Python allocations tracked with `tracemalloc`. Read the process-local history
from `get_code_profiler()`.

```python
from infrastructure.core.runtime.function_profiler import get_code_profiler, monitor_performance


@monitor_performance("sum_squares")
def sum_squares(size: int) -> int:
    return sum(value * value for value in range(size))


sum_squares(100_000)
print(get_code_profiler().metrics_history[-1].to_dict())
```

### CPython 3.15 sampling

Use the [locked CPython 3.15 sampling recipe](../../maintenance/python-runtime-support.md#profiling-on-cpython-315)
to profile the PDF validation entry point. Read the generated file with the
same interpreter and environment.

```bash
UV_PROJECT_ENVIRONMENT="$profile_dir/venv" uv run --locked --python 3.15 \
    python -m pstats "$profile_dir/template-cpu.pstats"
```

Enter `sort cumulative` and `stats 20` at the prompt to examine the leading
function entries. Wall-mode results estimate time from samples. For work delegated to
Python child processes, profile the child workload directly or request child
profiles using the sampler's `--subprocesses` option. Record input, runtime,
lockfile, and hardware, then use repeated unprofiled runs to measure changes.

### Deterministic call profiling

Use `cProfile` on the supported runtime when you need call counts for a
directly executed Python workload. The sampler and call profiler both emit
files that `pstats` can read.

### Memory profiling

Use `tracemalloc` snapshots before and after the same operation to compare
live Python allocations, or use stage telemetry to inspect stage-end RSS.

### Timing with `time`

Simple wall-clock timing for quick checks:

```python
import time

start = time.perf_counter()
result = compute()
elapsed = time.perf_counter() - start
logger.info(f"Computation took {elapsed:.3f}s")
```

---

## 3. Benchmark Structure

Infrastructure microbenchmarks live under
[`tests/infra_tests/benchmark/`](../../../tests/infra_tests/benchmark/). Mark
timed tests with `@pytest.mark.bench` and use the `pytest-benchmark` fixture.
Apply the same input, seed, and test settings to each revision and verify the
workload's result. See the [invocation](#invocation) below.

## 4. Reporting Metrics

The pipeline writes `reports/telemetry.json` and `reports/telemetry.txt` under
the project runtime output directory, typically
`projects/<name>/output/`. The report includes stage wall time and, when
resource tracking is enabled and available, stage-end RSS and CPU usage.
Function-level measurements from `@monitor_performance` live in the process-local
profiler history. [Telemetry configuration and output](../../../infrastructure/core/telemetry/README.md)

## 5. Performance Standards

Use comparable workloads and repeated, unprofiled measurements when setting
or evaluating a performance target. The telemetry collector reports stages
whose duration exceeds `slow_stage_multiplier` times the average stage
duration in the run. The multiplier is configured in the pipeline YAML's
`telemetry` block. See [Regression Detection](#7-regression-detection) for
the hosted import-time check.

## 6. Optimization Checklist

- [ ] Profile before optimizing — identify actual bottleneck
- [ ] Use vectorized NumPy operations, not Python loops
- [ ] Cache expensive lookups with `@lru_cache`
- [ ] Batch I/O operations (read/write in chunks)
- [ ] Avoid redundant recomputation (store intermediate results)
- [ ] Use appropriate data structures (dict vs list vs set)
- [ ] For large datasets, consider memory-mapped files (`np.memmap`)
- [ ] Parallelize independent work with `concurrent.futures` or `multiprocessing`
- [ ] Move heavy work to `src/`, keep `scripts/` thin

---

## 7. Regression Detection

The `performance` job in [Hardening CI](../../../.github/workflows/hardening.yml)
checks `infrastructure.core` and the public projects' `src` imports. A
successfully measured import over five seconds fails the job. The Hardening
Gate requires that job to succeed. Project measurements include subprocess
startup. The job logs skipped imports and reports aggregate time for reference.

The same job runs the microbenchmarks for trend comparison and uploads
`bench-results.json` when available. See the [benchmark invocation](#invocation)
to produce the same JSON locally.

## 8. Pipeline Bottleneck Analysis

1. Open `reports/telemetry.json` under the pipeline's runtime output directory.
2. Identify a slow stage, then profile the script or module that performs the
   work using the [tooling above](#2-tooling).
3. For analysis subprocess timings, use the [analysis-pipeline benchmarks](#12-project-setup-hook--analysis-pipeline-benchmarks).
4. Repeat the workload with matching inputs after a change and confirm the
   resulting outputs agree.

## 9. Memory Leak Detection

Start `tracemalloc` before the operation. Compare snapshots at the same point
in repeated iterations after warm-up, then inspect growing allocation sites.
For stage-level RSS, inspect the [telemetry reports](#4-reporting-metrics).

## 10. Parallel Work

Profile the individual worker workload when deciding where to spend effort.
For parallel runs, record the worker count and compare elapsed time and results
at the same workload size.

## 11. Documentation Changes

When performance characteristics change:

- Update docstrings with complexity notes (e.g., "O(n log n) sorting")
- Revise README.md benchmarks section if applicable
- Add performance regression notes to CHANGELOG.md

---

## 12. Project-setup-hook + analysis-pipeline benchmarks

**Location:** [`tests/infra_tests/benchmark/`](../../../tests/infra_tests/benchmark/)
**Marker:** `@pytest.mark.bench` — skipped by default; opt-in only.
**Driver:** `pytest-benchmark` ≥ 5 (declared in `pyproject.toml#[dependency-groups].dev`).
**Policy:** Zero-mocks. Real `tmp_path` filesystems, real subprocesses, real `pytest-benchmark` fixtures.

### Invocation

```bash
uv run --locked pytest tests/infra_tests/benchmark/ -m bench --benchmark-only \
    --benchmark-min-rounds=3 --benchmark-json=bench-results.json --timeout=180
```

The Hardening workflow publishes its local JSON as `bench-results` when
available. The benchmark command's exit status is informational in the
workflow. [Hardening CI](../../../.github/workflows/hardening.yml)

The single-script analysis case records three measured rounds after a warm-up.
The five- and twenty-five-script cases each run once from cold. Their 60- and
180-second caps are timeout budgets. [Benchmark implementation](../../../tests/infra_tests/benchmark/test_analysis_pipeline_bench.py)

### What each bench measures

| Bench | Subject | Operation |
| --- | --- | --- |
| A | `find_setup_hook` (no-hook miss) | `Path.is_file()` lookups on a hook-less project |
| B | `find_setup_hook` (Python-hook hit) | `Path.is_file()` resolving to `setup_hook.py` |
| C | `run_project_setup_hook` (no hook) | Pure no-op early return |
| D | `run_project_setup_hook` (trivial Python hook) | Real `subprocess.run` of an exit-0 hook |
| E1 | `run_analysis_pipeline` N=1 | One trivial script via real subprocess |
| E5 | `run_analysis_pipeline` N=5 | Five trivial scripts in sequence |
| E25 | `run_analysis_pipeline` N=25 | Twenty-five trivial scripts in sequence |

### Comparing results

Record the runtime, operating system, hardware, command, and source revision.
Compare medians from repeated measurements of the same setup-hook lookup or
analysis workload. Repeat the single-round cases across independent runs when
you need a stable comparison. The JSON and CLI output report timing units and
summary statistics.
