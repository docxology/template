"""Tests for verified evidence registry validation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from infrastructure.core.pipeline.artifacts import STABLE_LOCAL_OUTPUT_INVENTORY_MODE
from infrastructure.validation.cli.main import validate_evidence_command
from infrastructure.validation.evidence_registry import (
    EVIDENCE_REGISTRY_REPORT_SCHEMA,
    ClaimOccurrence,
    EvidenceFact,
    VerifiedEvidenceRegistry,
    _number_variants,
    build_project_evidence_registry,
    missing_evidence_source_paths,
    unsupported_citation_tokens,
    unsupported_number_tokens,
    validate_text_against_registry,
    write_evidence_registry_report,
)


def test_missing_evidence_source_paths_detects_stale_local_claim_reference(tmp_path: Path) -> None:
    registry = VerifiedEvidenceRegistry(
        [EvidenceFact(kind="number", value="3", source="claims.yaml", source_path="output/data/missing.json")]
    )

    assert missing_evidence_source_paths(tmp_path, registry) == ("output/data/missing.json",)


def test_missing_evidence_source_paths_accepts_existing_local_file(tmp_path: Path) -> None:
    source = tmp_path / "output" / "data" / "result.json"
    source.parent.mkdir(parents=True)
    source.write_text("{}", encoding="utf-8")
    registry = VerifiedEvidenceRegistry(
        [EvidenceFact(kind="number", value="3", source="claims.yaml", source_path="output/data/result.json")]
    )

    assert missing_evidence_source_paths(tmp_path, registry) == ()


def test_missing_evidence_source_paths_accepts_existing_local_directory(tmp_path: Path) -> None:
    """Collection-level provenance may name an existing output directory."""
    (tmp_path / "output" / "figures").mkdir(parents=True)
    registry = VerifiedEvidenceRegistry(
        [
            EvidenceFact(
                kind="artifact",
                value="figures",
                source="claim ledger",
                source_path="output/figures/",
            )
        ]
    )

    assert missing_evidence_source_paths(tmp_path, registry) == ()


def test_missing_evidence_source_paths_accepts_existing_repository_source(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "templates" / "example"
    shared = tmp_path / "infrastructure" / "shared.py"
    project.mkdir(parents=True)
    shared.parent.mkdir(parents=True)
    shared.write_text("# shared contract\n", encoding="utf-8")
    registry = VerifiedEvidenceRegistry(
        [
            EvidenceFact(
                kind="number", value="3", source="infrastructure/shared.py", source_path="infrastructure/shared.py"
            )
        ]
    )

    assert missing_evidence_source_paths(project, registry, repo_root=tmp_path) == ()


def test_missing_evidence_source_paths_accepts_project_outside_repository(tmp_path: Path) -> None:
    """A sidecar project may resolve outside the renderer repository boundary."""
    project = tmp_path.parent / "private-project"
    project.mkdir()
    source = project / "manuscript" / "config.yaml"
    source.parent.mkdir()
    source.write_text("paper: {}\n", encoding="utf-8")
    registry = VerifiedEvidenceRegistry(
        [EvidenceFact(kind="artifact", value="config", source="config", source_path="manuscript/config.yaml")]
    )

    assert missing_evidence_source_paths(project, registry, repo_root=tmp_path) == ()


def test_missing_evidence_source_paths_rejects_existing_path_outside_repository(tmp_path: Path) -> None:
    project = tmp_path / "project"
    outside = tmp_path.parent / "outside-evidence.txt"
    project.mkdir()
    outside.write_text("secret\n", encoding="utf-8")
    registry = VerifiedEvidenceRegistry(
        [EvidenceFact(kind="number", value="3", source="outside", source_path="../../outside-evidence.txt")]
    )

    assert missing_evidence_source_paths(project, registry, repo_root=tmp_path) == ("../../outside-evidence.txt",)


def test_registry_validates_supported_numbers_and_citations() -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="42", source="metrics.json:answer"))
    registry.add(EvidenceFact(kind="citation", value="smith2026", source="references.bib"))

    report = validate_text_against_registry(
        "The result is 42 units and follows @smith2026.",
        registry,
    )

    assert unsupported_number_tokens(report) == []
    assert unsupported_citation_tokens(report) == []


def test_registry_accepts_bounded_rounding_of_small_generated_measurements() -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(
        EvidenceFact(
            kind="number",
            value="0.0012065640438283457",
            source="output/data/ablation.json:$.rows[0].noise_inflation",
        )
    )

    report = validate_text_against_registry(
        "# Results\nThe measured inflation was 0.00121.",
        registry,
    )

    assert unsupported_number_tokens(report) == []


def test_registry_flags_unsupported_numbers_and_citations() -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="42", source="metrics.json:answer"))
    registry.add(EvidenceFact(kind="citation", value="smith2026", source="references.bib"))

    report = validate_text_against_registry(
        "The result is 43 units and follows @doe2026.",
        registry,
    )

    assert unsupported_number_tokens(report) == ["43"]
    assert unsupported_citation_tokens(report) == ["doe2026"]


def test_registry_detects_sentence_final_number_before_period() -> None:
    report = validate_text_against_registry("# Results\nThe measured count was 999.", VerifiedEvidenceRegistry())

    assert [issue.value for issue in report.errors] == ["999"]
    assert report.errors[0].line_number == 2


def test_registry_ignores_url_doi_and_ordered_list_identifiers() -> None:
    text = """
# Results
12. Read the [record](https://doi.org/10.5281/zenodo.19139090), DOI 10.1000/182.
The measured count was 999.
"""

    report = validate_text_against_registry(text, VerifiedEvidenceRegistry())

    assert [issue.value for issue in report.errors] == ["999"]


def test_registry_ignores_cryptographic_algorithm_identifiers() -> None:
    report = validate_text_against_registry(
        "# Results\nArtifacts use SHA-1, SHA-256, SHA3-512, and BLAKE2-256; the measured count was 999.",
        VerifiedEvidenceRegistry(),
    )

    assert [issue.value for issue in report.errors] == ["999"]


def test_registry_ignores_matrix_indices_and_bibliographic_page_locators() -> None:
    registry = VerifiedEvidenceRegistry(
        [
            EvidenceFact(kind="citation", value="paper2026", source="references.bib"),
            EvidenceFact(kind="section", value="sec:part_0_intro", source="manuscript/part_0/intro.md"),
        ]
    )
    text = (
        "# Results\n"
        r"The matrix entry is $a_{21}$; see [@paper2026, pp. 12–14]. "
        "Continue at [@sec:part_0_intro]. The measured count was 999."
    )

    report = validate_text_against_registry(text, registry)

    assert [issue.value for issue in report.errors] == ["999"]
    assert unsupported_citation_tokens(report) == []


def test_registry_ignores_pandoc_widths_and_numbers_in_cited_bibliography_rows() -> None:
    registry = VerifiedEvidenceRegistry([EvidenceFact(kind="citation", value="paper2026", source="references.bib")])
    text = """
# Results
![Measured curve](plot.png){#fig:curve width=85%}
| [@paper2026] | Case study 29 | DOI 10.1000/182 |
"""

    report = validate_text_against_registry(text, registry)

    assert report.errors == []


def test_registry_ignores_structural_table_figure_and_pipeline_ordinals() -> None:
    text = """
# Results
Table 6 summarizes the result.
Figure 8 shows the workflow.
| artifact | stage |
| fulltext_assessment.json | 06 |
| measured value | 999 |
"""

    report = validate_text_against_registry(text, VerifiedEvidenceRegistry())

    assert [issue.value for issue in report.errors] == ["999"]


def test_registry_does_not_ignore_non_padded_numeric_table_claims() -> None:
    report = validate_text_against_registry(
        "# Results\n| metric | value |\n| accuracy | 6 |\n",
        VerifiedEvidenceRegistry(),
    )

    assert [issue.value for issue in report.errors] == ["6"]


def test_build_project_registry_collects_variables_bibtex_figures_and_data(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "output" / "data").mkdir(parents=True)
    (project / "manuscript" / "sections").mkdir(parents=True)
    (project / "data").mkdir()
    (project / "output" / "figures").mkdir(parents=True)

    (project / "output" / "data" / "manuscript_variables.json").write_text(
        '{"SAMPLE_SIZE": 128, "ERROR_RATE": 0.125}',
        encoding="utf-8",
    )
    (project / "output" / "data" / "results.csv").write_text(
        'name,iterations\nsmall,"2,000"\n',
        encoding="utf-8",
    )
    (project / "manuscript" / "references.bib").write_text(
        "@article{smith2026,title={A}}\n",
        encoding="utf-8",
    )
    (project / "manuscript" / "sections" / "01.md").write_text(
        "![Figure](../figures/plot.png){#fig:plot}\n\nTable: Values {#tbl:values}\n",
        encoding="utf-8",
    )
    (project / "data" / "claims.json").write_text(
        '[{"claim_id": "c1", "value": 128}]',
        encoding="utf-8",
    )
    (project / "figures.yaml").write_text(
        """
section_figures:
  methods_sheaf:
    - id: sheaf_layers_overview
      number: 6
""",
        encoding="utf-8",
    )
    sheaf_config = project / "manuscript" / "sheaf"
    sheaf_config.mkdir(parents=True)
    (sheaf_config / "tracks.yaml").write_text(
        """
tracks:
  simulation:
    order: 30
""",
        encoding="utf-8",
    )
    (project / "output" / "figures" / "plot.png").write_bytes(b"png")

    registry = build_project_evidence_registry(project)

    assert registry.has("number", "128")
    assert registry.has("number", "0.125")
    assert registry.has("number", "2000")
    assert registry.has("number", "2,000")
    assert registry.has("citation", "smith2026")
    assert registry.has("figure", "fig:plot")
    assert registry.has("table", "tbl:values")
    assert registry.has("artifact", "output/figures/plot.png")
    assert registry.has("number", "6")
    assert registry.has("number", "30")
    assert {fact.source_tier for fact in registry.lookup("number", "6")} == {"configuration"}
    assert {fact.source_path for fact in registry.lookup("number", "30")} == {"manuscript/sheaf/tracks.yaml"}

    report = validate_text_against_registry(
        "The generated table reports 2,000 iterations. Figure 6 lists track order 30.",
        registry,
    )
    assert unsupported_number_tokens(report) == []


def test_build_project_registry_collects_config_reports_and_nested_run_artifacts(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "manuscript").mkdir(parents=True)
    (project / "output" / "reports").mkdir(parents=True)
    (project / "output" / "runs" / "run_1").mkdir(parents=True)
    (project / "manuscript" / "config.yaml").write_text("sample_size: 64\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        '[project]\nrequires-python = ">=3.12"\n\n[tool.coverage.report]\nfail_under = 91\n',
        encoding="utf-8",
    )
    (project / "output" / "reports" / "analysis.json").write_text('{"accuracy": 0.85}', encoding="utf-8")
    (project / "output" / "runs" / "run_1" / "summary.json").write_text('{"iterations": 80}', encoding="utf-8")
    # Control reports must never become self-supporting evidence sources.
    (project / "output" / "reports" / "validation_report.json").write_text(
        '{"unsupported_claim": 999}', encoding="utf-8"
    )
    (project / "output" / "reports" / "validation_report.md").write_text(
        "# Validation\n\nUnsupported claim: 999.\n", encoding="utf-8"
    )

    registry = build_project_evidence_registry(project)

    assert registry.has("number", "64")
    assert registry.has("number", "3.12")
    assert registry.has("number", "91")
    assert registry.has("number", "85%")
    assert registry.has("number", "80")
    assert not registry.has("number", "999")
    assert not registry.has("artifact", "output/reports/validation_report.json")
    assert not registry.has("artifact", "output/reports/validation_report.md")
    assert {fact.source_tier for fact in registry.lookup("number", "0.85")} == {"generated_metric"}
    assert {fact.source_path for fact in registry.lookup("number", "3.12")} == {"pyproject.toml"}


def test_registry_does_not_infer_numbers_from_root_manuscript_report(tmp_path: Path) -> None:
    output = tmp_path / "output"
    domain_reports = output / "domain"
    domain_reports.mkdir(parents=True)
    (output / "manuscript_report.json").write_text(
        '{"structure": {"word_count": 347}, "metrics": {"count": 83}}', encoding="utf-8"
    )
    (domain_reports / "manuscript_report.json").write_text('{"measured": 59}', encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    (data / "claim_ledger.json").write_text(
        '{"claims": [{"claim_id": "verified-count", "value": 83, "artifact_path": "output/manuscript_report.json"}]}',
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(tmp_path)
    report = validate_text_against_registry("The results were 347, 59 and 83.", registry, strict=True)

    assert [(issue.kind, issue.value) for issue in report.errors] == [("number", "347")]
    assert registry.has("artifact", "output/manuscript_report.json")
    assert {fact.source_path for fact in registry.lookup("number", "59")} == {"output/domain/manuscript_report.json"}
    assert {fact.source_tier for fact in registry.lookup("number", "83")} == {"claim_ledger"}
    assert missing_evidence_source_paths(tmp_path, registry) == ()


def test_registry_does_not_infer_numbers_from_manuscript_composition_report(tmp_path: Path) -> None:
    reports = tmp_path / "output" / "reports"
    reports.mkdir(parents=True)
    (reports / "manuscript_composition.json").write_text(
        json.dumps(
            {
                "ordered_inputs": [{"ordinal": 1, "size_bytes": 4242}],
                "combined_size_bytes": 777,
            }
        ),
        encoding="utf-8",
    )
    data = tmp_path / "data"
    data.mkdir()
    (data / "claim_ledger.json").write_text(
        '{"claims": [{"claim_id": "combined-size", "value": 777, '
        '"artifact_path": "output/reports/manuscript_composition.json"}]}',
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(tmp_path)
    report = validate_text_against_registry("The build reported 4242 and 777.", registry, strict=True)

    assert [(issue.kind, issue.value) for issue in report.errors] == [("number", "4242")]
    assert registry.has("artifact", "output/reports/manuscript_composition.json")
    assert {fact.source_tier for fact in registry.lookup("number", "777")} == {"claim_ledger"}
    assert missing_evidence_source_paths(tmp_path, registry) == ()


def test_project_registry_is_invariant_to_ignored_runtime_and_control_reports(tmp_path: Path, monkeypatch) -> None:
    """Stage 4 evidence cannot depend on Stage 5/self-report or runtime residue."""
    project = tmp_path / "project"
    result = project / "output" / "data" / "result.json"
    result.parent.mkdir(parents=True)
    result.write_text('{"measured": 7}\n', encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607 - fixed test argv
    (project / ".gitignore").write_text("output/data/runtime*\n", encoding="utf-8")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")

    baseline = build_project_evidence_registry(project).to_dict()

    residue = {
        "output/reports/output_statistics.json": '{"total_files": 999}\n',
        "output/reports/.history/telemetry-1.json": '{"cpu": 42}\n',
        "output/logs/pipeline.log": "runtime\n",
        "output/pdf/paper.aux": "aux\n",
        "output/data/runtime.csv": "metric\n987654321\n",
        "output/data/runtime_claim_ledger.json": json.dumps({"claims": [{"claim_id": "runtime", "value": 987654321}]}),
    }
    for relative, content in residue.items():
        path = project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    rerun = build_project_evidence_registry(project).to_dict()

    assert rerun == baseline
    assert not any(fact["source_path"].endswith("output_statistics.json") for fact in rerun["facts"])
    assert not any(fact["source_path"].endswith("runtime.csv") for fact in rerun["facts"])
    assert not any(fact["source_path"].endswith("runtime_claim_ledger.json") for fact in rerun["facts"])

    new_evidence = project / "output" / "data" / "new_result.json"
    new_evidence.write_text('{"measured": 8}\n', encoding="utf-8")
    changed = build_project_evidence_registry(project).to_dict()
    assert changed != baseline
    assert any(fact["source_path"].endswith("new_result.json") for fact in changed["facts"])


def test_private_blanket_ignored_output_still_supplies_stable_local_evidence(tmp_path: Path) -> None:
    """A private sidecar may ignore output/ without erasing its local facts."""
    project = tmp_path / "private-project"
    result = project / "output" / "data" / "result.json"
    result.parent.mkdir(parents=True)
    result.write_text('{"score": 246813579}\n', encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607 - fixed test argv
    (project / ".gitignore").write_text("output/\n", encoding="utf-8")

    registry = build_project_evidence_registry(
        project,
        output_inventory_mode=STABLE_LOCAL_OUTPUT_INVENTORY_MODE,
    )

    assert registry.has("number", "246813579")
    assert registry.has("artifact", "output/data/result.json")


def test_build_project_registry_bounds_raw_json_arrays_but_keeps_scalar_summaries(tmp_path: Path) -> None:
    project = tmp_path / "project"
    data = project / "output" / "data"
    data.mkdir(parents=True)
    (data / "matrix.json").write_text(
        json.dumps({"summary": {"feature_count": 500}, "matrix": [[index] for index in range(300)]}),
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)

    assert registry.has("number", "500")
    assert not registry.has("number", "299")


def test_build_project_registry_collects_manuscript_asset_tables(tmp_path: Path) -> None:
    project = tmp_path / "project"
    assets = project / "manuscript" / "assets" / "data"
    assets.mkdir(parents=True)
    (assets / "fixture.csv").write_text("group,value\ncontrol,2.10\n", encoding="utf-8")

    registry = build_project_evidence_registry(project)

    assert registry.has("number", "2.10")
    assert {fact.source_path for fact in registry.lookup("number", "2.10")} == {"manuscript/assets/data/fixture.csv"}


def test_build_project_registry_collects_docs_manuscript_bibliography_and_labels(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manuscript = project / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "references.bib").write_text(
        "@article{docs2026,title={Docs layout}}\n",
        encoding="utf-8",
    )
    (manuscript / "01_methods.md").write_text(
        "# Methods {#sec:docs}\n\n![Result](result.png){#fig:docs}\n",
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)

    assert registry.has("citation", "docs2026")
    assert registry.has("section", "sec:docs")
    assert registry.has("figure", "fig:docs")
    assert {fact.source_path for fact in registry.lookup("citation", "docs2026")} == {"docs/manuscript/references.bib"}


def test_generated_registry_resolves_only_selected_manuscript_labels(tmp_path: Path) -> None:
    project = tmp_path / "project"
    source = project / "manuscript"
    source.mkdir(parents=True)
    (source / "chapter.md").write_text("# Old chapter {#sec:authored}\n", encoding="utf-8")
    (source / "references.bib").write_text("@article{oldkey,title={Old}}\n", encoding="utf-8")
    generated = project / "output" / "manuscript"
    (generated / "chapters").mkdir(parents=True)
    (generated / "config.yaml").write_text(
        "# Generated manuscript ordering\nfront_matter:\n  files:\n    - chapters/selected.md\n",
        encoding="utf-8",
    )
    (generated / "chapters" / "selected.md").write_text(
        "# Methods {#sec:selected}\n"
        "![Result](result.png){#fig:selected}\n"
        "Table: Result {#tbl:selected}\n"
        "Equation {#eq:selected}\n"
        "Listing: Example {#lst:selected}\n",
        encoding="utf-8",
    )
    (generated / "leftover.md").write_text("# Leftover {#sec:leftover}\n", encoding="utf-8")
    (generated / "references.bib").write_text("@article{newkey,title={New}}\n", encoding="utf-8")
    (generated / "residue").mkdir()
    (generated / "residue/old.bib").write_text(
        "@article{residuekey,title={Unconsumed bibliography}}\n", encoding="utf-8"
    )

    registry = build_project_evidence_registry(project)
    report = validate_text_against_registry(
        "# Results\nSee [@sec:selected; @fig:selected; @tbl:selected; @eq:selected; @lst:selected; @newkey].\n"
        "Not [@sec:authored; @sec:leftover; @sec:missing; @fig:missing; @tbl:missing; @eq:missing; "
        "@lst:missing; @oldkey; @missingkey; @residuekey].\n",
        registry,
    )

    assert set(unsupported_citation_tokens(report)) == {
        "sec:authored",
        "sec:leftover",
        "sec:missing",
        "fig:missing",
        "tbl:missing",
        "eq:missing",
        "lst:missing",
        "oldkey",
        "missingkey",
        "residuekey",
    }
    assert {fact.source_path for fact in registry.lookup("section", "sec:selected")} == {
        "output/manuscript/chapters/selected.md"
    }
    assert {fact.source_path for fact in registry.lookup("citation", "newkey")} == {"output/manuscript/references.bib"}


@pytest.mark.parametrize("marker", ["", "# Project-resolved config\n"])
def test_undeclared_output_does_not_replace_manuscript_label_scope(tmp_path: Path, marker: str) -> None:
    project = tmp_path / "project"
    source = project / "manuscript"
    source.mkdir(parents=True)
    (source / "chapter.md").write_text("# Methods {#sec:authored}\n", encoding="utf-8")
    generated = project / "output" / "manuscript"
    generated.mkdir(parents=True)
    (generated / "config.yaml").write_text(marker + "paper: {}\n", encoding="utf-8")
    (generated / "chapter.md").write_text("# Residue {#sec:residue}\n", encoding="utf-8")
    (generated / "references.bib").write_text("@article{residuekey,title={Residue}}\n", encoding="utf-8")

    registry = build_project_evidence_registry(project)
    report = validate_text_against_registry("# Results\nSee [@sec:authored; @sec:residue; @residuekey].\n", registry)

    assert set(unsupported_citation_tokens(report)) == {"sec:residue", "residuekey"}


@pytest.mark.parametrize("local_mode", [False, True])
def test_generated_labels_respect_stable_output_admission(tmp_path: Path, local_mode: bool) -> None:
    project = tmp_path / "project"
    generated = project / "output" / "manuscript"
    generated.mkdir(parents=True)
    (generated / "config.yaml").write_text(
        "# Generated manuscript ordering\nfront_matter:\n  files:\n    - chapter.md\n",
        encoding="utf-8",
    )
    (generated / "chapter.md").write_text("# Methods {#sec:selected}\n", encoding="utf-8")
    (generated / "references.bib").write_text("@article{selectedkey,title={Selected}}\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S603, S607 - fixed test argv
    (project / ".gitignore").write_text("output/\n", encoding="utf-8")

    registry = (
        build_project_evidence_registry(project, output_inventory_mode=STABLE_LOCAL_OUTPUT_INVENTORY_MODE)
        if local_mode
        else build_project_evidence_registry(project)
    )
    report = validate_text_against_registry("# Results\nSee [@sec:selected; @selectedkey].\n", registry)

    assert set(unsupported_citation_tokens(report)) == (set() if local_mode else {"sec:selected", "selectedkey"})


def test_registry_validates_internal_section_and_equation_references(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manuscript = project / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "01.md").write_text(
        "# Methods {#sec:methods}\n\n"
        "The update is defined below:\n\n"
        "$$\n"
        "x_{k+1} = x_k - \\alpha g_k\n"
        "\\label{eq:update}\n"
        "$$\n",
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)
    report = validate_text_against_registry("See [@sec:methods] and [@eq:update].", registry)

    assert registry.has("section", "sec:methods")
    assert registry.has("equation", "eq:update")
    assert unsupported_citation_tokens(report) == []


def test_registry_validates_internal_listing_references(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manuscript = project / "manuscript"
    manuscript.mkdir(parents=True)
    manuscript.joinpath("01_methods.md").write_text(
        "# Methods\n\nListing: Example {#lst:example}\n\nSee [@lst:example].\n",
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)
    report = validate_text_against_registry("# Results\nSee [@lst:example].", registry)

    assert registry.has("listing", "lst:example")
    assert unsupported_citation_tokens(report) == []


def test_registry_accepts_numeric_variants_and_preserves_provenance() -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(
        EvidenceFact(
            kind="number",
            value="0.125",
            source="output/data/manuscript_variables.json:$.ERROR_RATE",
            source_path="output/data/manuscript_variables.json",
            source_field="$.ERROR_RATE",
            source_tier="generated_metric",
            tolerance=0.001,
        )
    )

    report = validate_text_against_registry("The Results show 12.5% error.", registry)

    assert unsupported_number_tokens(report) == []
    fact = registry.lookup("number", "12.5")[0]
    assert fact.source_path == "output/data/manuscript_variables.json"
    assert fact.source_field == "$.ERROR_RATE"
    assert fact.source_tier == "generated_metric"


def test_strict_zones_fail_but_introduction_numbers_warn() -> None:
    registry = VerifiedEvidenceRegistry()
    text = """
# Introduction
Prior work often reports 77 cases.

# Results
The measured value was 43 units.
"""

    report = validate_text_against_registry(text, registry)

    assert [issue.value for issue in report.warnings] == ["77"]
    assert [issue.value for issue in report.errors] == ["43"]
    assert report.has_errors is True


def test_registry_ignores_inline_and_fenced_code_examples() -> None:
    registry = VerifiedEvidenceRegistry()
    text = """
# Results
Use `[@key]` to illustrate syntax; do not treat `999` as a claim.

```markdown
The result is 888 and cites [@missing].
```
"""

    report = validate_text_against_registry(text, registry)

    assert unsupported_number_tokens(report) == []
    assert unsupported_citation_tokens(report) == []


def test_write_evidence_registry_report(tmp_path: Path) -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="citation", value="smith2026", source="manuscript/references.bib"))

    report_path = write_evidence_registry_report(tmp_path, registry)

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["schema"] == EVIDENCE_REGISTRY_REPORT_SCHEMA
    assert payload["fact_count"] == 1
    assert payload["kind_counts"] == {"citation": 1}
    assert payload["omitted_fact_count"] == 0
    assert payload["sample_facts"][0]["value"] == "smith2026"
    assert report_path == tmp_path / "reports" / "evidence_registry.json"


def test_new_fact_timestamp_honors_reproducible_build_epoch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    fact = EvidenceFact(
        kind="citation",
        value="smith2026",
        source="manuscript/references.bib",
    )
    assert fact.checked_at == "1970-01-01T00:00:00Z"


def test_write_evidence_registry_report_preserves_stable_fact_timestamps(tmp_path: Path) -> None:
    first = VerifiedEvidenceRegistry()
    first.add(
        EvidenceFact(
            kind="citation",
            value="smith2026",
            source="manuscript/references.bib",
            checked_at="2026-05-24T00:00:00+00:00",
        )
    )
    report_path = write_evidence_registry_report(tmp_path, first)
    first_payload = report_path.read_text(encoding="utf-8")

    second = VerifiedEvidenceRegistry()
    second.add(
        EvidenceFact(
            kind="citation",
            value="smith2026",
            source="manuscript/references.bib",
            checked_at="2026-05-24T00:01:00+00:00",
        )
    )
    write_evidence_registry_report(tmp_path, second)

    assert report_path.read_text(encoding="utf-8") == first_payload


def test_compact_registry_report_caps_samples_and_summarizes_facts() -> None:
    registry = VerifiedEvidenceRegistry(
        EvidenceFact(kind="citation", value=f"smith{i}", source="references.bib", source_tier="bibliography")
        for i in range(250)
    )
    registry.add(
        EvidenceFact(
            kind="number",
            value="88",
            source="output/data/results.json",
            source_tier="generated_metric",
            stale=True,
        )
    )

    payload = registry.to_compact_dict(sample_limit=3)

    assert payload["schema"] == EVIDENCE_REGISTRY_REPORT_SCHEMA
    assert payload["fact_count"] == 252
    assert payload["kind_counts"] == {"citation": 250, "number": 2}
    assert payload["source_tiers"] == {"bibliography": 250, "generated_metric": 2}
    assert len(payload["sample_facts"]) == 3
    assert payload["omitted_fact_count"] == 249
    assert payload["freshness_warnings"][0]["value"] == "88"


def test_full_registry_report_is_explicit_debug_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="citation", value="smith2026", source="manuscript/references.bib"))
    full_path = tmp_path / "reports" / "evidence_registry_full.json"

    monkeypatch.delenv("TEMPLATE_EVIDENCE_REGISTRY_FULL", raising=False)
    write_evidence_registry_report(tmp_path, registry)
    assert full_path.exists() is False

    monkeypatch.setenv("TEMPLATE_EVIDENCE_REGISTRY_FULL", "1")
    write_evidence_registry_report(tmp_path, registry)
    full_payload = json.loads(full_path.read_text(encoding="utf-8"))
    assert full_payload["facts"][0]["value"] == "smith2026"

    monkeypatch.delenv("TEMPLATE_EVIDENCE_REGISTRY_FULL", raising=False)
    write_evidence_registry_report(tmp_path, registry)
    assert full_path.exists() is False


def test_claim_ledger_ingestion_preserves_claim_metadata_and_freshness(tmp_path: Path) -> None:
    project = tmp_path / "project"
    (project / "data").mkdir(parents=True)
    (project / "data" / "claim_ledger.json").write_text(
        """
[
  {
    "claim_id": "c-error-rate",
    "kind": "number",
    "value": 88,
    "source": "output/data/results.json",
    "source_tier": "claim_ledger",
    "freshness": "stale",
    "artifact_path": "output/data/results.json"
  }
]
""",
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)
    fact = registry.lookup("number", "88")[0]
    report_path = write_evidence_registry_report(project / "output", registry)
    payload = report_path.read_text(encoding="utf-8")

    assert fact.source_field == "c-error-rate"
    assert fact.source_tier == "claim_ledger"
    assert fact.stale is True
    assert '"freshness_warnings"' in payload


def test_trusted_number_tiers_rejects_self_referential_metric() -> None:
    registry = VerifiedEvidenceRegistry()
    # A strict-zone number that traces ONLY to the run's own generated output.
    registry.add(
        EvidenceFact(kind="number", value="0.873", source="output/data/ml_task.json", source_tier="generated_metric")
    )
    text = "## Results\n\nThe held-out accuracy was 0.873 on the test set.\n"
    trusted = frozenset({"bibliography", "data_source", "claim_ledger"})

    # Opt-in tier filter: a strict number tracing only to generated_metric is an error.
    strict_report = validate_text_against_registry(text, registry, trusted_number_tiers=trusted)
    assert any(issue.kind == "number" and issue.value == "0.873" for issue in strict_report.errors)

    # Default (None) preserves the historical behavior — the number is accepted.
    default_report = validate_text_against_registry(text, registry)
    assert not any(issue.value == "0.873" for issue in default_report.errors)


def test_trusted_number_tiers_accepts_external_source() -> None:
    registry = VerifiedEvidenceRegistry()
    # The same number, but tagged as coming from an input data source (external truth).
    registry.add(EvidenceFact(kind="number", value="0.873", source="data/input.json", source_tier="data_source"))
    text = "## Results\n\nThe held-out accuracy was 0.873 on the test set.\n"
    report = validate_text_against_registry(text, registry, trusted_number_tiers=frozenset({"data_source"}))
    assert not any(issue.value == "0.873" for issue in report.errors)


def test_lookup_fresh_only_filters_stale_facts() -> None:
    """fresh_only drops stale/inactive facts (AI-SPINE-V2 fail-closed primitive)."""
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="0.5", source="ledger", source_tier="claim_ledger", stale=True))
    # Default: the stale fact is still returned (report builder relies on this).
    assert registry.lookup("number", "0.5")
    assert registry.has("number", "0.5")
    # fresh_only: the stale fact no longer counts as support.
    assert registry.lookup("number", "0.5", fresh_only=True) == ()
    assert not registry.has("number", "0.5", fresh_only=True)


def test_stale_fact_fails_closed_in_strict_zone() -> None:
    """Negative control: a strict-zone number backed only by a stale fact errors."""
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="0.873", source="ledger", source_tier="claim_ledger", stale=True))
    text = "## Results\n\nThe held-out accuracy was 0.873 on the test set.\n"
    report = validate_text_against_registry(text, registry)
    assert any(issue.kind == "number" and issue.value == "0.873" for issue in report.errors)


def test_fresh_fact_supports_number_in_strict_zone() -> None:
    """Positive control: an active, non-stale fact still validates the number."""
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="0.873", source="ledger", source_tier="claim_ledger"))
    text = "## Results\n\nThe held-out accuracy was 0.873 on the test set.\n"
    report = validate_text_against_registry(text, registry)
    assert not any(issue.value == "0.873" for issue in report.errors)


def test_stale_fact_tolerated_in_lenient_zone() -> None:
    """Lenient zones stay tolerant of stale facts (no new error)."""
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="0.873", source="ledger", source_tier="claim_ledger", stale=True))
    text = "Some background prose mentioning 0.873 in passing.\n"
    report = validate_text_against_registry(text, registry)
    assert not any(issue.severity == "error" and issue.value == "0.873" for issue in report.errors)


def test_non_integer_decimals_never_collapse_to_integer_variants() -> None:
    assert "7" not in _number_variants("7.04")
    assert "7" not in _number_variants("7.004")
    assert "-7" not in _number_variants("-7.04")
    assert "2" not in _number_variants("1.99")
    assert "7" not in _number_variants("0.0704")
    assert "7%" not in _number_variants("0.0704")
    assert "7" not in _number_variants("0.07000001")
    # Integer values retain exact integer representation.
    assert "7" in _number_variants("7")
    assert "7" in _number_variants("7.0")
    # High-precision unit proportions retain exact percent precision.
    assert "99.9999999%" in _number_variants("0.999999999")


def test_fuzzy_lookup_never_crosses_fractional_and_integer_or_unapproved_occurrences() -> None:
    line_sha = hashlib.sha256(b"Total assets were $7.04 trillion.").hexdigest()
    other_sha = hashlib.sha256(b"Other line with 7.04 trillion.").hexdigest()
    occ = ClaimOccurrence(path="docs/manuscript/05f.md", line_sha256=line_sha, count=1)
    registry = VerifiedEvidenceRegistry(
        [
            EvidenceFact(
                kind="number",
                value="7.04",
                source="ledger",
                source_tier="claim_ledger",
                tolerance=0.25,
                occurrences=(occ,),
            ),
            EvidenceFact(
                kind="number",
                value="150",
                source="ledger",
                source_tier="claim_ledger",
                tolerance=0.5,
            ),
        ]
    )

    # Scoped fact registers only exact canonical value, no coarse divided/rounded variants.
    assert not registry.has("number", "0.0704")
    assert not registry.has("number", "7")
    # Fractional ledger value never matches bare integer, even within tolerance.
    assert registry.lookup("number", "7", manuscript_path="docs/manuscript/05f.md", line_sha256=line_sha) == ()
    # Integer ledger value never matches fractional token, even within tolerance.
    assert registry.lookup("number", "150.2") == ()
    # Occurrence-scoped fact does not match outside its declared line/path.
    assert registry.lookup("number", "7.04", manuscript_path="docs/manuscript/05f.md", line_sha256=other_sha) == ()
    assert registry.lookup("number", "7.04", manuscript_path="docs/manuscript/other.md", line_sha256=line_sha) == ()
    assert len(registry.lookup("number", "7.04", manuscript_path="docs/manuscript/05f.md", line_sha256=line_sha)) == 1


def test_scoped_claim_ledger_authorizes_verified_occurrence_and_rejects_copies_or_bare_integers(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    manuscript = project / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    verified_line = "The Federal Reserve H.4.1 report put total assets at $7.04 trillion in May 2020."
    verified_sha = hashlib.sha256(verified_line.strip().encode("utf-8")).hexdigest()
    (manuscript / "05f_contemporary_metal_resurgence.md").write_text(
        f"# Results\n{verified_line}\nUnscoped baseline was 42 units.\n",
        encoding="utf-8",
    )
    (manuscript / "historical_claim_ledger.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "fed-assets-may-2020",
                        "kind": "number",
                        "value": "7.04",
                        "source": "H.4.1 20 May 2020",
                        "artifact_path": "docs/manuscript/historical_claim_ledger.json",
                        "manuscript_occurrences": [
                            {
                                "path": "docs/manuscript/05f_contemporary_metal_resurgence.md",
                                "line_sha256": verified_sha,
                                "count": 1,
                            }
                        ],
                    },
                    {
                        "claim_id": "unscoped-metric",
                        "kind": "number",
                        "value": "42",
                        "source": "unscoped baseline",
                        "artifact_path": "docs/manuscript/historical_claim_ledger.json",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    registry = build_project_evidence_registry(project)

    # (a) $7.04 trillion claim bound to its verified occurrence passes.
    valid_text = f"# Results\n{verified_line}\nUnscoped baseline was 42 units.\n"
    valid_report = validate_text_against_registry(
        valid_text,
        registry,
        manuscript_path="docs/manuscript/05f_contemporary_metal_resurgence.md",
    )
    assert valid_report.errors == []

    # (b) Unrelated strict integer 7 is rejected.
    bare_seven_report = validate_text_against_registry(
        f"# Results\n{verified_line}\nThere were 7 distinct samples.\n",
        registry,
        manuscript_path="docs/manuscript/05f_contemporary_metal_resurgence.md",
    )
    assert [(issue.kind, issue.value, issue.line_number) for issue in bare_seven_report.errors] == [("number", "7", 3)]

    # (c1) Extra unapproved copy of 7.04 on another line is rejected.
    extra_line_report = validate_text_against_registry(
        f"# Results\n{verified_line}\nRepeated claim of 7.04 trillion without new provenance.\n",
        registry,
        manuscript_path="docs/manuscript/05f_contemporary_metal_resurgence.md",
    )
    assert [(issue.kind, issue.value, issue.line_number) for issue in extra_line_report.errors] == [
        ("number", "7.04", 3)
    ]

    # (c2) Exceeding declared count budget on the approved line is rejected.
    duplicate_on_line = f"{verified_line} (again 7.04)"
    duplicate_sha = hashlib.sha256(duplicate_on_line.strip().encode("utf-8")).hexdigest()
    (manuscript / "historical_claim_ledger.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "fed-assets-may-2020",
                        "kind": "number",
                        "value": "7.04",
                        "source": "H.4.1 20 May 2020",
                        "artifact_path": "docs/manuscript/historical_claim_ledger.json",
                        "manuscript_occurrences": [
                            {
                                "path": "docs/manuscript/05f_contemporary_metal_resurgence.md",
                                "line_sha256": duplicate_sha,
                                "count": 1,
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    budget_registry = build_project_evidence_registry(project)
    budget_report = validate_text_against_registry(
        f"# Results\n{duplicate_on_line}\n",
        budget_registry,
        manuscript_path="docs/manuscript/05f_contemporary_metal_resurgence.md",
    )
    assert [(issue.kind, issue.value, issue.line_number) for issue in budget_report.errors] == [("number", "7.04", 2)]

    # (c3) Same approved line in a different file is rejected when file path is supplied.
    wrong_file_report = validate_text_against_registry(
        f"# Results\n{verified_line}\n",
        registry,
        manuscript_path="docs/manuscript/06_discussion.md",
    )
    assert [(issue.kind, issue.value, issue.line_number) for issue in wrong_file_report.errors] == [
        ("number", "7.04", 2)
    ]

    # (d) Existing unscoped numeric bindings still pass across multiple lines and files.
    unscoped_report = validate_text_against_registry(
        "# Results\nFirst 42 units.\nSecond 42 units.\n",
        registry,
        manuscript_path="docs/manuscript/06_discussion.md",
    )
    assert unscoped_report.errors == []


def test_empty_manuscript_occurrences_fails_closed_and_cli_enforces_paths(tmp_path: Path) -> None:
    project = tmp_path / "project"
    manuscript = project / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    approved_line = "Assets reached $7.04 trillion in May 2020."
    approved_sha = hashlib.sha256(approved_line.strip().encode("utf-8")).hexdigest()
    (manuscript / "historical_claim_ledger.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "empty-occurrences",
                        "kind": "number",
                        "value": "91.5",
                        "manuscript_occurrences": [],
                    },
                    {
                        "claim_id": "fed-assets",
                        "kind": "number",
                        "value": "7.04",
                        "manuscript_occurrences": [
                            {
                                "path": "docs/manuscript/05f.md",
                                "line_sha256": approved_sha,
                                "count": 1,
                            }
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    (manuscript / "05f.md").write_text(f"# Results\n{approved_line}\n", encoding="utf-8")

    registry = build_project_evidence_registry(project)
    assert not registry.has("number", "91.5")

    args = argparse.Namespace(
        project_root=str(project),
        manuscript_dir=None,
        output_json=str(tmp_path / "report.json"),
        fail_on_issues=True,
    )
    with pytest.raises(SystemExit) as ok_exit:
        validate_evidence_command(args)
    assert ok_exit.value.code == 0

    # Putting an unapproved copy in another file must fail the CLI check.
    (manuscript / "06_other.md").write_text(f"# Results\n{approved_line}\n", encoding="utf-8")
    with pytest.raises(SystemExit) as fail_exit:
        validate_evidence_command(args)
    assert fail_exit.value.code == 1
    report_payload = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report_payload["unsupported_numbers"] == ["7.04"]


def test_scoped_number_requires_both_coordinates_and_excludes_unrelated_facts(tmp_path: Path) -> None:
    path = "manuscript/01_results.md"
    line = "Reported assets were $7.04 million."
    digest = hashlib.sha256(line.encode()).hexdigest()
    data = tmp_path / "data"
    data.mkdir()
    (data / "claim_ledger.yaml").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "claim_id": "assets",
                        "kind": "number",
                        "value": 7.04,
                        "manuscript_occurrences": [{"path": path, "line_sha256": digest, "count": 1}],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    registry = build_project_evidence_registry(tmp_path)
    assert all(fact.source_tier != "configuration" for fact in registry.facts("number"))
    registry.add(EvidenceFact("number", "7.04", "Unrelated compound result"))
    assert not registry.has("number", "7.04")
    assert not registry.has("number", "7.04", line_sha256=digest)
    assert not registry.has("number", "7.04", manuscript_path=path)
    assert registry.has("number", "7.04", manuscript_path=path, line_sha256=digest)
    assert validate_text_against_registry(line, registry, strict=True, manuscript_path=path).errors == []
    copy = "Another bank recorded $7.04 million."
    assert unsupported_number_tokens(validate_text_against_registry(copy, registry, strict=True)) == ["7.04"]
    for alias in ("7.04%", "7.04000001"):
        assert not VerifiedEvidenceRegistry(
            [EvidenceFact("number", "7.04", "Scoped ledger", occurrences=(ClaimOccurrence(path, digest),))]
        ).has("number", alias, manuscript_path=path, line_sha256=digest)


def test_numbered_formalisms_are_targets_and_not_bibliography(tmp_path: Path) -> None:
    manuscript = tmp_path / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "01.md").write_text(
        "---\nformalism_kinds:\n  assumption: Assumption\n---\n\n# Results\n",
        encoding="utf-8",
    )
    (manuscript / "02.md").write_text(
        "::: {.definition #def:law}\nA law.\n:::\n\n::: {#ass:finite .assumption}\nFinite.\n:::\n",
        encoding="utf-8",
    )
    registry = build_project_evidence_registry(tmp_path)
    assert registry.has("formalism", "def:law")
    assert not registry.has("citation", "def:law")
    report = validate_text_against_registry(
        "# Results\nBy [@ass:finite] and [@def:law] or [@def:typo].",
        registry,
        strict=True,
    )
    assert unsupported_citation_tokens(report) == ["def:typo"]


def test_typographic_minus_cannot_be_supported_by_positive_fact() -> None:
    registry = VerifiedEvidenceRegistry()
    registry.add(EvidenceFact(kind="number", value="23.75", source="observations"))
    registry.add(EvidenceFact(kind="number", value="-19.25", source="observations"))
    report = validate_text_against_registry(
        "# Results\nObserved contrasts were −23.75 and −19.25.", registry, strict=True
    )
    assert unsupported_number_tokens(report) == ["-23.75"]


def test_formalism_targets_follow_pandoc_block_boundaries(tmp_path: Path) -> None:
    manuscript = tmp_path / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "01.md").write_text(
        "<!--\n::: {.definition #def:ghost}\nBody\n:::\n-->\n\n> ::: {.definition #def:quoted}\n> Body\n> :::\n",
        encoding="utf-8",
    )
    registry = build_project_evidence_registry(tmp_path)
    assert registry.has("formalism", "def:quoted")
    assert not registry.has("formalism", "def:ghost")
