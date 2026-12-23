"""alphaXiv integration tests for the unified release workflow and upload runner."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from infrastructure.publishing.alphaxiv import AlphaXivResult
from infrastructure.publishing.config_alphaxiv import read_alphaxiv_config
from infrastructure.publishing.release.release_workflow import ReleaseRequest, run_release_workflow
from infrastructure.publishing.upload_runner import UploadTargets, select_jobs, upload_alphaxiv

DISCLOSURE = {
    "stages": {
        "idea": "human",
        "literature": "mixed",
        "experiments": "ai",
        "analysis": "mixed",
        "writing": "mixed",
    },
    "tools": [{"model": "gpt-5", "harness": "codex", "contribution": "Analysis"}],
}


def _write_project(root: Path, *, alphaxiv: bool = True) -> Path:
    manuscript = root / "projects" / "test_release" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "00_abstract.md").write_text("# Abstract\n\nA release abstract.\n", encoding="utf-8")
    alpha_block = ""
    if alphaxiv:
        alpha_block = (
            "  alphaxiv:\n"
            "    ai_disclosure:\n"
            "      stages:\n"
            "        idea: human\n"
            "        literature: mixed\n"
            "        experiments: ai\n"
            "        analysis: mixed\n"
            "        writing: mixed\n"
            "      tools:\n"
            "        - model: gpt-5\n"
            "          harness: codex\n"
            "          contribution: Analysis\n"
        )
    config = (
        'paper:\n  title: "Release Test Paper"\n  version: "1.0"\n'
        'authors:\n  - name: "Test Author"\n'
        "publication:\n"
        '  journal: "Zenodo"\n'
        "  github_repository: owner/repo\n"
        + alpha_block
        + 'keywords:\n  - "testing"\nmetadata:\n  license: "CC-BY-4.0"\n'
    )
    config_path = manuscript / "config.yaml"
    config_path.write_text(config, encoding="utf-8")
    pdf_dir = root / "output" / "test_release" / "pdf"
    pdf_dir.mkdir(parents=True)
    (pdf_dir / "test_release_combined.pdf").write_bytes(b"%PDF-1.4 release test")
    return config_path


def test_dry_run_release_includes_alphaxiv_status(tmp_path: Path) -> None:
    _write_project(tmp_path)
    result = run_release_workflow(
        ReleaseRequest(
            repo_root=tmp_path,
            project_name="test_release",
            tag="v1.0.0",
            github_repo="owner/repo",
            skip_github=True,
            skip_zenodo=True,
            publish_alphaxiv=True,
            dry_run=True,
        )
    )
    assert result.alphaxiv_status == "dry-run"
    assert result.alphaxiv_action == "new_paper"
    receipt = json.loads(result.receipt_path.read_text(encoding="utf-8"))
    assert receipt["alphaxiv"]["status"] == "dry-run"
    assert receipt["alphaxiv"]["action"] == "new_paper"


def test_real_release_records_alphaxiv_state_and_versions_next_time(tmp_path: Path) -> None:
    config_path = _write_project(tmp_path)
    calls: list[dict[str, Any]] = []

    def fake_publisher(request, bundle, *, doi=None, github_url=None):  # noqa: ANN001, ARG001
        calls.append({"project": request.project_name, "pdf": bundle.pdf_path.name})
        return AlphaXivResult(
            status="published",
            url="https://www.alphaxiv.org/abs/2612.12345",
            paper_id="2612.12345",
            action="new_paper",
        )

    result = run_release_workflow(
        ReleaseRequest(
            repo_root=tmp_path,
            project_name="test_release",
            tag="v1.0.0",
            github_repo="owner/repo",
            skip_github=True,
            skip_zenodo=True,
            publish_alphaxiv=True,
            dry_run=False,
            alphaxiv_api_key="key",
        ),
        alphaxiv_publisher=fake_publisher,
    )
    assert result.errors == []
    assert result.alphaxiv_status == "published"
    assert result.alphaxiv_url == "https://www.alphaxiv.org/abs/2612.12345"
    assert result.alphaxiv_paper_id == "2612.12345"
    assert len(calls) == 1
    assert calls[0]["project"] == "test_release"
    assert calls[0]["pdf"].endswith(".pdf")
    state = read_alphaxiv_config(config_path)
    assert state["paper_url"] == "https://www.alphaxiv.org/abs/2612.12345"
    assert state["paper_id"] == "2612.12345"
    assert state["latest_version"] == "v1.0.0"
    receipt = json.loads(result.receipt_path.read_text(encoding="utf-8"))
    assert receipt["alphaxiv"]["url"] == "https://www.alphaxiv.org/abs/2612.12345"

    second = run_release_workflow(
        ReleaseRequest(
            repo_root=tmp_path,
            project_name="test_release",
            tag="v1.1.0",
            github_repo="owner/repo",
            skip_github=True,
            skip_zenodo=True,
            publish_alphaxiv=True,
            dry_run=True,
        )
    )
    assert second.alphaxiv_status == "dry-run"
    assert second.alphaxiv_action == "new_version"


def test_upload_runner_select_jobs_and_alphaxiv_dry_run(tmp_path: Path) -> None:
    jobs = select_jobs(include_alphaxiv=True)
    assert "alphaxiv" in jobs
    assert "alphaxiv" not in select_jobs()

    project = tmp_path / "projects" / "templates" / "template_demo"
    pdf_dir = project / "output" / "pdf"
    pdf_dir.mkdir(parents=True)
    pdf = pdf_dir / "template_demo_combined.pdf"
    pdf.write_bytes(b"%PDF-1.4 demo")
    _write_project(tmp_path / "repo")
    manuscript = project / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "config.yaml").write_text(
        "publication:\n"
        "  alphaxiv:\n"
        '    paper_url: "https://www.alphaxiv.org/abs/2611.00001"\n'
        "    ai_disclosure:\n"
        "      stages: {idea: human, literature: mixed, experiments: ai, analysis: mixed, writing: mixed}\n"
        "      tools: [{model: gpt-5, harness: codex, contribution: Analysis}]\n",
        encoding="utf-8",
    )
    targets = UploadTargets(
        project_root=project,
        pdf=pdf,
        web_dir=project / "output" / "web",
        hf_repo_id="owner/repo",
        github_repo="owner/repo",
        osf_title="Demo",
        repo_root=tmp_path,
        project_name="templates/template_demo",
    )
    receipt = upload_alphaxiv(targets, commit=False, env={})
    assert receipt["status"] == "dry-run"
    assert receipt["action"] == "new_version"
    assert receipt["new_version_of"] == "https://www.alphaxiv.org/abs/2611.00001"
