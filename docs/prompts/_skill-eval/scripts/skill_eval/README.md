# Internal skill evaluation package

[`runner.py`](runner.py) coordinates full and existing-workspace runs.
[`config.py`](config.py) defines case mappings and default paths.
[`responses.py`](responses.py) builds deterministic response fixtures, and the
[grader](grader/README.md) evaluates their expectations.

[`workspace.py`](workspace.py) reads retained benchmark and grading data.
[`benchmark.py`](benchmark.py) aggregates results, [`report.py`](report.py)
formats summaries and comparisons, and [`review.py`](review.py) writes
the HTML review. Use the [script entry points](../README.md) to operate
the harness.
