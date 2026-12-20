from __future__ import annotations

from pathlib import Path

from .analysis_figures import _figure_registry_entry, write_cover_overview_figure, write_token_density_figure
from .analysis_reports import _write_json
from .artifact_writers import artifact_paths, write_core_artifacts
from .figure_specs import figure_alt_text, write_conditional_figures
from .run import build_run


def generate_artifacts(project_root: Path | str) -> dict[str, Path]:
    """Generate artifacts."""
    run = build_run(project_root)
    config = run.config
    plan = run.plan

    paths = artifact_paths(run)
    for directory in {path.parent for path in paths.values()}:
        directory.mkdir(parents=True, exist_ok=True)

    cover_overview = paths["cover_overview"]
    figure = paths["figure"]

    write_cover_overview_figure(config, plan, run.field_counts, cover_overview)
    write_token_density_figure(plan, figure)
    registry = {
        "fig:madlib-cover-overview": _figure_registry_entry(
            cover_overview.name,
            "Configuration-to-manuscript audit overview for the Madlib exemplar",
            "fig:madlib-cover-overview",
            "Cover",
            figure_alt_text("cover_overview", run),
        ),
        "fig:token-density": _figure_registry_entry(
            figure.name,
            "Token choices by lexicon category",
            "fig:token-density",
            "Results",
            figure_alt_text("token_density", run),
        ),
    }
    registry.update(write_conditional_figures(run, paths))
    _write_json(paths["figure_registry"], registry)
    write_core_artifacts(run, paths)
    return paths


__all__ = ["generate_artifacts"]
