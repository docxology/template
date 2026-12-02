"""Tests for generated manuscript table builders."""

from __future__ import annotations

import json
from pathlib import Path

from infrastructure.rendering.manuscript_injection import substitute_manuscript_text
from template_autoresearch_project.manuscript.artifact_loader import LoopArtifacts
from template_autoresearch_project.manuscript.manuscript_tables_builders import artifact_manifest_table
from template_autoresearch_project.manuscript.manuscript_tables import build_table_specs, variable_provenance_table


def test_build_table_specs_generates_compact_registry_and_diagnostic_tables() -> None:
    registry = {
        "fig:ml_candidate_scores": {
            "metadata": {
                "source": "output/data/ml_candidate_intervals.json",
                "method": "Wilson interval lollipop plot",
                "claim_boundary": "Fixed local test split only",
            }
        }
    }
    candidate_ledger = {
        "baseline": {
            "identifier": "nearest_centroid_baseline",
            "model_type": "nearest_centroid",
            "test_accuracy": 0.4,
            "parameter_count": 10,
        },
        "candidates": [
            {
                "identifier": "exp-mlp-tanh-64",
                "model_type": "mlp",
                "status": "accepted",
                "test_accuracy": 0.72,
                "parameter_count": 128,
            }
        ],
    }
    review_decisions = {
        "decisions": [{"gate": "human_review", "required": True, "decision": "deferred", "rationale": "review"}]
    }
    benchmark_scores = {
        "tasks": [
            {
                "id": "readiness-smoke",
                "status": "graded",
                "score": 1.0,
                "grading_output_path": "output/reports/score.json",
            }
        ]
    }
    artifact_manifest = {"entries": [{"path": "output/data/autoresearch_loop.json", "size_bytes": 123}]}
    classification = {
        "per_class": [{"class_label": 0, "precision": 0.7, "recall": 0.8, "f1": 0.75, "support": 50}],
        "top_confusion_pairs": [{"true_label": 8, "predicted_label": 3, "count": 4, "true_class_error_rate": 0.08}],
    }
    candidate_intervals = {
        "rows": [
            {
                "candidate_id": "exp-mlp-tanh-64",
                "status": "accepted",
                "successes": 36,
                "test_size": 50,
                "accuracy": 0.72,
                "ci_low": 0.58,
                "ci_high": 0.83,
            }
        ]
    }
    class_balance = {"rows": [{"split": "test", "class_label": 0, "count": 50, "fraction": 0.1}]}
    calibration = {
        "bins": [
            {
                "lower": 0.8,
                "upper": 1.0,
                "count": 12,
                "accuracy": 0.75,
                "mean_confidence": 0.9,
                "absolute_gap": 0.15,
            }
        ]
    }
    calibration_intervals = {
        "bins": [
            {
                "bin_index": 0,
                "lower": 0.8,
                "upper": 1.0,
                "count": 12,
                "accuracy": 0.75,
                "ci_low": 0.47,
                "ci_high": 0.91,
                "empty_bin": False,
            }
        ]
    }
    robustness = {
        "rows": [{"candidate_id": "exp-mlp-tanh-64", "transform": "identity", "accuracy": 0.72, "sample_count": 500}]
    }
    probability = {
        "mean_confidence": 0.82,
        "mean_correct_confidence": 0.88,
        "mean_error_confidence": 0.61,
        "mean_margin": 0.44,
        "mean_correct_margin": 0.51,
        "mean_error_margin": 0.18,
        "low_margin_count": 9,
    }
    bootstrap = {
        "intervals": [{"metric": "macro_f1", "observed": 0.7, "ci_low": 0.62, "ci_high": 0.76, "resample_mean": 0.69}]
    }
    paired = {
        "both_correct": 200,
        "accepted_only_correct": 75,
        "baseline_only_correct": 40,
        "both_wrong": 185,
        "discordant_count": 115,
        "exact_mcnemar_p": 0.002,
        "net_accuracy_gain": 0.07,
    }
    statistical = {
        "accuracy": 0.72,
        "balanced_accuracy": 0.71,
        "macro_f1": 0.7,
        "top2_accuracy": 0.9,
        "cohen_kappa": 0.69,
        "brier_score": 0.22,
        "negative_log_likelihood": 0.8,
        "expected_calibration_error": 0.05,
        "coverage_curve": [
            {"threshold": 0.8, "coverage": 0.4, "selective_accuracy": 0.86, "retained_count": 200, "error_count": 28}
        ],
        "candidate_probability_quality": [
            {
                "candidate_id": "exp-mlp-tanh-64",
                "accuracy": 0.72,
                "top2_accuracy": 0.9,
                "brier_score": 0.22,
                "negative_log_likelihood": 0.8,
                "mean_confidence": 0.82,
            }
        ],
    }
    training = {
        "rows": [
            {
                "candidate_id": "exp-mlp-tanh-64",
                "status": "accepted",
                "best_epoch": 12,
                "best_test_accuracy": 0.72,
                "final_test_accuracy": 0.7,
                "train_test_accuracy_gap": 0.04,
                "loss_reduction": 0.33,
                "final_learning_rate": 0.001,
            }
        ]
    }
    rank_stability = {
        "rank_frequencies": [
            {
                "candidate_id": "exp-mlp-tanh-64",
                "observed_rank": 1,
                "rank_1_frequency": 0.91,
                "mean_rank": 1.09,
                "test_accuracy": 0.72,
            }
        ],
        "accepted_vs_runner_up_delta_interval": {
            "observed_delta": 0.04,
            "ci_low": 0.01,
            "ci_high": 0.08,
        },
    }
    candidate_selection = {
        "rows": [
            {
                "rank": 1,
                "candidate_id": "exp-mlp-tanh-64",
                "status": "accepted",
                "test_accuracy": 0.72,
                "wilson_ci_low": 0.58,
                "wilson_ci_high": 0.83,
                "brier_score": 0.22,
                "negative_log_likelihood": 0.8,
                "parameter_count": 128,
            }
        ]
    }
    diagnostic_boundary = {
        "rows": [
            {
                "surface": "objective_selection",
                "source_artifact": "output/data/ml_candidate_selection_audit.json",
                "method": "rank by configured metric",
                "supports": "candidate choice",
                "does_not_support": "general MNIST performance",
            }
        ]
    }
    phase_ledger = {
        "phases": [
            {
                "phase": "ml_task",
                "order": 5,
                "status": "completed",
                "artifact_group": "ml",
                "artifact_count": 8,
                "readiness_settlement_pass": 1,  # nosec B105
                "claim_boundary": "local diagnostics only",
            }
        ]
    }
    figure_quality = {
        "figure_count": 1,
        "valid": True,
        "figures": [
            {
                "label": "fig:ml_candidate_scores",
                "exists": True,
                "nonblank": True,
                "source_exists": True,
                "has_alt_text": True,
            }
        ],
    }
    security_profile = {"mode": "local_deterministic", "network_policy": "default_offline"}
    security_threat_model = {
        "threats": [
            {
                "id": "threat-output-tamper",
                "stride_category": "Repudiation",
                "attack_technique": "T1195.002",
                "scenario": "Generated outputs could change before render.",
                "residual_risk": "Local checksums are not external signatures.",
            }
        ]
    }
    security_inventory = {
        "inputs": [{"path": "autoresearch.yaml"}],
        "generated_artifacts": [{"path": "output/data/a.json"}],
    }
    security_attestation = {
        "status": "passed",
        "algorithm": "sha256",
        "checked_count": 10,
        "missing_count": 0,
        "mismatch_count": 0,
        "external_signature": False,
    }

    tables = build_table_specs(
        LoopArtifacts(
            loop={},
            ml={},
            candidate_ledger=candidate_ledger,
            review_decisions=review_decisions,
            benchmark_scores=benchmark_scores,
            artifact_manifest=artifact_manifest,
            figure_registry=registry,
            classification_diagnostics=classification,
            candidate_intervals=candidate_intervals,
            class_balance=class_balance,
            calibration_report=calibration,
            calibration_bin_intervals=calibration_intervals,
            robustness_report=robustness,
            probability_diagnostics=probability,
            bootstrap_intervals=bootstrap,
            paired_comparison=paired,
            statistical_summary=statistical,
            training_diagnostics=training,
            candidate_rank_stability=rank_stability,
            candidate_selection_audit=candidate_selection,
            diagnostic_boundary=diagnostic_boundary,
            phase_ledger=phase_ledger,
            figure_quality=figure_quality,
            security_profile=security_profile,
            security_threat_model=security_threat_model,
            security_inventory=security_inventory,
            security_attestation=security_attestation,
            schema_manifest={},
            research_object_manifest={},
        )
    )

    assert set(tables) >= {"FIGURE_METHOD_TABLE", "CANDIDATE_SELECTION_AUDIT_TABLE", "SECURITY_THREAT_MODEL_TABLE"}
    assert "@fig:ml_candidate_scores" in tables["FIGURE_METHOD_TABLE"][0]
    assert "[candidate intervals](../data/ml_candidate_intervals.json)" in tables["FIGURE_METHOD_TABLE"][0]
    assert "mlp tanh 64" in tables["ML_CANDIDATE_LEDGER_TABLE"][0]
    benchmark_table = tables["BENCHMARK_SCORE_TABLE"][0]
    grades, report_paths = benchmark_table.split("\n\nGrading report paths\n\n")
    assert grades.startswith("| Benchmark task | Status | Score |\n")
    assert "| readiness-smoke | graded | 1 |" in grades
    assert "`output/reports/score.json`" in report_paths
    assert "`fig:ml_candidate_scores`" in tables["FIGURE_QUALITY_TABLE"][0]
    assert "macro F1" in tables["BOOTSTRAP_INTERVAL_TABLE"][0]
    assert "objective selection" in tables["DIAGNOSTIC_BOUNDARY_TABLE"][0]
    assert "T1195.002" in tables["SECURITY_THREAT_MODEL_TABLE"][0]
    assert "external signature" in tables["SECURITY_INTEGRITY_TABLE"][0]
    assert "{#tbl:security-integrity}" in tables["SECURITY_INTEGRITY_TABLE"][0]


def test_variable_provenance_table_counts_sources() -> None:
    table = variable_provenance_table(
        {
            "A": {"source": "output/data/a.json", "pointer": "/a"},
            "B": {"source": "output/data/a.json", "pointer": "/b"},
            "C": {"source": "output/data/c.json", "pointer": "/c"},
        }
    )

    assert "| output/data/a.json | 2 |" in table
    assert "| output/data/c.json | 1 |" in table


def test_artifact_manifest_table_keeps_only_reviewed_upstream_paths() -> None:
    unreviewed_paths = (
        "output/data/manuscript_variables.json",
        "output/data/publication_ledger.json",
        "output/data/transmission_manifest.json",
        "output/docx/manuscript.docx",
        "output/ebook/manuscript.epub",
        "output/epub/manuscript.epub",
        "output/figures/transmission_integrity_strip.png",
        "output/figures/transmission_pairing.png",
        "output/manuscript/03_results.md",
        "output/pdf/manuscript.pdf",
        "output/release/upload_receipts.json",
        "output/release_bundle/manifest.json",
        "output/slides/03_results_slides.pdf",
        "output/tex/manuscript.tex",
        "output/web/index.html",
        "output/reports/artifact_manifest.json",
        "output/reports/manuscript_composition.json",
        "output/reports/publication_audit.json",
        "output/reports/receipt.json",
        "output/reports/release_receipt.json",
        "output/reports/rendered_provenance.json",
        "output/reports/validation_report.json",
        "output/unknown_future_format/manuscript.bin",
    )
    entries = [
        {"path": "output/data/autoresearch_loop.json", "size_bytes": 123},
        {"path": "output/reports/ml_experiment_report.md", "size_bytes": 456},
        *({"path": path, "size_bytes": 9000 + index} for index, path in enumerate(unreviewed_paths)),
    ]

    table = artifact_manifest_table({"entries": entries})

    assert table.startswith("| Artifact | Role |")
    assert "Bytes" not in table
    assert "| output/data/autoresearch_loop.json | Loop artifact |" in table
    assert "| output/reports/ml_experiment_report.md | Loop artifact |" in table
    for path in unreviewed_paths:
        assert f"| {path} |" not in table
    assert "unreviewed paths are omitted" in table
    assert "terminal manifest remains the complete byte authority" in table


def test_artifact_manifest_table_is_stable_across_render_and_binder_generations() -> None:
    first_manifest = {
        "entries": [
            {"path": "output/data/autoresearch_loop.json", "size_bytes": 16085},
            {
                "path": "output/data/research_object_manifest.json",
                "size_bytes": 20789,
                "sha256": "a" * 64,
            },
            {"path": "output/data/manuscript_variables.json", "size_bytes": 57706},
            {"path": "output/data/publication_ledger.json", "size_bytes": 1005},
            {"path": "output/data/transmission_manifest.json", "size_bytes": 503},
            {"path": "output/figures/transmission_integrity_strip.png", "size_bytes": 18338},
            {"path": "output/figures/transmission_pairing.png", "size_bytes": 11314},
            {"path": "output/manuscript/03_results.md", "size_bytes": 42052},
            {"path": "output/pdf/template_autoresearch_project_combined.pdf", "size_bytes": 1463816},
            {"path": "output/slides/03_results_slides.pdf", "size_bytes": 1140307},
            {"path": "output/web/index.html", "size_bytes": 161941},
        ]
    }
    second_manifest = {
        "entries": [
            {"path": "output/data/autoresearch_loop.json", "size_bytes": 16086},
            {
                # Prior PDF/web byte drift changes this transitive binder's bytes.
                "path": "output/data/research_object_manifest.json",
                "size_bytes": 20790,
                "sha256": "b" * 64,
            },
            {"path": "output/data/manuscript_variables.json", "size_bytes": 57707},
            {"path": "output/data/publication_ledger.json", "size_bytes": 1006},
            {"path": "output/data/transmission_manifest.json", "size_bytes": 504},
            {"path": "output/figures/transmission_integrity_strip.png", "size_bytes": 18339},
            {"path": "output/figures/transmission_pairing.png", "size_bytes": 11315},
            {"path": "output/manuscript/03_results.md", "size_bytes": 42053},
            {"path": "output/pdf/template_autoresearch_project_combined.pdf", "size_bytes": 1463811},
            {"path": "output/slides/03_results_slides.pdf", "size_bytes": 1140308},
            {"path": "output/web/index.html", "size_bytes": 161942},
        ]
    }

    first_table = artifact_manifest_table(first_manifest)
    second_table = artifact_manifest_table(second_manifest)
    first_hydrated, first_unresolved = substitute_manuscript_text(
        "# Results\n\n{{AUTORESEARCH_ARTIFACT_TABLE}}\n",
        {"AUTORESEARCH_ARTIFACT_TABLE": first_table},
    )
    second_hydrated, second_unresolved = substitute_manuscript_text(
        "# Results\n\n{{AUTORESEARCH_ARTIFACT_TABLE}}\n",
        {"AUTORESEARCH_ARTIFACT_TABLE": second_table},
    )

    assert first_unresolved == second_unresolved == []
    assert first_table == second_table
    assert first_hydrated == second_hydrated

    cold_manifest = {"entries": second_manifest["entries"][:2]}
    assert artifact_manifest_table(cold_manifest) == second_table

    downstream_paths_added = {
        "entries": [
            *second_manifest["entries"],
            {"path": "output/ebook/manuscript.epub", "size_bytes": 1},
            {"path": "output/pdf/supplement.pdf", "size_bytes": 1},
        ]
    }
    unknown_path_added = {
        "entries": [
            *second_manifest["entries"],
            {"path": "output/reports/new_analysis_evidence.json", "size_bytes": 1},
        ]
    }
    reviewed_path_added = {
        "entries": [
            *second_manifest["entries"],
            {"path": "output/data/benchmark_scores.json", "size_bytes": 621},
        ]
    }
    assert artifact_manifest_table(downstream_paths_added) == second_table
    assert artifact_manifest_table(unknown_path_added) == second_table
    assert artifact_manifest_table(reviewed_path_added) != second_table


def test_current_artifact_manifest_has_exact_reviewed_upstream_rows(
    project_root: Path, autoresearch_loop_result
) -> None:
    manifest = json.loads((project_root / "output/reports/artifact_manifest.json").read_text(encoding="utf-8"))

    table = artifact_manifest_table(manifest)
    rows = [line for line in table.splitlines() if line.startswith("| output/")]

    assert len(rows) == 80
    assert "| output/data/research_object_manifest.json | Loop artifact |" in rows
    assert all(line.count("|") == 3 for line in rows)
