from __future__ import annotations

import hashlib
import json
import os
import platform
from datetime import datetime, timezone
from pathlib import Path

from .artifact_writers import require_current_artifacts
from .composition import section_title_variables
from .config import MadlibConfigError
from .markdown_tables import artifact_markdown_tables_from_run
from .run import build_run


def generate_variables(project_root: Path | str, *, verify_artifacts: bool = False) -> dict[str, str]:
    """Build the variable map, optionally binding the same run to its artifacts."""
    run = build_run(project_root)
    if verify_artifacts:
        require_current_artifacts(run)
    config = run.config
    plan = run.plan
    tables = artifact_markdown_tables_from_run(run)
    titles = section_title_variables(config)
    field_counts = run.field_counts
    variables: dict[str, str] = {
        **run.sections,
        **tables,
        **titles,
        "PROJECT_TITLE": config.title,
        "CONFIG_SEED": str(config.seed),
        "COMPOSITION_DEPTH": config.composition_depth,
        "AUDIT_RULE_COUNT": str(len(config.audit_rules)),
        "CONTRIBUTION_CLAIM_COUNT": str(len(config.contribution_claims)),
        "EVALUATION_CRITERION_COUNT": str(len(config.evaluation_criteria)),
        "FAILURE_MODE_COUNT": str(len(config.failure_modes)),
        "DESIGN_PRINCIPLE_COUNT": str(len(config.design_principles)),
        "PIPELINE_PHASE_COUNT": str(len(config.pipeline_phases)),
        "QUALITY_PROBE_COUNT": str(len(config.quality_probes)),
        "AUTHORING_OBLIGATION_COUNT": str(len(config.authoring_obligations)),
        "CONFIGURED_FIELD_EXPLICIT_COUNT": str(field_counts["explicit"]),
        "CONFIGURED_FIELD_DEFAULTED_COUNT": str(field_counts["defaulted"]),
        "CONFIGURED_FIELD_VISUALIZED_COUNT": str(field_counts["visualized"]),
        "CONFIGURED_FIELD_SECTION_LEVEL_COUNT": str(field_counts["section_level"]),
        "CONFIGURED_FIELD_LEXICON_LEVEL_COUNT": str(field_counts["lexicon_level"]),
        "CONFIGURED_FIELD_SLOT_LEVEL_COUNT": str(field_counts["slot_level"]),
        "METHOD_STEP_COUNT": str(len(config.method_protocol)),
        "NARRATIVE_MOVE_COUNT": str(sum(len(moves) for moves in config.narrative_moves.values())),
        "LEXICON_CATEGORY_COUNT": str(len(config.lexicon)),
        "SLOT_RULE_COUNT": str(len(config.slots)),
        "TOKEN_CHOICE_COUNT": str(len(plan.choices)),
        "ENABLED_SECTION_COUNT": str(len(config.enabled_sections)),
        "CONFIG_HASH": _config_hash(config.config_path),
        "GENERATION_TIMESTAMP": _build_timestamp(),
        "PYTHON_VERSION": platform.python_version(),
        "PLATFORM": f"{platform.system()} {platform.machine()}",
    }
    for choice in plan.choices:
        if choice.variable_name in variables:
            raise MadlibConfigError(
                f"madlib.slots entry {choice.slot_name!r} would overwrite variable {choice.variable_name!r}"
            )
        variables[choice.variable_name] = choice.value
    return variables


def save_variables(variables: dict[str, str], output_path: Path | str) -> Path:
    """Save variables to the output path."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(variables, indent=2, sort_keys=True), encoding="utf-8")
    return path


def _config_hash(config_path: Path) -> str:
    return hashlib.sha256(config_path.read_bytes()).hexdigest()[:16]


def _build_timestamp(source_date_epoch: str | None = None) -> str:
    """Return a reproducible build time, or an explicit absence marker.

    Passing a value makes the conversion independently testable; production
    callers omit it and read ``SOURCE_DATE_EPOCH`` from the environment.
    """
    raw_epoch = os.environ.get("SOURCE_DATE_EPOCH", "") if source_date_epoch is None else source_date_epoch
    epoch = raw_epoch.strip()
    if epoch.isdigit():
        return datetime.fromtimestamp(int(epoch), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "not-recorded (set SOURCE_DATE_EPOCH)"
