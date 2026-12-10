"""Architecture figure generation for the template meta-project: the
per-figure builders, the shared palette and publication constants, the
``generate_all_architecture_figures`` orchestration entry point, and the
two-layer-architecture schema-grid cover spec."""

from .cover_art import build_cover_spec, render_cover_art

from .architecture_viz import (
    comparative_feature_matrix_data,
    generate_all_architecture_figures,
    generate_architecture_overview,
    generate_comparative_feature_matrix,
    generate_module_inventory,
    generate_pipeline_stages,
)

__all__ = [
    "build_cover_spec",
    "comparative_feature_matrix_data",
    "generate_all_architecture_figures",
    "generate_architecture_overview",
    "generate_comparative_feature_matrix",
    "generate_module_inventory",
    "generate_pipeline_stages",
    "render_cover_art",
]
