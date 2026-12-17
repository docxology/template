# Skill evaluation entry points

The [evaluation harness](../README.md) documents the working directory,
outputs and supported workflows.

| Script | Use |
| --- | --- |
| [`run_eval_harness.py`](run_eval_harness.py) | Run synthetic evaluations, compare an existing workspace or save a local baseline. |
| [`grade_eval_output.py`](grade_eval_output.py) | Read a response and an expectations JSON file, then write grading JSON to the requested file. |
| [`generate_review.py`](generate_review.py) | Generate static review HTML for a run directory. |

The [`skill_eval` package](skill_eval/README.md) owns the implementation.
