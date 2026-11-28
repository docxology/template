"""State-changing publishing preflight tests."""

from contextlib import chdir
from pathlib import Path
import hashlib

import pytest

from infrastructure.publishing.preflight import (
    PublicationPayloadManifest,
    publishing_preflight,
    resolve_publication_config_path,
)


def _public_project(
    tmp_path: Path,
    *,
    github_repository: str | None = "docxology/template_code_project",
) -> tuple[Path, Path]:
    project = tmp_path / "projects/templates/template_code_project"
    pdf = project / "output/pdf/template_code_project_combined.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF-1.7\n")
    config = project / "manuscript/config.yaml"
    config.parent.mkdir(parents=True)
    publication = (
        f'publication:\n  github_repository: "{github_repository}"\n'
        if github_repository is not None
        else "publication: {}\n"
    )
    config.write_text(publication, encoding="utf-8")
    return project, pdf


def test_preflight_emits_exact_payload_and_redacted_sources(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    result = publishing_preflight(
        tmp_path,
        "templates/template_code_project",
        [pdf],
        {"github": "environment", "zenodo": "cli"},
        github_repository="docxology/template_code_project",
    )
    assert result["payload"] == [
        {
            "path": "output/pdf/template_code_project_combined.pdf",
            "bytes": 9,
            "sha256": hashlib.sha256(b"%PDF-1.7\n").hexdigest(),
        }
    ]
    assert result["credential_sources"] == {"github": "environment", "zenodo": "cli"}
    assert result["targets"] == {"github": "docxology/template_code_project"}


def test_preflight_refuses_local_only_project(tmp_path: Path) -> None:
    project = tmp_path / "projects/working/private"
    project.mkdir(parents=True)
    payload = project / "paper.pdf"
    payload.write_bytes(b"pdf")
    with pytest.raises(ValueError, match="local-only"):
        publishing_preflight(tmp_path, "working/private", [payload], {})


def test_preflight_refuses_payload_outside_project(tmp_path: Path) -> None:
    _project, _pdf = _public_project(tmp_path)
    outside = tmp_path / "output/templates/template_code_project/paper.pdf"
    outside.parent.mkdir(parents=True)
    outside.write_bytes(b"pdf")
    with pytest.raises(ValueError, match="outside canonical project tree"):
        publishing_preflight(tmp_path, "templates/template_code_project", [outside], {})


def test_preflight_refuses_duplicate_payload_entries(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    with pytest.raises(ValueError, match="duplicated"):
        publishing_preflight(tmp_path, "templates/template_code_project", [pdf, pdf], {})


def test_preflight_refuses_untrusted_credential_label_that_could_leak_a_secret(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    with pytest.raises(ValueError, match="credential name"):
        publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"ghp_secret_material_must_not_be_logged": "environment"},
        )


def test_preflight_refuses_invalid_pdf_signature(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    pdf.write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="not a PDF"):
        publishing_preflight(tmp_path, "templates/template_code_project", [pdf], {})


def test_preflight_refuses_repository_target_collision(tmp_path: Path) -> None:
    """A project release cannot be deposited into the root template repository."""
    _project, pdf = _public_project(tmp_path, github_repository="docxology/template_code_project")

    with pytest.raises(ValueError, match="does not match publication.github_repository"):
        publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"github": "environment"},
            github_repository="docxology/template",
        )


def test_preflight_requires_declared_repository_for_github_release(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path, github_repository=None)

    with pytest.raises(ValueError, match="must declare publication.github_repository"):
        publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"github": "environment"},
            github_repository="docxology/template_code_project",
        )


@pytest.mark.parametrize("conventional_sources", [False, True])
def test_preflight_uses_canonical_manuscript_config(tmp_path: Path, conventional_sources: bool) -> None:
    project, pdf = _public_project(tmp_path, github_repository=None)
    standalone_config = project / "docs/manuscript/config.yaml"
    standalone_config.parent.mkdir(parents=True)
    standalone_config.write_text(
        "publication:\n  github_repository: docxology/template_code_project\n",
        encoding="utf-8",
    )
    (standalone_config.parent / "00_abstract.md").write_text("# Abstract\n", encoding="utf-8")

    def preflight() -> dict[str, object]:
        return publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"github": "missing"},
            github_repository="docxology/template_code_project",
        )

    if conventional_sources:
        (project / "manuscript/00_abstract.md").write_text("# Abstract\n", encoding="utf-8")
        with pytest.raises(ValueError, match="must declare publication.github_repository"):
            preflight()
    else:
        assert preflight()["targets"] == {"github": "docxology/template_code_project"}


def test_resolve_publication_config_path_accepts_relative_project_root(tmp_path: Path) -> None:
    project, _ = _public_project(tmp_path)
    manuscript = project / "docs/manuscript"
    manuscript.mkdir(parents=True)
    config_path = manuscript / "config.yaml"
    config_path.write_text("publication: {}\n", encoding="utf-8")
    (manuscript / "00_abstract.md").write_text("# Abstract\n\nExample text.\n", encoding="utf-8")

    with chdir(tmp_path):
        assert resolve_publication_config_path(project.relative_to(tmp_path)) == config_path


def test_preflight_refuses_symlinked_standalone_config(tmp_path: Path) -> None:
    project, pdf = _public_project(tmp_path)
    standalone_manuscript = project / "docs/manuscript"
    standalone_manuscript.mkdir(parents=True)
    (standalone_manuscript / "00_abstract.md").write_text("# Abstract\n", encoding="utf-8")
    (standalone_manuscript / "config.yaml").symlink_to(project / "manuscript/config.yaml")

    with pytest.raises(ValueError, match="symlink component"):
        publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"github": "missing"},
            github_repository="docxology/template_code_project",
        )


@pytest.mark.parametrize(
    "repository",
    ["docxology", "docxology/template/extra", "https://example.com/docxology/template_code_project"],
)
def test_preflight_refuses_malformed_requested_repository(tmp_path: Path, repository: str) -> None:
    _project, pdf = _public_project(tmp_path)

    with pytest.raises(ValueError, match="owner/repo"):
        publishing_preflight(
            tmp_path,
            "templates/template_code_project",
            [pdf],
            {"github": "cli"},
            github_repository=repository,
        )


def test_preflight_does_not_require_github_target_when_skipped(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path, github_repository=None)

    result = publishing_preflight(
        tmp_path,
        "templates/template_code_project",
        [pdf],
        {"github": "not-required", "zenodo": "environment"},
    )

    assert result["targets"] == {}


def test_preflight_manifest_is_typed_and_digestable(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)

    result = publishing_preflight(
        tmp_path,
        "templates/template_code_project",
        [pdf],
        {"github": "not-required"},
    )

    assert result["schema_version"] == "template-publication-payload/v1"
    assert len(result["manifest_sha256"]) == 64


def test_preflight_refuses_symlinked_payload_even_when_target_is_inside(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    alias = pdf.with_name("alias.pdf")
    alias.symlink_to(pdf)

    with pytest.raises(ValueError, match="symlink"):
        publishing_preflight(tmp_path, "templates/template_code_project", [alias], {})


def test_manifest_rejects_changed_payload_after_preflight(tmp_path: Path) -> None:
    """A provider cannot upload bytes that were not in the immutable manifest."""
    _project, pdf = _public_project(tmp_path)
    result = publishing_preflight(
        tmp_path,
        "templates/template_code_project",
        [pdf],
        {"github": "not-required"},
    )
    manifest = PublicationPayloadManifest.from_dict(result)
    pdf.write_bytes(b"%PDF-1.7 changed\n")

    with pytest.raises(ValueError, match="content changed"):
        manifest.validate_current(pdf)


def test_manifest_rejects_duplicate_or_traversal_entries() -> None:
    entry = {"path": "paper.pdf", "bytes": 1, "sha256": hashlib.sha256(b"x").hexdigest()}
    base = {
        "schema_version": "template-publication-payload/v1",
        "project": "templates/template_code_project",
        "payload_root": "project",
        "credential_sources": {},
        "targets": {},
    }
    with pytest.raises(ValueError, match="duplicate"):
        PublicationPayloadManifest.from_dict({**base, "payload": [entry, entry]})
    with pytest.raises(ValueError, match="unsafe"):
        PublicationPayloadManifest.from_dict({**base, "payload": [{**entry, "path": "../secret"}]})


def test_manifest_rejects_symlinked_nested_payload(tmp_path: Path) -> None:
    _project, pdf = _public_project(tmp_path)
    bundle = tmp_path / "output/templates/template_code_project/bundle"
    bundle.mkdir(parents=True)
    link = bundle / "private"
    link.symlink_to(pdf.parent, target_is_directory=True)
    result = publishing_preflight(
        tmp_path,
        "templates/template_code_project",
        [pdf],
        {"github": "not-required"},
    )
    manifest = PublicationPayloadManifest.from_dict(result)
    with pytest.raises(ValueError, match="symlink"):
        manifest.validate_current(bundle)
