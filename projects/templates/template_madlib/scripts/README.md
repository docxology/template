# Scripts

Scripts are thin orchestrators.

```bash
uv run python projects/templates/template_madlib/scripts/01_generate_madlib_artifacts.py
uv run python projects/templates/template_madlib/scripts/z_generate_manuscript_variables.py
uv run python projects/templates/template_madlib/scripts/02_validate_outputs.py
```

The root analysis stage uses the allowlist in `manuscript/config.yaml` and runs these in order.

| Script | Responsibility |
| --- | --- |
| `01_generate_madlib_artifacts.py` | Calls `template_madlib.analysis.generate_artifacts`, writing token inventory, configured-field inventory, section plan, injection trace, summary report, configured-field report, cover overview, manuscript figures, and figure registry. These artifacts are the evidence surface for method protocol rows, pipeline phases, QA probes, failure modes, claim-ledger alignment, and reviewer-packet assembly. |
| `z_generate_manuscript_variables.py` | Checks the injection trace against the current config, generator source and artifacts, writes `output/data/manuscript_variables.json`, and hydrates `output/manuscript/` with shared manuscript injection. A pipeline run with a `PIPELINE_RUN_ID` fails if the check fails. Standalone hydration and render-only refreshes call the 01 producer when generation is needed. |
| `02_validate_outputs.py` | Validates regenerated outputs (`template_madlib.output_validator`): hydrated placeholders, token provenance, figure registry, field origins, declared artifact inventory, and authoring-contract binding; writes `output/reports/output_validation.json`. |
| `00_preflight.py` | Inherited render preflight plumbing; not part of Stage 02 analysis. |

Do not put token selection, section composition, schema validation, provenance logic, method-protocol logic, invariant logic, claim-ledger logic, review-packet logic, or figure-evidence logic in scripts.
