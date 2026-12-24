"""alphaXiv publishing leaf for the unified project release workflow."""

from __future__ import annotations

from typing import TYPE_CHECKING

from infrastructure.publishing.alphaxiv import AlphaXivAdapter, AlphaXivResult
from infrastructure.publishing.config_alphaxiv import build_alphaxiv_config

if TYPE_CHECKING:
    from infrastructure.publishing.release.release_workflow import ReleaseBundle, ReleaseRequest


def publish_alphaxiv_for_release(
    request: ReleaseRequest,
    bundle: ReleaseBundle,
    *,
    doi: str | None = None,
    github_url: str | None = None,
) -> AlphaXivResult:
    """Publish the release PDF to alphaXiv using config.yaml + request overrides.

    ``doi`` and ``github_url`` are accepted for parity with the Zenodo/GitHub
    publishers; alphaXiv receives the rendered PDF metadata directly.
    """
    del doi, github_url
    config_path = request.repo_root.resolve() / "projects" / request.project_name / "manuscript" / "config.yaml"
    config = build_alphaxiv_config(
        config_path,
        api_key=request.alphaxiv_api_key,
        endpoint=request.alphaxiv_base_url,
        new_version_of=request.alphaxiv_new_version_of,
        url_slug=request.alphaxiv_url_slug,
    )
    adapter = AlphaXivAdapter(config)
    return adapter.publish(bundle.pdf_path, dry_run=request.dry_run, metadata=bundle.metadata)
