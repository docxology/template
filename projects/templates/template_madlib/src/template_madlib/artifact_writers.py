"""Registry of JSON and report artifact writers for Madlib analysis."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .analysis_reports import _configured_field_summary_markdown, _summary_markdown, _write_json
from .figure_specs import CONDITIONAL_FIGURE_SPECS, visualization_enabled
from .run import MadlibRun

__all__ = [
    "JsonArtifactSpec",
    "ReportArtifactSpec",
    "StaleArtifactsError",
    "artifact_paths",
    "require_current_artifacts",
    "write_core_artifacts",
]


@dataclass(frozen=True)
class JsonArtifactSpec:
    """Data container for JsonArtifactSpec."""

    key: str
    filename: str
    builder: Callable[[MadlibRun], object]


@dataclass(frozen=True)
class ReportArtifactSpec:
    """Data container for ReportArtifactSpec."""

    key: str
    filename: str
    builder: Callable[[MadlibRun], str]


def _section_plan_payload(run: MadlibRun) -> dict[str, object]:
    config = run.config
    plan = run.plan
    return {
        "enabled_sections": list(config.enabled_sections),
        "section_titles": config.section_titles,
        "section_conditions": config.section_conditions,
        "section_token_counts": plan.section_counts,
        "section_variables": sorted(run.sections),
        "explicit_paths": sorted(config.explicit_paths),
        "defaulted_paths": sorted(config.defaulted_paths),
        "configured_field_counts": run.field_counts,
        "visualizations": config.visualizations.__dict__,
        "narrative_moves": config.narrative_moves,
        "method_protocol": [step.__dict__ for step in config.method_protocol],
        "evaluation_criteria": [criterion.__dict__ for criterion in config.evaluation_criteria],
        "failure_modes": [mode.__dict__ for mode in config.failure_modes],
        "design_principles": [principle.__dict__ for principle in config.design_principles],
        "pipeline_phases": [phase.__dict__ for phase in config.pipeline_phases],
        "quality_probes": [probe.__dict__ for probe in config.quality_probes],
        "authoring_obligations": [obligation.__dict__ for obligation in config.authoring_obligations],
        "audit_rules": list(config.audit_rules),
        "contribution_claims": list(config.contribution_claims),
    }


JSON_ARTIFACTS: tuple[JsonArtifactSpec, ...] = (
    JsonArtifactSpec(
        "token_inventory",
        "token_inventory.json",
        lambda run: [choice.as_dict() for choice in run.plan.choices],
    ),
    JsonArtifactSpec(
        "configured_field_inventory",
        "configured_field_inventory.json",
        lambda run: run.field_inventory,
    ),
    JsonArtifactSpec(
        "section_plan",
        "section_plan.json",
        _section_plan_payload,
    ),
)

REPORT_ARTIFACTS: tuple[ReportArtifactSpec, ...] = (
    ReportArtifactSpec(
        "summary",
        "madlib_summary.md",
        lambda run: _summary_markdown(run.config, run.plan),
    ),
    ReportArtifactSpec(
        "configured_field_summary",
        "configured_field_summary.md",
        lambda run: _configured_field_summary_markdown(
            run.config,
            run.field_counts,
            run.field_inventory,
        ),
    ),
)


class StaleArtifactsError(ValueError):
    """Hydration needs a complete generation for the current source."""


def artifact_paths(run: MadlibRun) -> dict[str, Path]:
    """Resolve the declared outputs without trusting a retained path list."""
    output = run.project_root / "output"
    figures = output / "figures"
    return {
        **{spec.key: output / "data" / spec.filename for spec in JSON_ARTIFACTS},
        **{spec.key: output / "reports" / spec.filename for spec in REPORT_ARTIFACTS},
        "injection_trace": output / "reports" / "injection_trace.json",
        "cover_overview": figures / "madlib_cover_overview.png",
        "figure": figures / "token_density.png",
        "figure_registry": figures / "figure_registry.json",
        **{spec.artifact_key: figures / spec.filename for spec in CONDITIONAL_FIGURE_SPECS},
    }


def _digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise StaleArtifactsError(f"Missing regular Madlib input {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _injection_trace(run: MadlibRun, paths: dict[str, Path]) -> dict[str, object]:
    """Bind the token plan to the generator, configuration and each enabled output."""
    disabled = {
        spec.artifact_key for spec in CONDITIONAL_FIGURE_SPECS if not visualization_enabled(run.config, spec.flag)
    }
    return {
        "seed": run.config.seed,
        "composition_depth": run.config.composition_depth,
        "provenance": run.plan.provenance,
        "config_sha256": _digest(run.config.config_path),
        "source_sha256": {path.name: _digest(path) for path in Path(__file__).parent.glob("*.py")},
        "artifact_sha256": {
            path.relative_to(run.project_root).as_posix(): _digest(path)
            for key, path in paths.items()
            if key != "injection_trace" and key not in disabled
        },
    }


def require_current_artifacts(run: MadlibRun) -> None:
    """Reject incomplete or stale generations before changing manuscript files."""
    paths = artifact_paths(run)
    trace = paths["injection_trace"]
    if trace.is_file() and not trace.is_symlink():
        expected = json.dumps(_injection_trace(run, paths), indent=2, sort_keys=True)
        if trace.read_text(encoding="utf-8") == expected:
            return
    raise StaleArtifactsError("Madlib artifacts are absent or stale")


def write_core_artifacts(run: MadlibRun, paths: dict[str, Path]) -> None:
    """Write JSON and Markdown report artifacts declared in the registries."""
    for json_spec in JSON_ARTIFACTS:
        _write_json(paths[json_spec.key], json_spec.builder(run))

    for report_spec in REPORT_ARTIFACTS:
        paths[report_spec.key].write_text(report_spec.builder(run), encoding="utf-8")

    # Publish the trace last, once every bound body exists on disk.
    _write_json(paths["injection_trace"], _injection_trace(run, paths))
