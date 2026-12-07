"""Tests for infrastructure/validation/output/pipeline.py.

Covers validate_pdfs, validate_manuscript_output_markdown, verify_outputs_exist,
generate_validation_report, and execute_validation_pipeline.
Follows No Mocks Policy — real files and monkeypatch for repo-root isolation only.
"""

from __future__ import annotations

import functools
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

from pypdf import PdfWriter
import pytest

from infrastructure.core.pipeline.artifacts import ArtifactManifest, ArtifactManifestEntry, compute_sha256
from infrastructure.project.linking import sync_private_project_links
import infrastructure.validation.output.pipeline as mod
from infrastructure.validation.output.pipeline import (
    generate_validation_report,
    validate_manuscript_output_markdown,
    validate_pdfs,
    verify_outputs_exist,
)
from infrastructure.validation.output.validator import validate_output_structure


def test_generated_markdown_diagnostics_exclude_undeclared_residue(tmp_path: Path) -> None:
    from infrastructure.validation.content.manuscript_config import GENERATED_ORDERING_MARKER

    project = tmp_path / "projects" / "active" / "generated"
    authored = project / "manuscript"
    authored.mkdir(parents=True)
    (authored / "intro.md").write_text("# Neutral template\n", encoding="utf-8")
    generated = project / "output" / "manuscript"
    generated.mkdir(parents=True)
    (generated / "config.yaml").write_text(
        f"{GENERATED_ORDERING_MARKER}\nfront_matter:\n  files:\n    - selected.md\n",
        encoding="utf-8",
    )
    selected = generated / "selected.md"
    selected.write_text("# Generated\n\n![Broken](missing-selected.png)\n", encoding="utf-8")
    (generated / "residue.md").write_text("# Stale\n\n![Broken](missing-residue.png)\n", encoding="utf-8")

    assert mod.validate_manuscript_output_markdown("generated", repo_root=tmp_path)
    diagnostics = (project / "output/reports/diagnostics.json").read_text(encoding="utf-8")
    assert "missing-selected.png" in diagnostics
    assert "missing-residue.png" not in diagnostics

    selected.write_text("# Generated\n\nClean consumed content.\n", encoding="utf-8")
    assert mod.validate_manuscript_output_markdown("generated", repo_root=tmp_path)
    assert not (project / "output/reports/diagnostics.json").exists()


def test_generated_figure_references_reject_selected_but_not_residue(tmp_path: Path) -> None:
    from infrastructure.validation.content.manuscript_config import GENERATED_ORDERING_MARKER
    from infrastructure.validation.content.figure_validator import validate_figure_registry
    from infrastructure.validation.rendered_snapshot import declared_generated_manuscript_inputs

    generated = tmp_path / "output/manuscript"
    generated.mkdir(parents=True)
    (generated / "config.yaml").write_text(
        f"{GENERATED_ORDERING_MARKER}\nfront_matter:\n  files:\n    - selected.md\n",
        encoding="utf-8",
    )
    selected = generated / "selected.md"
    selected.write_text("# Generated\n\nSee @fig:selected.\n", encoding="utf-8")
    (generated / "residue.md").write_text("# Residue\n\nSee @fig:residue.\n", encoding="utf-8")
    registry = tmp_path / "output/figures/figure_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text("{}", encoding="utf-8")
    roster = declared_generated_manuscript_inputs(tmp_path)
    passed, issues = validate_figure_registry(registry, generated, manuscript_files=roster)
    assert not passed
    assert any("fig:selected" in issue for issue in issues)

    selected.write_text("# Generated\n\nNo figures.\n", encoding="utf-8")
    assert validate_figure_registry(registry, generated, manuscript_files=roster) == (True, [])


def test_generated_missing_declared_input_cannot_pass_neutral_markdown(tmp_path: Path) -> None:
    from infrastructure.validation.content.manuscript_config import GENERATED_ORDERING_MARKER

    project = tmp_path / "projects/active/generated"
    authored = project / "manuscript"
    authored.mkdir(parents=True)
    (authored / "intro.md").write_text("# Neutral template\n", encoding="utf-8")
    generated = project / "output/manuscript"
    generated.mkdir(parents=True)
    (generated / "residue.md").write_text("# Stale output\n", encoding="utf-8")
    (generated / "config.yaml").write_text(
        f"{GENERATED_ORDERING_MARKER}\nfront_matter:\n  files:\n    - missing.md\n",
        encoding="utf-8",
    )
    assert not mod.validate_manuscript_output_markdown("generated", repo_root=tmp_path)


@pytest.mark.parametrize("filename", ("chapter.md", "README.md", "AGENTS.md", "preamble.md"))
def test_generated_deep_markdown_uses_consumed_root_context(tmp_path: Path, filename: str) -> None:
    project = tmp_path / "projects/active/generated"
    (project / "manuscript").mkdir(parents=True)
    manuscript = project / "output/manuscript"
    deep = manuscript / "volume/part/chapters"
    deep.mkdir(parents=True)
    (manuscript / "anchor.md").write_text("# Unconsumed selection anchor\n", encoding="utf-8")
    (manuscript / "config.yaml").write_text(
        f"# Generated manuscript ordering\nunits:\n  - directory: volume/part/chapters\n    chapters: [{filename}]\n",
        encoding="utf-8",
    )
    (manuscript / "references.bib").write_text("@misc{approved_reference,title={Approved}}\n", encoding="utf-8")
    (deep / filename).write_text(
        "# Consumed chapter\n\nUse [@approved_reference] and [@missing_reference].\n\n"
        "Mean |signal| needs math delimiters.\n\n![Plot](plot.svg)\n",
        encoding="utf-8",
    )
    figures = project / "output/figures"
    figures.mkdir()
    (figures / "plot.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"><rect width="1" height="1"/></svg>\n',
        encoding="utf-8",
    )

    assert mod.validate_manuscript_output_markdown("generated", repo_root=tmp_path)
    report = project / "output/reports/diagnostics.json"
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert {event["code"] for event in payload["events"]} == {
        "BIBTEX.UNDEFINED_KEY",
        "MARKDOWN.PANDOC_BARE_PIPE",
    }
    diagnostics = report.read_text(encoding="utf-8")
    assert "@missing_reference" in diagnostics
    assert "@approved_reference" not in diagnostics


@functools.lru_cache(maxsize=1)
def _minimal_structural_pdf() -> bytes:
    buf = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(buf)
    return buf.getvalue()


def test_validation_stage_resolves_project_beside_entrypoint_with_independent_sdk(tmp_path: Path) -> None:
    """A separately located SDK must validate the actual script's project tree."""
    source = Path(__file__).resolve().parents[3]
    repo = tmp_path / "current-source"
    stage = repo / "scripts/pipeline/stage_04_validate.py"
    stage.parent.mkdir(parents=True)
    shutil.copy2(source / "scripts/pipeline/stage_04_validate.py", stage)
    shutil.copy2(source / "scripts/__init__.py", repo / "scripts/__init__.py")
    project = repo / "projects/templates/template_test"
    manuscript = project / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "01_intro.md").write_text("# Introduction\n\nCurrent project.\n", encoding="utf-8")
    (project / "output").mkdir()
    workflow = repo / ".github/workflows/ci.yml"
    schema = repo / "infrastructure/config/secure_config.yaml"
    for evidence in (workflow, schema):
        evidence.parent.mkdir(parents=True)
        shutil.copy2(source / evidence.relative_to(repo), evidence)
    ledger = project / "data/claim_ledger.json"
    ledger.parent.mkdir()
    ledger.write_text(
        json.dumps(
            {
                "claims": [
                    {"id": "workflow", "value": 1, "artifact_path": ".github/workflows/ci.yml"},
                    {
                        "id": "schema",
                        "value": 2,
                        "artifact_path": "../../../infrastructure/config/secure_config.yaml",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    code = f"""
import runpy, sys
from pathlib import Path
sys.path.insert(0, {str(source)!r})
import infrastructure.validation.output.pipeline
assert not Path(infrastructure.validation.output.pipeline.__file__).is_relative_to({str(repo)!r})
sys.argv = [{str(stage)!r}, '--project', 'templates/template_test']
runpy.run_path({str(stage)!r}, run_name='__main__')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False
    )
    assert result.returncode == 1, result.stdout + result.stderr
    report = project / "output/reports/validation_report.json"
    assert report.is_file(), result.stdout + result.stderr
    assert "VALIDATION SUMMARY" in result.stdout + result.stderr
    assert json.loads(report.read_text(encoding="utf-8"))["checks"]["Evidence registry"] is True

    workflow.unlink()
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False
    )
    assert result.returncode == 1, result.stdout + result.stderr
    validation = json.loads(report.read_text(encoding="utf-8"))
    assert validation["checks"]["Evidence registry"] is False
    assert validation["output_statistics"]["evidence_issues"] == [
        "missing evidence source path: .github/workflows/ci.yml"
    ]


class TestValidatePdfs:
    """Test validate_pdfs() with real file structures."""

    def test_returns_false_for_missing_pdf_dir(self) -> None:
        result = validate_pdfs("_nonexistent_project_xyz_abc")
        assert result is False

    def test_valid_pdfs(self, tmp_path, monkeypatch):
        pdf_dir = tmp_path / "projects" / "active" / "test" / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "section1.pdf").write_bytes(_minimal_structural_pdf())
        (pdf_dir / "section2.pdf").write_bytes(_minimal_structural_pdf())

        assert mod.validate_pdfs("test", repo_root=tmp_path) is True

    def test_valid_pdfs_resolves_wip_project(self, tmp_path, monkeypatch):
        pdf_dir = tmp_path / "projects" / "working" / "draft" / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "draft_combined.pdf").write_bytes(_minimal_structural_pdf())

        assert mod.validate_pdfs("draft", repo_root=tmp_path) is True

    def test_no_pdf_directory(self, tmp_path, monkeypatch):
        assert mod.validate_pdfs("test", repo_root=tmp_path) is False

    def test_empty_pdf_directory(self, tmp_path, monkeypatch):
        pdf_dir = tmp_path / "projects" / "active" / "test" / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        assert mod.validate_pdfs("test", repo_root=tmp_path) is False

    def test_empty_pdf_file(self, tmp_path, monkeypatch):
        pdf_dir = tmp_path / "projects" / "active" / "test" / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "empty.pdf").write_bytes(b"")
        assert mod.validate_pdfs("test", repo_root=tmp_path) is False

    def test_mixed_valid_and_empty(self, tmp_path, monkeypatch):
        pdf_dir = tmp_path / "projects" / "active" / "test" / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "valid.pdf").write_bytes(_minimal_structural_pdf())
        (pdf_dir / "empty.pdf").write_bytes(b"")
        assert mod.validate_pdfs("test", repo_root=tmp_path) is False


class TestValidateTransmissionBookends:
    """Test transmission bookend PDF lookup."""

    def test_qualified_project_uses_basename_combined_pdf(self, tmp_path, monkeypatch) -> None:
        project_dir = tmp_path / "projects" / "templates" / "demo"
        config_path = project_dir / "manuscript" / "config.yaml"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(
            "publication:\n  transmission_bookends:\n    enabled: true\n",
            encoding="utf-8",
        )

        pdf_path = project_dir / "output" / "pdf" / "demo_combined.pdf"
        pdf_path.parent.mkdir(parents=True)
        pdf_path.write_bytes(_minimal_structural_pdf())

        checked_paths = []

        def fake_page_check(path):
            checked_paths.append(path)
            return True

        assert (
            mod.validate_transmission_bookends("templates/demo", repo_root=tmp_path, page_validator=fake_page_check)
            is True
        )
        assert checked_paths == [pdf_path]

    def test_docs_manuscript_config_enables_bookend_validation(self, tmp_path, monkeypatch) -> None:
        project_dir = tmp_path / "projects" / "ongoing" / "demo"
        manuscript_dir = project_dir / "docs" / "manuscript"
        manuscript_dir.mkdir(parents=True)
        (manuscript_dir / "01_intro.md").write_text("# Intro\n", encoding="utf-8")
        (manuscript_dir / "config.yaml").write_text(
            "publication:\n  transmission_bookends:\n    enabled: true\n",
            encoding="utf-8",
        )

        pdf_path = project_dir / "output" / "pdf" / "demo_combined.pdf"
        pdf_path.parent.mkdir(parents=True)
        pdf_path.write_bytes(_minimal_structural_pdf())

        checked_paths = []

        def record_page_check(path):
            checked_paths.append(path)
            return True

        assert (
            mod.validate_transmission_bookends("ongoing/demo", repo_root=tmp_path, page_validator=record_page_check)
            is True
        )
        assert checked_paths == [pdf_path]


class TestValidateMarkdown:
    """Test validate_manuscript_output_markdown()."""

    def test_returns_true_for_missing_manuscript_dir(self) -> None:
        assert validate_manuscript_output_markdown("_nonexistent_project_xyz_abc") is True

    def test_no_manuscript_dir(self, tmp_path, monkeypatch):
        assert mod.validate_manuscript_output_markdown("test", repo_root=tmp_path) is True

    def test_empty_manuscript_dir(self, tmp_path, monkeypatch):
        ms_dir = tmp_path / "projects" / "active" / "test" / "manuscript"
        ms_dir.mkdir(parents=True)
        assert mod.validate_manuscript_output_markdown("test", repo_root=tmp_path) is True

    def test_with_markdown_files(self, tmp_path, monkeypatch):
        ms_dir = tmp_path / "projects" / "active" / "test" / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Introduction\n\nHello world.")
        (ms_dir / "02_methods.md").write_text("# Methods\n\nWe did things.")
        (tmp_path / "projects" / "active" / "test" / "output").mkdir(parents=True)
        assert mod.validate_manuscript_output_markdown("test", repo_root=tmp_path) is True

    def test_markdown_resolves_wip_project(self, tmp_path, monkeypatch):
        project = tmp_path / "projects" / "working" / "draft"
        ms_dir = project / "manuscript"
        ms_dir.mkdir(parents=True)
        (project / "output").mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Introduction\n\nHello world.")
        assert mod.validate_manuscript_output_markdown("draft", repo_root=tmp_path) is True

    def test_clean_markdown_clears_stale_diagnostics(self, tmp_path, monkeypatch):
        project = tmp_path / "projects" / "active" / "test"
        ms_dir = project / "manuscript"
        report_dir = project / "output" / "reports"
        ms_dir.mkdir(parents=True)
        report_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Introduction\n\nHello world.")
        stale = report_dir / "diagnostics.json"
        stale.write_text(
            '{"project_name":"test","total_events":1,"errors":0,"warnings":1,"events":[]}',
            encoding="utf-8",
        )
        assert mod.validate_manuscript_output_markdown("test", repo_root=tmp_path) is True
        assert not stale.exists()


class TestVerifyOutputsExist:
    """Test verify_outputs_exist()."""

    def test_returns_tuple_for_nonexistent_project(self) -> None:
        result = verify_outputs_exist("_nonexistent_project_xyz_abc", enabled_formats=("pdf", "html", "slides"))
        assert isinstance(result, tuple)
        assert len(result) == 2
        valid, details = result
        assert isinstance(valid, bool)
        assert isinstance(details, dict)
        assert valid is False

    def test_valid_structure(self, tmp_path, monkeypatch):
        output_dir = tmp_path / "projects" / "active" / "test" / "output"
        (output_dir / "pdf").mkdir(parents=True)
        (output_dir / "pdf" / "paper.pdf").write_bytes(b"%PDF content")

        structure_valid, details = mod.verify_outputs_exist(
            "test", repo_root=tmp_path, enabled_formats=("pdf", "html", "slides")
        )
        assert isinstance(structure_valid, bool)
        assert "structure" in details

    def test_empty_output(self, tmp_path, monkeypatch):
        output_dir = tmp_path / "projects" / "active" / "test" / "output"
        output_dir.mkdir(parents=True)
        structure_valid, details = mod.verify_outputs_exist(
            "test", repo_root=tmp_path, enabled_formats=("pdf", "html", "slides")
        )
        assert isinstance(structure_valid, bool)

    def test_verify_outputs_resolves_wip_project(self, tmp_path, monkeypatch):
        output_dir = tmp_path / "projects" / "working" / "draft" / "output"
        pdf_dir = output_dir / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "draft_combined.pdf").write_bytes(_minimal_structural_pdf())

        structure_valid, details = mod.verify_outputs_exist(
            "draft", repo_root=tmp_path, enabled_formats=("pdf", "html", "slides")
        )
        assert isinstance(structure_valid, bool)
        assert details["structure"]["directory_structure"]["combined_pdf"]["exists"] is True

    @pytest.mark.parametrize(
        ("pdf_names", "expected_valid"),
        [
            pytest.param(("reader",), True, id="registered-only"),
            pytest.param(("physical",), False, id="physical-only"),
            pytest.param(("reader", "physical"), True, id="coexisting"),
        ],
    )
    def test_verify_outputs_uses_registered_basename(
        self, tmp_path: Path, pdf_names: tuple[str, ...], expected_valid: bool
    ) -> None:
        repo_root = tmp_path / "template"
        private_root = tmp_path / "sidecar"
        project = private_root / "working" / "physical"
        manuscript_dir = project / "manuscript"
        manuscript_dir.mkdir(parents=True)
        (manuscript_dir / "01_intro.md").write_text("# Introduction\n", encoding="utf-8")
        (private_root / "archive").mkdir()
        (project.parent / "reader").symlink_to(project, target_is_directory=True)
        sync_private_project_links(repo_root, private_root)
        registered = repo_root / "projects/working/reader"
        assert registered.is_symlink() and registered.resolve() == project

        output_dir = project / "output"
        pdf_dir = output_dir / "pdf"
        pdf_dir.mkdir(parents=True)
        for name in pdf_names:
            (pdf_dir / f"{name}_combined.pdf").write_bytes(_minimal_structural_pdf())

        valid, details = verify_outputs_exist("working/reader", repo_root=repo_root, enabled_formats=("pdf",))

        assert valid is expected_valid
        assert details["structure"]["missing_files"] == ([] if expected_valid else ["reader_combined.pdf"])
        assert details["directories"]["pdf"]["file_count"] == len(pdf_names)
        assert validate_output_structure(output_dir, enabled_formats=("pdf",))["valid"] is ("physical" in pdf_names)


def test_validate_project_design_includes_autoresearch_when_configured(tmp_path, monkeypatch):
    project = tmp_path / "projects" / "active" / "demo"
    (project / "output" / "reports").mkdir(parents=True)
    (project / "autoresearch.yaml").write_text(
        "strict: true\nquality_checks: [unknown_check]\n",
        encoding="utf-8",
    )
    pipeline_dir = tmp_path / "infrastructure" / "core" / "pipeline"
    pipeline_dir.mkdir(parents=True)
    (pipeline_dir / "pipeline.yaml").write_text(
        """
stages:
  - name: Output Validation
    key: output_validation
    script: scripts/pipeline/stage_04_validate.py
    contract:
      output_artifacts: ["projects/{project}/output/reports/"]
      definition_of_done: "Report written."
      failure_code: "OUTPUT_VALIDATION_FAILED"
""",
        encoding="utf-8",
    )

    result, issues = mod.validate_project_design(project, repo_root=tmp_path)

    assert result is False
    assert any("AUTORESEARCH.QUALITY_CHECK_UNKNOWN" in issue for issue in issues)
    readiness_path = project / "output" / "reports" / "autoresearch_readiness.json"
    payload = json.loads(readiness_path.read_text(encoding="utf-8"))
    plan = payload["plan"]
    assert plan["repo_root"] == "."
    assert plan["project_root"] == "projects/active/demo"
    assert plan["config"]["source_path"] == "projects/active/demo/autoresearch.yaml"
    assert payload["issues"][0]["source_path"] == "projects/active/demo/autoresearch.yaml"


class TestGenerateValidationReport:
    """Test generate_validation_report()."""

    def test_generates_report_with_all_passing(self) -> None:
        check_results = [
            ("pdf_validation", True),
            ("markdown_validation", True),
            ("output_exists", True),
        ]
        report = generate_validation_report(
            check_results=check_results,
            figure_issues=[],
            output_statistics={"total_files": 5},
            project_name="_test_project",
        )
        assert report["summary"]["total_checks"] == 3
        assert report["summary"]["passed"] == 3
        assert report["summary"]["failed"] == 0
        assert report["summary"]["all_passed"] is True

    def test_empty_check_results(self) -> None:
        report = generate_validation_report(
            check_results=[],
            figure_issues=[],
            output_statistics={},
            project_name="_test_project",
        )
        assert report["summary"]["total_checks"] == 0
        assert report["summary"]["all_passed"] is True

    def test_all_passed(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        checks = [
            ("PDF validation", True),
            ("Markdown validation", True),
            ("Output structure", True),
        ]
        result = generate_validation_report(checks, [], {}, project_name="test", repo_root=tmp_path)
        assert result["summary"]["all_passed"] is True
        assert result["summary"]["passed"] == 3
        assert result["summary"]["failed"] == 0
        assert result["recommendations"] == []

    def test_pdf_failed(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        checks = [("PDF validation", False), ("Markdown validation", True)]
        result = generate_validation_report(checks, [], {}, project_name="test", repo_root=tmp_path)
        assert result["summary"]["failed"] == 1
        recs = result["recommendations"]
        assert any(r["priority"] == "high" and "PDF" in r["issue"] for r in recs)

    def test_markdown_failed(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        result = generate_validation_report(
            [("Markdown validation", False)], [], {}, project_name="test", repo_root=tmp_path
        )
        recs = result["recommendations"]
        assert any(r["priority"] == "medium" for r in recs)

    def test_output_structure_failed(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        result = generate_validation_report(
            [("Output structure", False)], [], {}, project_name="test", repo_root=tmp_path
        )
        recs = result["recommendations"]
        assert any(r["priority"] == "high" and "Missing" in r["issue"] for r in recs)

    def test_figure_issues(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        figure_issues = ["Missing figure: fig1.png", "Unregistered: fig2.png"]
        result = generate_validation_report(
            [("PDF validation", True)], figure_issues, {}, project_name="test", repo_root=tmp_path
        )
        assert result["summary"]["figure_issues_count"] == 2
        recs = result["recommendations"]
        assert any("figure" in r["issue"].lower() for r in recs)

    def test_with_output_statistics(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        stats = {"pdf": {"files": 3, "size_mb": 1.5}}
        result = generate_validation_report(
            [("PDF validation", True)], [], stats, project_name="test", repo_root=tmp_path
        )
        assert result["output_statistics"]["pdf"]["files"] == 3

    def test_report_contains_checks_dict(self) -> None:
        report = generate_validation_report(
            check_results=[("my_check", True)],
            figure_issues=[],
            output_statistics={},
            project_name="_test_project",
        )
        assert report["checks"]["my_check"] is True

    def test_report_contains_figure_issues(self) -> None:
        issues = ["fig1.png missing", "fig2.png wrong size"]
        report = generate_validation_report(
            check_results=[],
            figure_issues=issues,
            output_statistics={},
            project_name="_test_project",
        )
        assert report["figure_issues"] == issues

    def test_fallback_json_save(self, tmp_path, monkeypatch):
        out_dir = tmp_path / "projects" / "active" / "test" / "output" / "reports"
        out_dir.mkdir(parents=True)
        result = generate_validation_report([("PDF validation", True)], [], {}, project_name="test", repo_root=tmp_path)
        assert "timestamp" in result
        assert "checks" in result
        assert "summary" in result


class TestExecuteValidationPipeline:
    """Test execute_validation_pipeline()."""

    def test_no_pdfs_no_manuscript(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "projects" / "active" / "test"
        (project_dir / "output").mkdir(parents=True)
        result = mod.execute_validation_pipeline("test", repo_root=tmp_path)
        assert isinstance(result, int)

    def test_summary_logs_the_persisted_report_timestamp(self, tmp_path, caplog):
        project_dir = tmp_path / "projects" / "active" / "test"
        (project_dir / "output").mkdir(parents=True)
        expected_timestamp = "1970-01-01T00:00:00Z"

        def write_report(*args, **kwargs):
            return {"timestamp": expected_timestamp}

        with caplog.at_level("INFO"):
            mod.execute_validation_pipeline(
                "test",
                repo_root=tmp_path,
                report_writer=write_report,
            )

        assert f"Timestamp: {expected_timestamp}" in caplog.text

    def test_with_valid_pdfs(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "projects" / "active" / "test"
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "paper.pdf").write_bytes(b"%PDF-1.4 content")
        ms_dir = project_dir / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Intro\n\nContent.")
        assert isinstance(mod.execute_validation_pipeline("test", repo_root=tmp_path), int)

    def test_with_figure_registry(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "projects" / "active" / "test"
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "paper.pdf").write_bytes(b"%PDF content")
        fig_dir = project_dir / "output" / "figures"
        fig_dir.mkdir(parents=True)
        (fig_dir / "figure_registry.json").write_text(json.dumps({"figures": []}))
        ms_dir = project_dir / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Intro\n\nContent.")
        assert isinstance(mod.execute_validation_pipeline("test", repo_root=tmp_path), int)

    def test_docs_manuscript_figure_references_reach_registry_validation(self, tmp_path, monkeypatch):
        """Stage 04 must not pass a docs-only manuscript as if it had no figures."""
        project_dir = tmp_path / "projects" / "active" / "test"
        manuscript_dir = project_dir / "docs" / "manuscript"
        manuscript_dir.mkdir(parents=True)
        (manuscript_dir / "01_intro.md").write_text(
            "# Intro\n\nSee @fig:docs-only for the result.\n",
            encoding="utf-8",
        )
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "test_combined.pdf").write_bytes(_minimal_structural_pdf())

        captured: dict[str, object] = {}
        real_generate_report = mod.generate_validation_report

        def record_report(results, figure_issues, output_statistics, project, *args, **kwargs):
            captured["results"] = list(results)
            captured["figure_issues"] = list(figure_issues)
            return real_generate_report(results, figure_issues, output_statistics, project, *args, **kwargs)

        assert mod.execute_validation_pipeline("test", repo_root=tmp_path, report_writer=record_report) == 1

        assert ("Figure registry", False) in captured["results"]
        assert captured["figure_issues"] == ["Figure registry not found but 1 figure reference(s) found in manuscript"]

    def test_with_output_subdirs(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "projects" / "active" / "test"
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True)
        (pdf_dir / "paper.pdf").write_bytes(b"%PDF content")
        fig_dir = project_dir / "output" / "figures"
        fig_dir.mkdir(parents=True)
        (fig_dir / "fig1.png").write_bytes(b"\x89PNG data")
        data_dir = project_dir / "output" / "data"
        data_dir.mkdir(parents=True)
        (data_dir / "results.csv").write_text("a,b\n1,2")
        ms_dir = project_dir / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("# Intro\n\nContent.")
        assert isinstance(mod.execute_validation_pipeline("test", repo_root=tmp_path), int)

    def test_prefers_current_project_manifest_over_stale_stage_snapshots(self, tmp_path):
        project_dir = tmp_path / "projects" / "active" / "test"
        artifact = project_dir / "output" / "data" / "result.json"
        artifact.parent.mkdir(parents=True)
        artifact.write_text('{"ok": true}\n')
        manifest_path = project_dir / "output" / "reports" / "artifact_manifest.json"
        manifest_path.parent.mkdir(parents=True)
        manifest = ArtifactManifest(
            entries=(
                ArtifactManifestEntry(
                    path="output/data/result.json",
                    size_bytes=artifact.stat().st_size,
                    sha256=compute_sha256(artifact),
                    stage_num=1,
                    stage_name="project contract",
                    contract_match=True,
                ),
            )
        )
        manifest_path.write_text(json.dumps(manifest.to_dict(), indent=2), encoding="utf-8")
        stale_stage = project_dir / "output" / ".pipeline" / "artifacts" / "stage-99-stale.json"
        stale_stage.parent.mkdir(parents=True)
        stale_stage.write_text(
            json.dumps(
                {
                    "entries": [
                        {
                            "path": "output/data/result.json",
                            "size_bytes": artifact.stat().st_size,
                            "sha256": "0" * 64,
                            "stage_num": 99,
                            "stage_name": "stale snapshot",
                            "contract_match": True,
                        }
                    ],
                    "issues": [],
                }
            ),
            encoding="utf-8",
        )

        selected = mod._current_project_manifest_if_valid(project_dir / "output", project_dir)

        assert selected is not None
        assert selected.entries[0].stage_name == "project contract"

    def test_stage4_report_payload_is_invariant_to_ignored_runtime_state(self, tmp_path):
        """Rerunning Stage 4 must not bind local build residue into evidence."""
        project_dir = tmp_path / "projects" / "active" / "test"
        output_dir = project_dir / "output"
        stable_files = {
            "pdf/test_combined.pdf": _minimal_structural_pdf() + b"x" * 120_000,
            "web/index.html": b"<html></html>\n",
            "figures/trace.png": b"pixels",
            "data/result.json": b"{}\n",
            "reports/quality.json": b"{}\n",
            "manuscript/01_intro.md": b"# Injected intro\n",
            "submission.tar.gz": b"archive",
        }
        for relative, payload in stable_files.items():
            path = output_dir / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        manuscript = project_dir / "manuscript"
        manuscript.mkdir(parents=True)
        (manuscript / "01_intro.md").write_text("# Intro\n\nContent.\n", encoding="utf-8")
        (manuscript / "config.yaml").write_text(
            "render:\n  formats:\n    pdf: true\n    html: false\n    slides: false\n",
            encoding="utf-8",
        )

        subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
        (tmp_path / ".gitignore").write_text(
            "projects/active/test/output/pdf/*.bbl\nprojects/active/test/output/data/*.scratch\n",
            encoding="utf-8",
        )
        report_payloads: list[str] = []

        def capture_report(results, figure_issues, output_statistics, project, *args, **kwargs):
            report_payloads.append(
                json.dumps(
                    {
                        "checks": results,
                        "figure_issues": figure_issues,
                        "output_statistics": output_statistics,
                        "project": project,
                    },
                    sort_keys=True,
                )
            )
            return {"timestamp": "1970-01-01T00:00:00Z"}

        mod.execute_validation_pipeline("test", repo_root=tmp_path, report_writer=capture_report)

        ignored_files = {
            "pdf/test_combined.aux": b"aux",
            "pdf/test_combined.bbl": b"bibliography",
            "data/cache.scratch": b"cache",
            "reports/.history/telemetry.json": b"{}\n",
            "reports/snapshots/stage.json": b"{}\n",
            "logs/pipeline.log": b"log\n",
            "figures/.trace.png": b"partial",
        }
        for relative, payload in ignored_files.items():
            path = output_dir / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        for relative in ("slides", "simulations", "llm"):
            (output_dir / relative).mkdir(parents=True, exist_ok=True)

        mod.execute_validation_pipeline("test", repo_root=tmp_path, report_writer=capture_report)

        assert report_payloads[1] == report_payloads[0]
        payload = json.loads(report_payloads[1])
        statistics = payload["output_statistics"]
        assert statistics["inventory_mode"] == "stable-local-output-v1"
        assert statistics["pdf"]["files"] == 1
        assert statistics["detailed_validation"]["directories"]["logs"]["exists"] is False
        stable = statistics["stable_inventory"]
        assert stable["total_files"] == len(stable_files)
        assert sum(category["files"] for category in stable["categories"].values()) == len(stable_files)
        assert stable["categories"]["manuscript"]["files"] == 1
        assert stable["categories"]["root"]["files"] == 1

        (output_dir / "data" / "new-public-result.json").write_text("{}\n", encoding="utf-8")
        mod.execute_validation_pipeline("test", repo_root=tmp_path, report_writer=capture_report)
        assert report_payloads[2] != report_payloads[1]


class TestProseQualityGate:
    """PROSE-GATE-WIRE-1: opt-in, report-only AI-writing prose gate."""

    def _scaffold(self, tmp_path, *, enabled: bool | None, prose: str):
        project_dir = tmp_path / "projects" / "active" / "test"
        (project_dir / "output").mkdir(parents=True)
        ms_dir = project_dir / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text(prose, encoding="utf-8")
        if enabled is not None:
            (ms_dir / "config.yaml").write_text(
                "paper:\n  title: Test\n"
                "render:\n  formats:\n    pdf: true\n    html: false\n    slides: false\n"
                "validation:\n  prose_quality:\n    enabled: " + ("true" if enabled else "false") + "\n",
                encoding="utf-8",
            )
        return project_dir

    def test_disabled_by_default_when_no_config(self, tmp_path, monkeypatch):
        self._scaffold(tmp_path, enabled=None, prose="# Intro\n\nShort prose here.")
        assert mod._prose_quality_enabled("test", repo_root=tmp_path) is False

    def test_enabled_via_config(self, tmp_path, monkeypatch):
        self._scaffold(tmp_path, enabled=True, prose="# Intro\n\nShort prose here.")
        assert mod._prose_quality_enabled("test", repo_root=tmp_path) is True

    def test_enabled_via_docs_manuscript_config(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "projects" / "active" / "test"
        manuscript_dir = project_dir / "docs" / "manuscript"
        (project_dir / "output").mkdir(parents=True)
        manuscript_dir.mkdir(parents=True)
        (manuscript_dir / "01_intro.md").write_text("# Intro\n\nShort prose.\n", encoding="utf-8")
        (manuscript_dir / "config.yaml").write_text(
            "validation:\n  prose_quality:\n    enabled: true\n",
            encoding="utf-8",
        )

        assert mod._prose_quality_enabled("test", repo_root=tmp_path) is True

    def test_explicit_false_config_stays_disabled(self, tmp_path, monkeypatch):
        self._scaffold(tmp_path, enabled=False, prose="# Intro\n\nShort prose here.")
        assert mod._prose_quality_enabled("test", repo_root=tmp_path) is False

    def test_validate_prose_quality_is_report_only(self, tmp_path, monkeypatch):
        ai_prose = (
            "It is worth noting that we delve into a rich tapestry of behaviors. "
            "Moreover, this plays a crucial role in the realm of complexity. "
            "Furthermore, navigating the landscape underscores the importance of synergy. "
            "Additionally, it is important to note the multifaceted nature of the framework."
        )
        self._scaffold(tmp_path, enabled=True, prose=ai_prose)
        # Report-only: flagged prose still returns True (never fails the pipeline).
        assert mod.validate_prose_quality("test", repo_root=tmp_path) is True

    def test_validate_prose_quality_missing_manuscript_returns_true(self, tmp_path, monkeypatch):
        (tmp_path / "projects" / "active" / "test" / "output").mkdir(parents=True)
        assert mod.validate_prose_quality("test", repo_root=tmp_path) is True

    def _run_capturing_check_results(self, tmp_path, project_name="test"):
        """Run the pipeline, capturing the (name, result) list fed to the report."""
        captured: dict[str, object] = {}
        real = mod.generate_validation_report

        def _rec(results, figure_issues, output_statistics, project, *a, **k):
            captured["results"] = list(results)
            return real(results, figure_issues, output_statistics, project, *a, **k)

        rc = mod.execute_validation_pipeline(project_name, repo_root=tmp_path, report_writer=_rec)
        return rc, captured["results"]

    def test_disabled_run_check_results_identical_to_default(self, tmp_path, monkeypatch):
        """No-config and enabled:false runs must produce identical checks.

        Proves the byte-identity claim at the level that determines report bytes:
        the disabled gate adds nothing to the results list.
        """
        project_dir = self._scaffold(tmp_path, enabled=None, prose="# Intro\n\nShort human prose.")
        (project_dir / "output" / "pdf").mkdir(parents=True, exist_ok=True)
        (project_dir / "output" / "pdf" / "p.pdf").write_bytes(_minimal_structural_pdf())

        rc_default, default = self._run_capturing_check_results(tmp_path)

        # Now add an explicit disabled toggle; results must be unchanged.
        (project_dir / "manuscript" / "config.yaml").write_text(
            "paper:\n  title: Test\nvalidation:\n  prose_quality:\n    enabled: false\n", encoding="utf-8"
        )
        rc_disabled, disabled = self._run_capturing_check_results(tmp_path)

        assert rc_default == rc_disabled
        assert default == disabled
        assert "Prose quality" not in [n for n, _ in default]

    def test_enabled_run_with_flagged_prose_still_exits_zero(self, tmp_path, monkeypatch):
        """Report-only contract: an enabled run over AI-flagged prose returns 0."""
        ai_prose = (
            "It is worth noting that we delve into a rich tapestry. Moreover, this plays a crucial "
            "role in the realm of complexity. Furthermore, navigating the landscape underscores the "
            "importance of synergy. Additionally, it is important to note the multifaceted framework."
        )
        project_dir = self._scaffold(tmp_path, enabled=True, prose=ai_prose)
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        (pdf_dir / "test_combined.pdf").write_bytes(_minimal_structural_pdf())

        rc, results = self._run_capturing_check_results(tmp_path)
        assert rc == 0
        assert ("Prose quality", True) in results

    def test_enabled_run_survives_undecodable_manuscript(self, tmp_path, monkeypatch):
        """A manuscript file that can't be decoded must not crash the report-only gate."""
        project_dir = self._scaffold(tmp_path, enabled=True, prose="# ok\n\nfine.")
        # Add a second .md with invalid UTF-8 bytes -> UnicodeDecodeError path.
        (project_dir / "manuscript" / "bad.md").write_bytes(b"\xff\xfe not utf-8 \x80\x81")
        pdf_dir = project_dir / "output" / "pdf"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        (pdf_dir / "test_combined.pdf").write_bytes(_minimal_structural_pdf())

        assert mod.validate_prose_quality("test", repo_root=tmp_path) is True
        rc, _ = self._run_capturing_check_results(tmp_path)
        assert rc == 0

    def test_pipeline_invokes_prose_check_only_when_enabled(self, tmp_path, monkeypatch):
        calls: list[str] = []

        def _recorder(project_name: str = "project") -> bool:
            calls.append(project_name)
            return mod.validate_prose_quality(project_name, repo_root=tmp_path)

        # Disabled (no config): prose check must NOT run; retain the default result.
        self._scaffold(tmp_path, enabled=None, prose="# Intro\n\nShort prose here.")
        mod.execute_validation_pipeline("test", repo_root=tmp_path, prose_validator=_recorder)
        assert calls == []

        # Enabled via config: prose check runs exactly once for this project.
        (tmp_path / "projects" / "active" / "test" / "manuscript" / "config.yaml").write_text(
            "paper:\n  title: Test\nvalidation:\n  prose_quality:\n    enabled: true\n",
            encoding="utf-8",
        )
        mod.execute_validation_pipeline("test", repo_root=tmp_path, prose_validator=_recorder)
        assert calls == ["test"]


class TestClaimVerificationGate:
    def _scaffold(self, tmp_path):
        project_dir = tmp_path / "projects" / "active" / "test"
        (project_dir / "output" / "pdf").mkdir(parents=True)
        (project_dir / "output" / "pdf" / "test_combined.pdf").write_bytes(_minimal_structural_pdf())
        ms_dir = project_dir / "manuscript"
        ms_dir.mkdir(parents=True)
        (ms_dir / "01_intro.md").write_text("We observed 12 participants in the cohort.", encoding="utf-8")
        (ms_dir / "config.yaml").write_text(
            "paper:\n  title: Test\n"
            "render:\n  formats:\n    pdf: true\n    html: false\n    slides: false\n"
            "validation:\n  claim_verification:\n    enabled: true\n",
            encoding="utf-8",
        )
        return project_dir

    def test_enabled_via_config_adds_claim_verification_summary(self, tmp_path, monkeypatch):
        self._scaffold(tmp_path)

        class _Report:
            def summary(self):
                return {
                    "claim_count": 1,
                    "verdict_count": 1,
                    "supported": 1,
                    "contradicted": 0,
                    "insufficient": 0,
                    "skipped": False,
                    "reason": "",
                }

        captured: dict[str, object] = {}
        real = mod.generate_validation_report

        def _rec(results, figure_issues, output_statistics, project, *a, **k):
            captured["results"] = list(results)
            captured["output_statistics"] = dict(output_statistics)
            return real(results, figure_issues, output_statistics, project, *a, **k)

        rc = mod.execute_validation_pipeline(
            "test",
            repo_root=tmp_path,
            claim_verifier=lambda project_root: _Report(),
            report_writer=_rec,
        )

        assert rc == 0
        assert ("Claim verification", True) in captured["results"]
        assert "claim_verification" in captured["output_statistics"]
