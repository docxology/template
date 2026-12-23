"""Explicit focused test owners for shared helpers without matching filenames.

These aliases select complete real test files, not exemptions or evidence that
their runtime fits the smoke deadline. Unlisted helpers retain broad fallback.
"""

SOURCE_TEST_OWNERS: dict[str, tuple[str, ...]] = {
    "infrastructure/reporting/native_literature_inputs.py": (
        "tests/infra_tests/reporting/test_native_execution_lineage.py",
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
    ),
    "infrastructure/transmission/transmission_barcode_strip.py": (
        "tests/infra_tests/publishing/test_transmission_bookends.py",
        "tests/infra_tests/steganography/test_barcodes.py",
        "tests/infra_tests/reporting/test_native_execution_lineage.py",
    ),
    "infrastructure/documentation/_coverage_workspace.py": (
        "tests/infra_tests/documentation/test_counts_coverage_measurement.py",
        "tests/infra_tests/documentation/test_counts_coverage_support.py",
    ),
    "infrastructure/publishing/sdk_release.py": (
        "tests/infra_tests/publishing/test_release_acceptance.py",
        "tests/infra_tests/publishing/test_root_release_artifacts.py",
        "tests/infra_tests/publishing/test_root_release_contract.py",
    ),
    "infrastructure/reporting/sdk_release_reader.py": (
        "tests/infra_tests/publishing/test_release_acceptance.py",
        "tests/infra_tests/reporting/test_required_acceptance_aggregate.py",
        "tests/infra_tests/reporting/test_required_readiness.py",
    ),
    "infrastructure/reporting/native_format_tex_reference.py": (
        "tests/infra_tests/reporting/test_native_tex_root_admission.py",
        "tests/infra_tests/project/test_scientific_reference_replay.py",
    ),
    "infrastructure/reporting/native_scientific_reference_replay.py": (
        "tests/infra_tests/project/test_scientific_reference_replay.py",
        "tests/infra_tests/reporting/test_native_tex_root_admission.py",
    ),
    "infrastructure/core/testing/project_test_measurement.py": (
        "tests/infra_tests/core/test_project_test_measurement.py",
        "tests/infra_tests/project/test_public_acceptance_pipeline_measurement.py",
    ),
    "infrastructure/reporting/native_worker_startup_diagnostics.py": (
        "tests/infra_tests/reporting/test_native_worker_startup_diagnostics.py",
        "tests/infra_tests/reporting/test_native_worker_execution_diagnostics.py",
    ),
    "infrastructure/core/pipeline/artifacts/_manifest.py": (
        "tests/infra_tests/benchmark/test_template_benchmark_harness.py",
        "tests/infra_tests/core/pipeline/test_artifact_finalization.py",
        "tests/infra_tests/core/test_analysis_pipeline.py",
        "tests/infra_tests/core/test_manifest_parsing.py",
        "tests/infra_tests/core/test_manifest_snapshot.py",
        "tests/infra_tests/core/test_manifest_validation.py",
        "tests/infra_tests/core/test_pipeline_control_artifacts.py",
        "tests/infra_tests/core/test_stable_local_mode.py",
        "tests/infra_tests/methods/test_methods_cli.py",
        "tests/infra_tests/methods/test_methods_orchestration.py",
        "tests/infra_tests/publishing/test_repro_bundle.py",
        "tests/infra_tests/publishing/test_repro_bundle_absent_output.py",
        "tests/infra_tests/rendering/test_manifest.py",
        "tests/infra_tests/reporting/test_native_office_semantic_source.py",
        "tests/infra_tests/validation/test_publication_audit.py",
        "tests/infra_tests/validation/test_rendered_provenance_composition_parser.py",
        "tests/infra_tests/validation/test_rendered_provenance_confinement.py",
        "tests/infra_tests/validation/test_rendered_provenance_external_lifecycle.py",
        "tests/infra_tests/validation/test_rendered_provenance_placeholder_scan.py",
        "tests/infra_tests/validation/test_rendered_provenance_receipt_lifecycle.py",
        "tests/infra_tests/validation/test_rendered_provenance_roles.py",
        "tests/infra_tests/validation/test_rendered_provenance_stage_closures.py",
    ),
    "infrastructure/core/pipeline/executor.py": (
        "tests/infra_tests/core/pipeline/test_artifact_finalization.py",
        "tests/infra_tests/core/pipeline/test_cache_identity.py",
        "tests/infra_tests/core/pipeline/test_execution_deadline.py",
        "tests/infra_tests/core/pipeline/test_execution_records.py",
        "tests/infra_tests/core/pipeline/test_executor_log_ownership.py",
        "tests/infra_tests/core/pipeline/test_incremental_executor.py",
        "tests/infra_tests/core/pipeline/test_modularity_boundaries.py",
        "tests/infra_tests/core/pipeline/test_opt_in_tags.py",
        "tests/infra_tests/core/pipeline/test_plan_admission_custody.py",
        "tests/infra_tests/core/pipeline/test_plan_compilation.py",
        "tests/infra_tests/core/pipeline/test_plugins.py",
        "tests/infra_tests/core/pipeline/test_plugins_executor.py",
        "tests/infra_tests/core/pipeline/test_report_custody_review.py",
        "tests/infra_tests/core/pipeline/test_report_finalization.py",
        "tests/infra_tests/core/pipeline/test_run_matrix.py",
        "tests/infra_tests/core/pipeline/test_tool_bindings.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/core/test_execution_contract.py",
        "tests/infra_tests/core/test_execution_policy.py",
        "tests/infra_tests/core/test_pipeline.py",
        "tests/infra_tests/core/test_pipeline_control_hitl.py",
        "tests/infra_tests/methods/test_methods_cli.py",
        "tests/infra_tests/methods/test_methods_orchestration.py",
    ),
    "infrastructure/documentation/_publication_records_check.py": (
        "tests/infra_tests/documentation/test_publication_records.py",
        "tests/infra_tests/documentation/test_publication_records_additional.py",
        "tests/infra_tests/documentation/test_publication_records_workflow.py",
        "tests/infra_tests/test_docs_discovery_consistency.py",
    ),
    "infrastructure/documentation/_publication_records_render.py": (
        "tests/infra_tests/documentation/test_publication_records.py",
        "tests/infra_tests/documentation/test_publication_records_additional.py",
        "tests/infra_tests/documentation/test_publication_records_workflow.py",
        "tests/infra_tests/test_docs_discovery_consistency.py",
    ),
    "infrastructure/core/testing/ci_test_ownership.py": (
        "tests/infra_tests/core/test_ci_infra.py",
        "tests/infra_tests/core/test_ci_infra_partition.py",
        "tests/infra_tests/core/test_ci_test_ownership.py",
    ),
    "infrastructure/project/public_acceptance_dependencies.py": (
        "tests/infra_tests/project/test_public_acceptance_dependencies.py",
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
    ),
    "infrastructure/core/testing/pytest_scratch.py": (
        "tests/infra_tests/core/test_pytest_scratch.py",
        "tests/infra_tests/project/test_public_acceptance_dependencies.py",
        "tests/infra_tests/project/test_root_case_lanes.py",
    ),
    "infrastructure/reporting/native_stage_child_scope.py": (
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
    ),
    "infrastructure/reporting/native_stage_child_completion.py": (
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
    ),
    "infrastructure/project/auxiliary_matrix_plan.py": ("tests/infra_tests/project/test_auxiliary_matrix.py",),
    "infrastructure/project/auxiliary_matrix_hosted.py": ("tests/infra_tests/project/test_auxiliary_matrix.py",),
    "infrastructure/project/auxiliary_matrix_validation.py": ("tests/infra_tests/project/test_auxiliary_matrix.py",),
    "scripts/shell/setup-system-deps.sh": ("tests/infra_tests/test_system_deps_prepared_python.py",),
    "infrastructure/core/testing/_pytest_runtime_controls.py": (
        "tests/infra_tests/core/test_pytest_runtime_controls.py",
        "tests/infra_tests/reporting/test_pipeline_test_runner_integration.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
    ),
    "infrastructure/reporting/pipeline_test_runner.py": (
        "tests/infra_tests/reporting/test_pipeline_test_runner.py",
        "tests/infra_tests/reporting/test_pipeline_test_runner_integration.py",
        "tests/infra_tests/reporting/test_project_verifier.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
    ),
    "infrastructure/project/public_root_lane_worker.py": (
        "tests/infra_tests/project/test_root_case_lanes.py",
        "tests/infra_tests/project/test_root_runtime_controls.py",
    ),
    "infrastructure/project/public_root_lane_readback.py": ("tests/infra_tests/project/test_root_case_lanes.py",),
    "infrastructure/core/testing/pytest_receipt.py": (
        "tests/infra_tests/core/test_pytest_receipt.py",
        "tests/infra_tests/core/test_ci_infra.py",
    ),
    "infrastructure/core/testing/pytest_observations.py": (
        "tests/infra_tests/core/test_pytest_observations.py",
        "tests/infra_tests/core/test_pytest_receipt.py",
        "tests/infra_tests/core/test_ci_infra.py",
    ),
    "infrastructure/core/testing/ci_infra.py": (
        "tests/infra_tests/core/test_ci_module_durations.py",
        "tests/infra_tests/core/test_ci_infra.py",
        "tests/infra_tests/core/test_ci_infra_partition.py",
        "tests/infra_tests/core/test_ci_selection.py",
        "tests/infra_tests/core/test_pytest_receipt.py",
        "tests/infra_tests/core/test_ci_contracts.py",
        "tests/infra_tests/core/test_ci_test_ownership.py",
        "tests/infra_tests/core/test_ci_infra_process.py",
        "tests/infra_tests/core/test_local_gate.py",
    ),
    "infrastructure/core/testing/ci_contracts.py": (
        "tests/infra_tests/core/test_ci_module_durations.py",
        "tests/infra_tests/core/test_ci_contracts.py",
        "tests/infra_tests/core/test_ci_infra.py",
        "tests/infra_tests/core/test_ci_infra_process.py",
        "tests/infra_tests/core/test_local_gate.py",
    ),
    "infrastructure/core/pipeline/artifact_contracts.py": (
        "tests/infra_tests/core/pipeline/test_artifact_contracts.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
    ),
    "infrastructure/core/pipeline/stage_admission.py": (
        "tests/infra_tests/core/pipeline/test_artifact_contracts.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
    ),
    "infrastructure/core/testing/test_runner_outputs.py": (
        "tests/infra_tests/core/test_test_runner_receipts.py",
        "tests/infra_tests/reporting/test_result_loaders.py",
        "tests/infra_tests/reporting/test_project_verifier.py",
        "tests/infra_tests/reporting/test_pipeline_test_runner_integration.py",
    ),
    "infrastructure/core/_bounded_kill.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary_supervision.py",
        "tests/infra_tests/core/test_execution_boundary.py",
        "tests/infra_tests/core/test_execution_custody_boundary.py",
        "tests/infra_tests/core/test_bounded_run_guardian.py",
        "tests/infra_tests/core/test_guardian_startup_budget.py",
        "tests/infra_tests/core/test_pipeline_control_extensions.py",
        "tests/infra_tests/core/pipeline/test_multi_project_guardian_custody.py",
        "tests/infra_tests/core/pipeline/test_stage_source_launch.py",
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
    ),
    "infrastructure/core/pipeline/fingerprint_files.py": (
        "tests/infra_tests/core/pipeline/test_fingerprint_observations.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/reporting/test_readiness_source_traversal.py",
    ),
    "infrastructure/core/pipeline/fingerprints.py": (
        "tests/infra_tests/core/pipeline/test_artifact_contracts.py",
        "tests/infra_tests/core/pipeline/test_cache_identity.py",
        "tests/infra_tests/core/pipeline/test_distribution_identity.py",
        "tests/infra_tests/core/pipeline/test_fingerprint_observations.py",
        "tests/infra_tests/core/pipeline/test_loaded_source_custody.py",
        "tests/infra_tests/core/pipeline/test_report_finalization.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
        "tests/infra_tests/core/pipeline/test_tool_bindings.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/core/test_analysis_pipeline.py",
        "tests/infra_tests/core/test_execution_contract.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_parallel.py",
        "tests/infra_tests/project/test_public_reference_tree_policy.py",
        "tests/infra_tests/reporting/test_native_analysis_semantic_compare.py",
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_oracle_axis_facts.py",
        "tests/infra_tests/reporting/test_native_pdf_oracles.py",
        "tests/infra_tests/reporting/test_native_portable_source.py",
        "tests/infra_tests/reporting/test_native_selected_lineage.py",
        "tests/infra_tests/reporting/test_native_selected_native_coupling.py",
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
        "tests/infra_tests/reporting/test_pipeline_test_runner_integration.py",
        "tests/infra_tests/reporting/test_readiness_source_traversal.py",
    ),
    "infrastructure/core/pipeline/_stage_protocol.py": (
        "tests/infra_tests/core/pipeline/test_stage_source_launch.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
    ),
    "infrastructure/core/pipeline/stage_launch.py": (
        "tests/infra_tests/core/pipeline/test_stage_source_launch.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
    ),
    "infrastructure/core/analysis_stream.py": ("tests/infra_tests/core/test_analysis_file_observation.py",),
    "infrastructure/core/analysis_write_custody.py": (
        "tests/infra_tests/core/test_analysis_completed_writes.py",
        "tests/infra_tests/core/test_analysis_file_observation.py",
    ),
    "infrastructure/core/pipeline/stage_worker.py": (
        "tests/infra_tests/core/test_analysis_file_observation.py",
        "tests/infra_tests/core/pipeline/test_stage_source_launch.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
        "tests/infra_tests/core/test_analysis_launch.py",
        "tests/infra_tests/core/test_project_test_measurement.py",
    ),
    "infrastructure/core/pipeline/execution_environment.py": (
        "tests/infra_tests/core/test_execution_policy.py",
        "tests/infra_tests/core/pipeline/test_cache_identity.py",
    ),
    "infrastructure/core/testing/_ci_execution_files.py": ("tests/infra_tests/core/test_ci_execution_user.py",),
    "infrastructure/publishing/_standalone_git.py": ("tests/infra_tests/publishing/test_standalone_git_reads.py",),
    "infrastructure/publishing/_standalone_provider_admission.py": (
        "tests/infra_tests/publishing/test_standalone_install_projection.py",
        "tests/infra_tests/publishing/test_standalone_git_reads.py",
    ),
    "infrastructure/reporting/native_mermaid_runtime_selection.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/reporting/native_format_html_math_paint.py": (
        "tests/infra_tests/reporting/test_native_html_paint.py",
        "tests/infra_tests/reporting/test_native_html_hydration_ordinals.py",
        "tests/infra_tests/reporting/test_native_browser_oracles.py",
    ),
    "infrastructure/reporting/native_mermaid_paint_runtime.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/reporting/native_mermaid_source_reference.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_v122.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_v122_adapter.mjs": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_v122_batch_adapter.mjs": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_v11.py": ("tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",),
    "infrastructure/rendering/_mermaid_v11_adapter.mjs": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_v11_batch_adapter.mjs": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/reporting/native_format_acceptance_contracts.py": (
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
    ),
    "infrastructure/reporting/native_original_supervisor.py": (
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
    ),
    "infrastructure/core/pipeline/stages.py": (
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
        "tests/infra_tests/core/pipeline/test_stage_attempt_admission.py",
    ),
    "infrastructure/rendering/latex_texttt.py": (
        "tests/infra_tests/rendering/test_latex_texttt.py",
        "tests/infra_tests/rendering/test_latex_texttt_native.py",
    ),
    "infrastructure/rendering/latex_utils.py": (
        "tests/infra_tests/rendering/test_latex_utils.py",
        "tests/infra_tests/rendering/test_latex_texttt_native.py",
    ),
    "infrastructure/rendering/_slides_math_header.py": (
        "tests/infra_tests/rendering/test_slides_math_header.py",
        "tests/infra_tests/rendering/test_latex_texttt_native.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_pipeline_failure.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_pipeline_environment.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_cli.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_supervision.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_supervision.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_transfer_validation.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
    ),
    "infrastructure/project/installed_domain_acceptance.py": (
        "tests/infra_tests/project/test_installed_acceptance.py",
        "tests/infra_tests/project/test_installed_domain_acceptance.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_cli.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary_cli.py",
    ),
    "infrastructure/reporting/native_current_reader_inputs.py": (
        "tests/infra_tests/reporting/test_native_whole_portability.py",
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_revalidation_progress.py": (
        "tests/infra_tests/reporting/test_native_whole_portability.py",
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_installed_launcher.py": (
        "tests/infra_tests/reporting/test_native_cell_selection.py",
        "tests/infra_tests/reporting/test_native_installed_preflight.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
        "tests/infra_tests/reporting/test_native_whole_portability.py",
    ),
    "infrastructure/reporting/native_installed_invocation.py": (
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
        "tests/infra_tests/reporting/test_native_refusal_diagnosability.py",
        "tests/infra_tests/reporting/test_native_whole_portability.py",
    ),
    "infrastructure/reporting/native_installed_custody_capture.py": (
        "tests/infra_tests/reporting/test_native_installed_custody_capture.py",
    ),
    "infrastructure/project/public_acceptance_evidence.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
    ),
    "infrastructure/project/installed_acceptance_validation.py": (
        "tests/infra_tests/project/test_installed_acceptance.py",
        "tests/infra_tests/project/test_installed_companion_custody.py",
    ),
    "infrastructure/project/installed_acceptance_worker.py": (
        "tests/infra_tests/project/test_installed_acceptance.py",
        "tests/infra_tests/project/test_acceptance_build_policy.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_bootstrap.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_pipeline.py": (
        "tests/infra_tests/project/test_public_acceptance_pipeline_measurement.py",
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_validation.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_supervision.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_worker.py": (
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
    ),
    "infrastructure/publishing/publication_refresh_custody.py": (
        "tests/infra_tests/publishing/test_publication_refresh.py",
    ),
    "infrastructure/publishing/release_provider_graph.py": (
        "tests/infra_tests/publishing/test_publication_refresh.py",
        "tests/infra_tests/publishing/test_release_plan.py",
    ),
    "infrastructure/publishing/release_plan_transaction.py": ("tests/infra_tests/publishing/test_release_plan.py",),
    "infrastructure/reporting/native_current_nomination_batch.py": (
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_format_joint_source.py": (
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
    ),
    "infrastructure/reporting/native_source_provider_bootstrap.py": (
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
        "tests/infra_tests/reporting/test_native_worker_startup_diagnostics.py",
    ),
    "infrastructure/reporting/native_tool_producer.py": (
        "tests/infra_tests/rendering/test_native_render_custody.py",
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
    ),
    "infrastructure/reporting/release_readiness_snapshot.py": (
        "tests/infra_tests/reporting/test_readiness_snapshot.py",
    ),
    "infrastructure/reporting/release_readiness_validators.py": (
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
        "tests/infra_tests/reporting/test_required_readiness.py",
    ),
    "infrastructure/reporting/native_pdfium_provider_data.py": (
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_pdfium_source_wheel.py": (
        "tests/infra_tests/reporting/test_native_pdfium_batch_data.py",
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
        "tests/infra_tests/reporting/test_native_source_wheel_guard.py",
    ),
    "infrastructure/reporting/native_pdfium_revalidation.py": (
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_pdfium_runtime_data.py": (
        "tests/infra_tests/reporting/test_native_pdfium_runtime_guard.py",
        "tests/infra_tests/reporting/test_native_revalidation_data.py",
    ),
    "infrastructure/reporting/native_office_diagram_runtime.py": (
        "tests/infra_tests/reporting/test_native_pdfium_batch_data.py",
        "tests/infra_tests/reporting/test_native_pdfium_runtime_guard.py",
    ),
    "infrastructure/reporting/native_full_worker_pdfium.py": (
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
        "tests/infra_tests/reporting/test_native_pdfium_batch_data.py",
        "tests/infra_tests/reporting/test_native_pdfium_verify_current.py",
    ),
    "infrastructure/project/_hosted_api.py": (
        "tests/infra_tests/project/test_public_acceptance_literature_readback.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_hosted_api.py",
        "tests/infra_tests/project/test_public_hosted_origin.py",
        "tests/infra_tests/project/test_root_portable.py",
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_original_mutable_reception.py",
    ),
    "infrastructure/project/auxiliary_print_code.py": ("tests/infra_tests/project/test_auxiliary_print_custody.py",),
    "infrastructure/project/auxiliary_print_hosted.py": ("tests/infra_tests/project/test_auxiliary_print_custody.py",),
    "infrastructure/project/public_acceptance_auxiliary.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_cli.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_parallel.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_supervision.py",
    ),
    "infrastructure/project/public_acceptance_auxiliary_parallel.py": (
        "tests/infra_tests/project/test_auxiliary_audited_bootstrap.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary_parallel.py",
    ),
    "infrastructure/project/public_root_portable.py": ("tests/infra_tests/project/test_root_portable.py",),
    "infrastructure/project/public_hosted_origin.py": (
        "tests/infra_tests/project/test_public_acceptance_literature_readback.py",
        "tests/infra_tests/project/test_auxiliary_matrix.py",
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_hosted_api.py",
        "tests/infra_tests/project/test_public_hosted_origin.py",
        "tests/infra_tests/project/test_root_portable.py",
    ),
    "infrastructure/reporting/_native_hosted_launch.py": (
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
    ),
    "infrastructure/reporting/native_auxiliary_print_custody.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
    ),
    "infrastructure/reporting/native_environment_custody.py": (
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
        "tests/infra_tests/reporting/test_native_tool_promotion_failure.py",
        "tests/infra_tests/reporting/test_native_tool_stdin.py",
    ),
    "infrastructure/reporting/native_format_acceptance_checks.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_scientific_reference_replay.py",
        "tests/infra_tests/reporting/test_native_browser_oracles.py",
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
        "tests/infra_tests/reporting/test_native_format_control_replay.py",
        "tests/infra_tests/reporting/test_native_office_projection.py",
        "tests/infra_tests/reporting/test_native_office_reference.py",
        "tests/infra_tests/reporting/test_native_pdf_all_glyphs.py",
        "tests/infra_tests/reporting/test_native_pdf_oracles.py",
        "tests/infra_tests/reporting/test_native_portable_custody.py",
        "tests/infra_tests/reporting/test_native_projection_source_integration.py",
        "tests/infra_tests/reporting/test_native_qr_runtime_strict.py",
        "tests/infra_tests/reporting/test_native_raster_bounds.py",
        "tests/infra_tests/reporting/test_native_scientific_pdf_dispatch.py",
        "tests/infra_tests/reporting/test_native_tool_promotion_failure.py",
        "tests/infra_tests/reporting/test_readiness_artifact_oracles.py",
    ),
    "infrastructure/reporting/native_hosted_original_custody.py": (
        "tests/infra_tests/reporting/test_native_cell_selection.py",
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_original_mutable_reception.py",
    ),
    "infrastructure/reporting/native_hosted_reader.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
    ),
    "infrastructure/reporting/native_print_witness.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/reporting/test_native_print_dispatch.py",
    ),
    "infrastructure/reporting/native_print_witness_validation.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/reporting/test_native_print_dispatch.py",
    ),
    "infrastructure/reporting/native_tool_process.py": (
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
        "tests/infra_tests/reporting/test_native_original_launch_correctness.py",
        "tests/infra_tests/reporting/test_native_tool_promotion_failure.py",
        "tests/infra_tests/reporting/test_native_tool_stdin.py",
        "tests/infra_tests/reporting/test_native_worker_startup_diagnostics.py",
    ),
    "infrastructure/reporting/native_tool_replay.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/reporting/test_native_format_acceptance.py",
        "tests/infra_tests/reporting/test_native_portable_custody.py",
        "tests/infra_tests/reporting/test_native_tool_promotion_failure.py",
    ),
    "infrastructure/reporting/required_candidate_collection.py": (
        "tests/infra_tests/reporting/test_native_hosted_credentials.py",
        "tests/infra_tests/reporting/test_native_installed_launch_contract.py",
    ),
    "infrastructure/reporting/native_source_external_admission.py": (
        "tests/infra_tests/project/test_public_source_body_admission.py",
        "tests/infra_tests/reporting/test_native_pdfium_runtime_guard.py",
        "tests/infra_tests/reporting/test_native_pdfium_verify_current.py",
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
        "tests/infra_tests/reporting/test_native_source_wheel_guard.py",
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
    ),
    "infrastructure/reporting/native_stage_child.py": (
        "tests/infra_tests/reporting/test_native_stage_child_contracts.py",
    ),
    "infrastructure/reporting/readiness_receipts.py": (
        "tests/infra_tests/project/test_public_acceptance_literature_group.py",
        "tests/infra_tests/project/test_auxiliary_matrix.py",
        "tests/infra_tests/project/test_copy_exemplar.py",
        "tests/infra_tests/project/test_public_acceptance.py",
        "tests/infra_tests/project/test_public_acceptance_auxiliary.py",
        "tests/infra_tests/project/test_public_acceptance_dependencies.py",
        "tests/infra_tests/project/test_public_reference.py",
        "tests/infra_tests/project/test_public_source_body_admission.py",
        "tests/infra_tests/project/test_root_acceptance.py",
        "tests/infra_tests/project/test_root_runtime_controls.py",
        "tests/infra_tests/project/test_root_source_controls.py",
        "tests/infra_tests/publishing/test_release_acceptance.py",
        "tests/infra_tests/reporting/test_native_installed_preparation_source.py",
        "tests/infra_tests/reporting/test_original_job_outcome.py",
        "tests/infra_tests/reporting/test_readiness_snapshot.py",
        "tests/infra_tests/reporting/test_readiness_source_traversal.py",
        "tests/infra_tests/reporting/test_release_readiness.py",
        "tests/infra_tests/reporting/test_required_acceptance_aggregate.py",
        "tests/infra_tests/reporting/test_required_readiness.py",
        "tests/infra_tests/reporting/test_runtime_case_evidence.py",
        "tests/infra_tests/publishing/test_composed_acceptance.py",
        "tests/infra_tests/reporting/test_evidence_class_composition.py",
        "tests/infra_tests/reporting/test_evidence_class_composition_gate.py",
    ),
    "infrastructure/reporting/native_print_source_loader.py": (
        "tests/infra_tests/project/test_auxiliary_print_custody.py",
        "tests/infra_tests/reporting/test_native_print_dispatch.py",
    ),
}

# These public writer/reconstruction contracts supplement conventional and
# broad package discovery; they must never narrow the existing selection.
_PAPER_FRONTMATTER_TESTS = (
    "tests/infra_tests/rendering/test_paper_frontmatter.py",
    "tests/infra_tests/rendering/test_paper_frontmatter_native.py",
    "tests/infra_tests/reporting/test_paper_frontmatter_reconstruction.py",
    "tests/infra_tests/reporting/test_paper_frontmatter_reconstruction_native.py",
)
SUPPLEMENTAL_TEST_OWNERS: dict[str, tuple[str, ...]] = {
    "infrastructure/reporting/native_execution_lineage.py": (
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
    ),
    "infrastructure/core/analysis_data_custody.py": (
        "tests/infra_tests/reporting/test_native_project_provider_batch.py",
    ),
    # The native converter jobs run these probes after their Root module.
    # A probe-only edit must still select that module in the workflow matrix.
    **{
        f".github/actions/check-browser/{probe}.py": (f"tests/infra_tests/{module}.py",)
        for module, probes in (
            ("reporting/test_native_browser_scientific_structure", ("contracts", "numbered", "print")),
            ("reporting/test_native_project_provider_batch", ("figure_inputs", "literature_inputs")),
            ("project/test_scientific_reference_replay", ("pdf_scripts", "slides", "hosted_scripts")),
        )
        for probe in probes
    },
    ".github/actions/upload-readiness-shards/action.yml": (
        "tests/infra_tests/reporting/test_native_workflow_transport.py",
    ),
    "infrastructure/rendering/_mermaid_profile_io.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/rendering/_mermaid_native_profile.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/reporting/native_mermaid_batch_source_reference.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/reporting/native_office_mermaid_source.py": (
        "tests/infra_tests/reporting/test_native_mermaid_runtime_profile.py",
    ),
    "infrastructure/steganography/metadata.py": ("tests/infra_tests/steganography/test_processor.py",),
    "infrastructure/core/secrets.py": ("tests/infra_tests/steganography/test_kmyth_adapter.py",),
    "infrastructure/steganography/publication.py": (
        "tests/infra_tests/steganography/test_publication.py",
        "tests/infra_tests/steganography/test_processor.py",
        "tests/infra_tests/steganography/test_hashing.py",
    ),
    "infrastructure/steganography/encryption.py": ("tests/infra_tests/steganography/test_processor.py",),
    "infrastructure/core/config/schema.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/_paper_frontmatter.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/_paper_frontmatter_render.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/manuscript_discovery.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/pipeline.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/core.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/_combined_exports.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/_pdf_markdown_combine.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/_pdf_combined_preamble.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/pdf_renderer.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/web_renderer.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/rendering/manuscript_composition.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/reporting/native_hydration_reconstruction.py": _PAPER_FRONTMATTER_TESTS,
    "infrastructure/reporting/native_code_contextual_compare.py": _PAPER_FRONTMATTER_TESTS,
}

__all__ = ["SOURCE_TEST_OWNERS", "SUPPLEMENTAL_TEST_OWNERS"]
