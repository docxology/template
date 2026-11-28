#!/usr/bin/env python3
"""Tests for infrastructure.publishing.upload_runner.

No mocks: the orchestrator is exercised with real injected callables, and the
real platform uploaders are run in dry-run mode (no network) against a temp PDF.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

from infrastructure.publishing.preflight import PublicationPayloadManifest
from infrastructure.publishing.static_site._site_payload import (
    manuscript_site_sources,
    stage_manuscript_site,
    validate_staged_manuscript_site,
)
from infrastructure.publishing.upload_runner import (
    CORE_UPLOADERS,
    UploadTargets,
    run_uploads,
    select_jobs,
    upload_github,
    upload_github_pages,
    upload_huggingface,
    upload_netlify,
    upload_osf,
    upload_pinata,
)


def _targets(tmp_path: Path) -> UploadTargets:
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")
    return UploadTargets(
        project_root=tmp_path,
        pdf=pdf,
        web_dir=tmp_path / "web",
        hf_repo_id="owner/repo",
        github_repo="owner/repo",
        osf_title="Title",
    )


def _safety_targets(tmp_path: Path, *, github_repo: str = "owner/repo") -> UploadTargets:
    project = tmp_path / "projects/templates/template_code_project"
    pdf = project / "output/pdf/paper.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.4 minimal")
    (project / "output/web").mkdir(parents=True)
    manuscript = project / "manuscript"
    manuscript.mkdir()
    (manuscript / "config.yaml").write_text(
        f'publication:\n  github_repository: "{github_repo}"\n',
        encoding="utf-8",
    )
    return UploadTargets(
        project_root=project,
        pdf=pdf,
        web_dir=project / "output/web",
        hf_repo_id="owner/repo",
        github_repo=github_repo,
        osf_title="Title",
        repo_root=tmp_path,
        project_name="templates/template_code_project",
    )


def test_upload_osf_threads_node_id_for_idempotency(tmp_path: Path) -> None:
    # With osf_node_id set, the dry-run deposit targets that existing node
    # (idempotent re-run) rather than proposing to create a new one.
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")
    reuse = UploadTargets(
        project_root=tmp_path,
        pdf=pdf,
        web_dir=tmp_path / "web",
        hf_repo_id="owner/repo",
        github_repo="owner/repo",
        osf_title="Title",
        osf_node_id="abcde",
    )
    receipt = upload_osf(reuse, commit=False, env={})
    assert receipt["node_id"] == "abcde"
    assert receipt["url"] == "https://osf.io/abcde/"

    # Without a node id, the receipt does not claim a reused node.
    fresh = _targets(tmp_path)
    fresh_receipt = upload_osf(fresh, commit=False, env={})
    assert fresh_receipt["node_id"] != "abcde"


def test_select_jobs_defaults_to_core() -> None:
    jobs = select_jobs()
    assert set(jobs) == set(CORE_UPLOADERS)


def test_select_jobs_includes_optional() -> None:
    jobs = select_jobs(include_github=True, include_static=True)
    assert "github" in jobs
    assert "netlify" in jobs
    assert "cloudflare" in jobs
    assert "github_pages" in jobs


def test_select_jobs_only_filter() -> None:
    jobs = select_jobs(only=["pinata", "osf"], include_github=True)
    assert set(jobs) == {"pinata", "osf"}


def test_run_uploads_with_injected_callables(tmp_path: Path) -> None:
    def good(targets, commit, env):  # noqa: ANN001, ARG001
        return {"status": "dry-run", "url": "u"}

    run = run_uploads(_targets(tmp_path), jobs={"a": good, "b": good}, commit=False, env={})
    assert run.mode == "DRY-RUN"
    assert set(run.results) == {"a", "b"}
    assert run.ok


def test_run_uploads_captures_errors_without_aborting(tmp_path: Path) -> None:
    def good(targets, commit, env):  # noqa: ANN001, ARG001
        return {"status": "dry-run"}

    def boom(targets, commit, env):  # noqa: ANN001, ARG001
        raise RuntimeError("kaboom")

    run = run_uploads(_targets(tmp_path), jobs={"a": good, "b": boom, "c": good}, commit=False, env={})
    # The failing job is captured; the others still ran.
    assert run.results["b"]["status"] == "error"
    assert "kaboom" in run.results["b"]["error"]
    assert run.results["a"]["status"] == "dry-run"
    assert run.results["c"]["status"] == "dry-run"
    assert not run.ok


def test_run_uploads_commit_mode_label(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="real uploads require repo_root and project_name"):
        run_uploads(_targets(tmp_path), jobs={}, commit=True, env={})


def test_run_uploads_preflight_blocks_invalid_payload_before_provider(tmp_path: Path) -> None:
    project = tmp_path / "projects/templates/template_code_project"
    (project / "output/pdf").mkdir(parents=True)
    pdf = project / "output/pdf/paper.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")
    targets = UploadTargets(
        project_root=project,
        pdf=tmp_path / "outside.pdf",
        web_dir=project / "output/web",
        hf_repo_id="owner/repo",
        github_repo="owner/repo",
        osf_title="Title",
        repo_root=tmp_path,
        project_name="templates/template_code_project",
    )
    called = False

    def provider(_targets, _commit, _env):  # noqa: ANN001
        nonlocal called
        called = True
        return {"status": "ok"}

    with pytest.raises(ValueError, match="outside canonical project tree"):
        run_uploads(targets, jobs={"provider": provider}, commit=True, env={})
    assert called is False


def test_run_uploads_records_redacted_preflight_manifest(tmp_path: Path) -> None:
    project = tmp_path / "projects/templates/template_code_project"
    pdf_dir = project / "output/pdf"
    pdf_dir.mkdir(parents=True)
    pdf = pdf_dir / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4 minimal")
    targets = UploadTargets(
        project_root=project,
        pdf=pdf,
        web_dir=project / "output/web",
        hf_repo_id="owner/repo",
        github_repo="owner/repo",
        osf_title="Title",
        repo_root=tmp_path,
        project_name="templates/template_code_project",
    )

    run = run_uploads(targets, jobs={}, commit=True, env={"GITHUB_TOKEN": "secret-token"})

    assert run.preflight is not None
    assert run.preflight["credential_sources"] == {}
    assert "secret-token" not in str(run.preflight)


def test_run_uploads_github_preflight_binds_effective_target(tmp_path: Path) -> None:
    targets = _safety_targets(tmp_path)

    def provider(_targets, _commit, provider_env):  # noqa: ANN001
        return {"status": "dry-run", "repo": provider_env["GITHUB_REPO"]}

    run = run_uploads(
        targets,
        jobs={"github": provider},
        commit=False,
        env={"GITHUB_TOKEN": "secret", "GITHUB_REPO": "https://github.com/OWNER/Repo.git"},
    )

    assert run.preflight is not None
    assert run.preflight["targets"] == {"github": "owner/repo"}
    assert run.preflight["credential_sources"] == {"github": "environment"}
    assert run.results["github"]["repo"] == "owner/repo"


def test_run_uploads_github_pages_uses_github_credential_contract(tmp_path: Path) -> None:
    targets = _safety_targets(tmp_path)

    def provider(_targets, _commit, _env):  # noqa: ANN001
        return {"status": "dry-run"}

    run = run_uploads(
        targets,
        jobs={"github_pages": provider},
        commit=False,
        env={"GITHUB_TOKEN": "secret", "GITHUB_REPO": "owner/repo"},
    )

    assert run.preflight is not None
    assert run.preflight["targets"] == {"github": "owner/repo"}
    assert run.preflight["credential_sources"] == {"github": "environment"}


def test_run_uploads_rejects_github_override_outside_declared_target(tmp_path: Path) -> None:
    targets = _safety_targets(tmp_path)

    with pytest.raises(ValueError, match="does not match publication.github_repository"):
        run_uploads(
            targets,
            jobs={"github": lambda *_args: {"status": "dry-run"}},
            commit=False,
            env={"GITHUB_TOKEN": "secret", "GITHUB_REPO": "other/repo"},
        )


def test_real_pinata_uploader_dry_run_no_network(tmp_path: Path) -> None:
    result = upload_pinata(_targets(tmp_path), False, {})
    assert result["status"] == "dry-run"
    assert result["cid"] is None
    assert result["error"] is None


def test_real_github_uploader_dry_run_no_network(tmp_path: Path) -> None:
    result = upload_github(_targets(tmp_path), False, {"GITHUB_REPO": "owner/repo"})
    assert result["status"] == "dry-run"
    assert result["repo"] == "owner/repo"
    assert result["would_release"]


def test_real_huggingface_uploader_dry_run_no_network(tmp_path: Path) -> None:
    result = upload_huggingface(_targets(tmp_path), False, {})
    assert result["status"] == "dry-run"
    assert result["url"] and "owner/repo" in result["url"]
    assert result["error"] is None


def test_real_github_pages_uploader_dry_run_no_network(tmp_path: Path) -> None:
    (tmp_path / "web").mkdir()
    result = upload_github_pages(_targets(tmp_path), False, {"GITHUB_REPO": "owner/repo", "GITHUB_TOKEN": "tok"})
    assert result["status"] == "dry-run"
    assert result["url"] == "https://owner.github.io/repo/"
    assert result["error"] is None


def test_real_github_pages_uploader_errors_without_site_dir(tmp_path: Path) -> None:
    result = upload_github_pages(_targets(tmp_path), False, {"GITHUB_REPO": "owner/repo"})
    assert result["status"] == "error"
    assert "does not exist" in (result["error"] or "")


def test_registered_netlify_stages_admitted_reader_files_without_network(tmp_path: Path) -> None:
    targets = _safety_targets(tmp_path)
    web = targets.web_dir
    figure_dir = web.parent / "figures"
    mermaid_dir = figure_dir / "mermaid_inline" / "web"
    mermaid_dir.mkdir(parents=True)
    index = b'<img src="../figures/alpha.png"><code>../figures/alpha.png</code>'
    page = b'<img src="../../figures/alpha.png"><link rel="stylesheet" href="style.css">'
    files = {
        "index.html": index,
        "nested/read.html": page,
        "nested/style.css": b"body { color: black; }",
    }
    for relative, content in files.items():
        path = web / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c"
        "020000000b49444154789c6360f80f000102010042bebc680000000049454e44"
        "ae426082"
    )
    figure = figure_dir / "alpha.png"
    figure.write_bytes(png)
    mermaid_name = "inline_mermaid_0001_123456789abc"
    (mermaid_dir / f"{mermaid_name}.png").write_bytes(png)
    (mermaid_dir / f"{mermaid_name}.mmd").write_text("flowchart TD\nA --> B\n", encoding="utf-8")
    (mermaid_dir / f"{mermaid_name}.mermaid-process.json").write_text("{}", encoding="utf-8")
    (web.parent / "outside.txt").write_text("outside the site", encoding="utf-8")

    run = run_uploads(targets, jobs={"netlify": upload_netlify}, commit=False, env={})
    assert run.results == {"netlify": {"status": "dry-run", "url": None, "error": None}}
    assert run.preflight is not None
    manifest = PublicationPayloadManifest.from_dict(run.preflight)
    payload = {entry.path: entry.sha256 for entry in manifest.payload}
    assert set(payload) == {
        "output/pdf/paper.pdf",
        "output/web/index.html",
        "output/web/nested/read.html",
        "output/web/nested/style.css",
        "output/figures/alpha.png",
        f"output/figures/mermaid_inline/web/{mermaid_name}.png",
        f"output/figures/mermaid_inline/web/{mermaid_name}.mmd",
    }
    assert payload["output/figures/alpha.png"] == sha256(png).hexdigest()

    staged = tmp_path / "netlify-root"
    staged.mkdir()
    sources = manuscript_site_sources(web)
    stage_manuscript_site(web, staged, sources)
    validate_staged_manuscript_site(staged, sources, targets.project_root, run.preflight)
    for relative, content in files.items():
        assert (staged / relative).read_bytes() == (web / relative).read_bytes() == content
    for reader, href in (("index.html", "../figures/alpha.png"), ("nested/read.html", "../../figures/alpha.png")):
        route = urlsplit(urljoin(f"https://fixture.netlify.app/{reader}", href)).path
        assert (staged / route.lstrip("/")).read_bytes() == png
    assert not (staged / "figures" / "mermaid_inline" / "web" / f"{mermaid_name}.mermaid-process.json").exists()
    (staged / "figures" / "alpha.png").write_bytes(b"changed staged bytes")
    with pytest.raises(ValueError, match="content changed after preflight"):
        validate_staged_manuscript_site(staged, sources, targets.project_root, run.preflight)
