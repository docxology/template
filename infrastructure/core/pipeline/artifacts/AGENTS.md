# infrastructure/core/pipeline/artifacts/ — Artifact Manifest Package

## Purpose

Stable output inventory scanning and stage artifact manifest I/O for pipeline
reproducibility controls. Split from the former single-module `artifacts.py`
(898 lines) to satisfy the line-count gate; the public import path is unchanged.

## Layout

| Module | Responsibility |
| --- | --- |
| [`__init__.py`](__init__.py) | Public artifact inventory and manifest exports |
| [`_inventory.py`](_inventory.py) | Git-ignore evaluation, stable shippable output inventory |
| [`_manifest.py`](_manifest.py) | Manifest schema, write/aggregate/validate, `declared_output_paths` |

## Contracts

- Callers import from `infrastructure.core.pipeline.artifacts` only.
- `declared_output_paths` is the canonical output contract parser.
- `_git_ignore_matches` is exported for infra tests that pin git-ignore semantics.
- Manifest fingerprints substitute `<runner-chrome>` for a `*.puppeteer.json` top-level
  `executablePath`: that field records runner-resolved Chrome state, not published
  bytes, so size and SHA-256 stay stable across runners while every other field
  remains covered. Unparseable or oversized sidecars fall back to raw bytes.

## Verification

```bash
uv run pytest tests/infra_tests/core/test_pipeline_control_artifacts.py \
  tests/infra_tests/core/pipeline/test_artifact_finalization.py -q
uv run python scripts/gates/module_line_count_check.py
```

## See Also

- [`README.md`](README.md)
- [`../AGENTS.md`](../AGENTS.md)
