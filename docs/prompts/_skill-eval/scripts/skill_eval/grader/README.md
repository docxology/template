# Heuristic expectation grader

[`grade_output`](__init__.py) grades response text against expectations and
returns a result containing the per-expectation judgments and summary.
[`rules.py`](rules.py) owns the keyword and heuristic rules,
[`stages.py`](stages.py) recognizes canonical stage labels, and
[`tokens.py`](tokens.py) supports token matching.

The judgments provide synthetic regression evidence for the
[evaluation harness](../../../README.md).
