"""Deterministic multi-phase writer for canonical sheaf-track artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import cast

from roadmap_tracks.sheaf_tracks_builders_formal import (
    build_adversarial_audit,
    build_blocked_scope_manifest,
    build_counterexample_matrix,
    build_model_checking_witnesses,
)
from roadmap_tracks.sheaf_tracks_builders_graph import (
    build_artifact_contract_index,
    build_track_improvement_scope,
    build_track_lane_matrix,
    build_validation_dependency_graph,
)
from roadmap_tracks.sheaf_tracks_builders_provenance import build_artifact_provenance, build_replay_matrix
from roadmap_tracks.sheaf_tracks_builders_release import (
    build_evidence_field_index,
    build_release_bundle_manifest,
    build_theorem_traceability_matrix,
)
from roadmap_tracks.sheaf_tracks_builders_toy import build_sensitivity_sweep, build_uncertainty_summary
import roadmap_tracks.sheaf_tracks_context as _provenance_state
from roadmap_tracks.sheaf_tracks_context import _ProvenanceContext
from roadmap_tracks.sheaf_tracks_helpers import _refresh_hydrated_manuscript
from roadmap_tracks.sheaf_tracks_io import _config_digest, _deterministic_seed, _source_input_sha256, _write_json
from roadmap_tracks.sheaf_tracks_registry import CANONICAL_ARTIFACTS


def _run_prerequisite_promoters(root: Path) -> None:
    try:
        from roadmap_tracks import (
            write_formal_interop_artifacts,
            write_integration_audit_artifacts,
            write_toy_sweep_artifacts,
        )

        write_toy_sweep_artifacts(root)
        write_formal_interop_artifacts(root)
        write_integration_audit_artifacts(root)
    except (ImportError, OSError, ValueError, KeyError):
        pass


def _record_external_artifact_paths(root: Path, paths: dict[str, Path]) -> None:
    paths["artifact_diffoscope"] = root / CANONICAL_ARTIFACTS["artifact_diffoscope"]
    paths["artifact_license"] = root / CANONICAL_ARTIFACTS["artifact_license"]
    paths["release_notes"] = root / CANONICAL_ARTIFACTS["release_notes"]
    paths["proof_extraction"] = root / CANONICAL_ARTIFACTS["proof_extraction"]
    paths["state_space_catalog"] = root / CANONICAL_ARTIFACTS["state_space_catalog"]
    paths["causal_ablation"] = root / CANONICAL_ARTIFACTS["causal_ablation"]


def _write_primary_canonical_artifacts(root: Path, paths: dict[str, Path], context: _ProvenanceContext) -> None:
    from roadmap_tracks.scholarship import write_scholarship_source_matrix
    from roadmap_tracks.security import write_security_posture_audit

    paths["sensitivity"] = _write_json(root / CANONICAL_ARTIFACTS["sensitivity"], build_sensitivity_sweep(root))
    paths["uncertainty"] = _write_json(root / CANONICAL_ARTIFACTS["uncertainty"], build_uncertainty_summary(root))
    paths["counterexample"] = _write_json(
        root / CANONICAL_ARTIFACTS["counterexample"], build_counterexample_matrix(root)
    )
    paths["model_checking"] = _write_json(
        root / CANONICAL_ARTIFACTS["model_checking"],
        build_model_checking_witnesses(root),
    )
    paths["scholarship"] = write_scholarship_source_matrix(root)
    provenance = build_artifact_provenance(root, context=context)
    paths["dependency"] = _write_json(
        root / CANONICAL_ARTIFACTS["dependency"],
        build_validation_dependency_graph(root, provenance=provenance, provenance_context=context),
    )
    from manuscript.sheaf.status import write_sheaf_status_outputs

    paths.update(write_sheaf_status_outputs(root))
    paths["interop"] = root / CANONICAL_ARTIFACTS["interop"]
    paths["adversarial"] = _write_json(root / CANONICAL_ARTIFACTS["adversarial_audit"], build_adversarial_audit(root))
    paths["blocked_scope"] = _write_json(
        root / CANONICAL_ARTIFACTS["blocked_scope_manifest"],
        build_blocked_scope_manifest(root),
    )
    paths["evidence_fields"] = _write_json(
        root / CANONICAL_ARTIFACTS["evidence_fields"],
        build_evidence_field_index(root),
    )
    paths["theorem_traceability"] = _write_json(
        root / CANONICAL_ARTIFACTS["theorem_traceability"],
        build_theorem_traceability_matrix(root),
    )
    paths["release_bundle"] = _write_json(
        root / CANONICAL_ARTIFACTS["release_bundle"],
        build_release_bundle_manifest(root),
    )
    paths["security_posture"] = write_security_posture_audit(root)
    paths["artifact_contract_index"] = _write_json(
        root / CANONICAL_ARTIFACTS["artifact_contract_index"],
        build_artifact_contract_index(root),
    )
    _record_external_artifact_paths(root, paths)
    paths["track_improvement_scope"] = _write_json(
        root / CANONICAL_ARTIFACTS["track_improvement_scope"],
        build_track_improvement_scope(root),
    )
    paths["replay_matrix"] = _write_json(root / CANONICAL_ARTIFACTS["replay_matrix"], build_replay_matrix(root))


def _write_integration_audit_phase(root: Path, paths: dict[str, Path]) -> None:
    try:
        from roadmap_tracks.integration_audit import write_integration_audit_artifacts

        write_integration_audit_artifacts(root)
        _record_external_artifact_paths(root, paths)
    except (ImportError, OSError, ValueError, KeyError):
        pass


def _write_post_audit_canonical_artifacts(root: Path, paths: dict[str, Path], context: _ProvenanceContext) -> None:
    from manuscript.sheaf.status import write_sheaf_status_outputs
    from roadmap_tracks.scholarship import write_scholarship_source_matrix
    from roadmap_tracks.security import write_security_posture_audit

    paths["counterexample"] = _write_json(
        root / CANONICAL_ARTIFACTS["counterexample"], build_counterexample_matrix(root)
    )
    paths["adversarial"] = _write_json(root / CANONICAL_ARTIFACTS["adversarial_audit"], build_adversarial_audit(root))
    paths["evidence_fields"] = _write_json(
        root / CANONICAL_ARTIFACTS["evidence_fields"], build_evidence_field_index(root)
    )
    paths["theorem_traceability"] = _write_json(
        root / CANONICAL_ARTIFACTS["theorem_traceability"],
        build_theorem_traceability_matrix(root),
    )
    paths["release_bundle"] = _write_json(
        root / CANONICAL_ARTIFACTS["release_bundle"],
        build_release_bundle_manifest(root),
    )
    paths["security_posture"] = write_security_posture_audit(root)
    paths["artifact_contract_index"] = _write_json(
        root / CANONICAL_ARTIFACTS["artifact_contract_index"],
        build_artifact_contract_index(root),
    )
    paths["scholarship"] = write_scholarship_source_matrix(root)
    paths["track_lane_matrix"] = _write_json(
        root / CANONICAL_ARTIFACTS["track_lane_matrix"],
        build_track_lane_matrix(root),
    )
    paths["track_improvement_scope"] = _write_json(
        root / CANONICAL_ARTIFACTS["track_improvement_scope"],
        build_track_improvement_scope(root),
    )
    paths["replay_matrix"] = _write_json(root / CANONICAL_ARTIFACTS["replay_matrix"], build_replay_matrix(root))
    provenance = build_artifact_provenance(root, context=context)
    paths["dependency"] = _write_json(
        root / CANONICAL_ARTIFACTS["dependency"],
        build_validation_dependency_graph(root, provenance=provenance, provenance_context=context),
    )
    paths.update(write_sheaf_status_outputs(root))


def _write_semantic_artifacts(root: Path, paths: dict[str, Path]) -> None:
    try:
        from manuscript.sheaf.semantic import build_evidence_crosswalk, build_semantic_gluing_certificate

        paths["crosswalk"] = _write_json(
            root / "output" / "data" / "sheaf_evidence_crosswalk.json",
            build_evidence_crosswalk(root),
        )
        paths["semantic"] = _write_json(root / CANONICAL_ARTIFACTS["semantic"], build_semantic_gluing_certificate(root))
    except (ImportError, OSError, ValueError, KeyError):
        pass


def _write_supplemental_phase(root: Path, paths: dict[str, Path]) -> None:
    from roadmap_tracks.supplemental import write_supplemental_artifacts

    paths.update(write_supplemental_artifacts(root))


def _write_final_canonical_pass(root: Path, paths: dict[str, Path], context: _ProvenanceContext) -> None:
    from manuscript.sheaf.status import write_sheaf_status_outputs
    from roadmap_tracks.security import write_security_posture_audit

    _refresh_hydrated_manuscript(root)
    paths.update(write_sheaf_status_outputs(root))
    _write_semantic_artifacts(root, paths)
    _write_supplemental_phase(root, paths)
    _write_integration_audit_phase(root, paths)
    paths["security_posture"] = write_security_posture_audit(root)
    paths["track_lane_matrix"] = _write_json(
        root / CANONICAL_ARTIFACTS["track_lane_matrix"],
        build_track_lane_matrix(root),
    )
    paths["release_bundle"] = _write_json(
        root / CANONICAL_ARTIFACTS["release_bundle"],
        build_release_bundle_manifest(root),
    )
    provenance = build_artifact_provenance(root, context=context)
    paths["dependency"] = _write_json(
        root / CANONICAL_ARTIFACTS["dependency"],
        build_validation_dependency_graph(root, provenance=provenance, provenance_context=context),
    )
    paths["provenance"] = _write_json(root / CANONICAL_ARTIFACTS["provenance"], provenance)
    _refresh_hydrated_manuscript(root)
    paths.update(write_sheaf_status_outputs(root))
    _write_semantic_artifacts(root, paths)
    _write_supplemental_phase(root, paths)
    paths["release_bundle"] = _write_json(
        root / CANONICAL_ARTIFACTS["release_bundle"],
        build_release_bundle_manifest(root),
    )
    paths["artifact_contract_index"] = _write_json(
        root / CANONICAL_ARTIFACTS["artifact_contract_index"],
        build_artifact_contract_index(root),
    )


def write_sheaf_track_artifacts(
    project_root: Path,
    *,
    finalize: bool = True,
) -> dict[str, Path]:
    """Write the canonical promoted sheaf artifacts in deterministic phases."""
    root = project_root.resolve()
    if finalize:
        from roadmap_tracks.fixed_point import run_semantic_fixed_point

        return cast(dict[str, Path], run_semantic_fixed_point(root, require_analysis_outputs=False))

    context = _ProvenanceContext(
        config_digest=_config_digest(root),
        deterministic_seed=_deterministic_seed(root),
        source_input_sha256=_source_input_sha256(root),
    )
    paths: dict[str, Path] = {}

    previous_context = _provenance_state._ACTIVE_PROVENANCE_CONTEXT
    _provenance_state._ACTIVE_PROVENANCE_CONTEXT = context
    try:
        _run_prerequisite_promoters(root)
        _write_primary_canonical_artifacts(root, paths, context)
        _write_integration_audit_phase(root, paths)
        _write_post_audit_canonical_artifacts(root, paths, context)
    finally:
        _provenance_state._ACTIVE_PROVENANCE_CONTEXT = previous_context
    # Final hydration composes manuscript source. Nested live builders must
    # derive their provenance after those bytes move, outside this phase cache.
    _write_final_canonical_pass(root, paths, context)
    return paths


def write_figure_inputs(project_root: Path) -> None:
    """Rebuild chart inputs before the sheaf audit hashes the rendered figures."""
    from manuscript.sheaf.coverage import load_sheaf_coverage_context, write_coverage_json
    from roadmap_tracks.formal_interop import build_lean_theorem_inventory, build_proof_extraction_index
    from roadmap_tracks.scholarship import write_scholarship_source_matrix
    from roadmap_tracks.security import write_security_posture_audit
    from roadmap_tracks.supplemental import build_ablation_sensitivity_report, build_proof_dependency_graph
    from roadmap_tracks.toy_sweep import (
        build_causal_ablation_matrix,
        build_graph_world_topology_traces,
        build_policy_grid,
    )

    root = project_root.resolve()
    data = root / "output/data"
    # The full sheaf audit also hashes the rendered figures. Build its inputs
    # here in dependency order so a prior publication cannot supply a plot.
    matrix = load_sheaf_coverage_context(root).matrix
    write_coverage_json(matrix, data / "sheaf_coverage_matrix.json", force=True)
    _write_json(data / "si_policy_grid.json", build_policy_grid(root))
    _write_json(data / "si_graph_world_topology_traces.json", build_graph_world_topology_traces(root))
    _write_json(root / "output/reports/lean_theorem_inventory.json", build_lean_theorem_inventory(root))
    for key, builder in (
        ("proof_extraction", build_proof_extraction_index),
        ("model_checking", build_model_checking_witnesses),
        ("evidence_fields", build_evidence_field_index),
        ("theorem_traceability", build_theorem_traceability_matrix),
        ("proof_dependency_graph", build_proof_dependency_graph),
        ("sensitivity", build_sensitivity_sweep),
        ("uncertainty", build_uncertainty_summary),
        ("causal_ablation", build_causal_ablation_matrix),
        ("ablation_sensitivity_report", build_ablation_sensitivity_report),
        ("track_lane_matrix", build_track_lane_matrix),
    ):
        _write_json(root / CANONICAL_ARTIFACTS[key], builder(root))
    write_scholarship_source_matrix(root)
    write_security_posture_audit(root)
    _write_json(root / CANONICAL_ARTIFACTS["artifact_contract_index"], build_artifact_contract_index(root))
