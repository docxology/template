"""Unified GitHub + Zenodo release workflow for project manuscripts."""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from infrastructure.core.exceptions import MetadataError, PublishingError
from infrastructure.core.files.operations import calculate_file_hash
from infrastructure.core.logging.utils import get_logger
from infrastructure.core.project_paths import validate_project_name
from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy
from infrastructure.publishing.abstract_plaintext import (
    DepositCrossLinks,
    build_deposit_description,
    build_github_release_body,
    github_release_url,
    render_abstract_plaintext,
    resolve_abstract_source,
    resolve_variables_path,
    zenodo_record_url_from_doi,
)
from infrastructure.publishing.config_alphaxiv import update_alphaxiv_state
from infrastructure.publishing.config_doi import update_publication_after_zenodo_deposit
from infrastructure.publishing.deposit_filename import build_deposit_filename
from infrastructure.publishing.github.release import create_github_release
from infrastructure.publishing.metadata.metadata_from_config import (
    PublicationReleaseContext,
    load_publication_release_context,
)
from infrastructure.publishing.models import PublicationMetadata
from infrastructure.publishing.package import create_publication_package
from infrastructure.publishing.preflight import resolve_publication_config_path
from infrastructure.publishing.release.release_workflow_alphaxiv import publish_alphaxiv_for_release
from infrastructure.publishing.release.release_workflow_zenodo import (
    publish_zenodo_for_release,
    run_reserve_doi_first_phase,
)
from infrastructure.publishing.zenodo.models import DepositionResult
from infrastructure.publishing.zenodo.publish import patch_deposition_description

logger = get_logger(__name__)

RenderFn = Callable[[Path, str], int]

_TAG_PATTERN = re.compile(r"^[^\s/]+$")

_RELEASE_RENDER_POLICY = SubprocessPolicy(
    policy_id="release-rerender",
    source_path="infrastructure/publishing/release/release_workflow.py",
    timeout_seconds=1800,
    check=False,
    capture_output=True,
)


def _confined_release_path(repo_root: Path, project_name: str, *parts: str) -> Path:
    """Return a project/output path that cannot escape the repository roots."""
    normalized = validate_project_name(project_name)
    root = repo_root.resolve()
    projects_root = root / "projects"
    raw = projects_root.joinpath(*normalized.split("/"), *parts)
    resolved = raw.resolve(strict=False)
    try:
        resolved.relative_to(projects_root)
    except ValueError as exc:
        raise PublishingError(f"release project path escapes projects/: {project_name!r}") from exc
    current = projects_root
    for component in (*normalized.split("/"), *parts):
        current = current / component
        if current.is_symlink():
            raise PublishingError(f"release paths may not contain symlinks: {current}")
    return raw


def _confined_output_path(repo_root: Path, project_name: str, *parts: str) -> Path:
    """Return an output path confined to the repository output tree."""
    normalized = validate_project_name(project_name)
    root = repo_root.resolve()
    output_root = root / "output"
    raw = output_root.joinpath(*normalized.split("/"), *parts)
    resolved = raw.resolve(strict=False)
    try:
        resolved.relative_to(output_root)
    except ValueError as exc:
        raise PublishingError(f"release output path escapes output/: {project_name!r}") from exc
    current = output_root
    for component in (*normalized.split("/"), *parts):
        current = current / component
        if current.is_symlink():
            raise PublishingError(f"release output paths may not contain symlinks: {current}")
    return raw


@dataclass
class ReleaseRequest:
    """Inputs for a unified project release."""

    repo_root: Path
    project_name: str
    tag: str
    github_repo: str
    sandbox: bool = True
    new_version: bool = False
    skip_github: bool = False
    skip_zenodo: bool = False
    skip_rerender: bool = False
    reserve_doi_first: bool = False
    dry_run: bool = False
    allow_draft_abstract: bool = False
    release_name: str | None = None
    github_token: str | None = None
    zenodo_token: str | None = None
    github_api_base_url: str = "https://api.github.com"
    zenodo_base_url: str | None = None
    github_target_commit: str | None = None
    publish_alphaxiv: bool = False
    alphaxiv_api_key: str | None = None
    alphaxiv_new_version_of: str | None = None
    alphaxiv_url_slug: str | None = None
    alphaxiv_base_url: str | None = None


@dataclass
class ReleaseBundle:
    """On-disk release bundle prepared for upload."""

    bundle_dir: Path
    pdf_path: Path
    metadata: PublicationMetadata
    manifest: dict[str, Any]
    pdf_sha256: str


@dataclass
class ReleaseResult:
    """Outcome of :func:`run_release_workflow`."""

    bundle_dir: Path
    github_release_url: str | None
    doi: str | None
    config_updated: bool
    render_exit_code: int | None
    receipt_path: Path
    concept_doi: str | None = None
    version_doi: str | None = None
    dry_run: bool = False
    errors: list[str] = field(default_factory=list)
    pdf_sha256: str | None = None
    alphaxiv_status: str | None = None
    alphaxiv_url: str | None = None
    alphaxiv_paper_id: str | None = None
    alphaxiv_action: str | None = None
    alphaxiv_error: str | None = None


def resolve_combined_pdf(repo_root: Path, project_name: str) -> Path | None:
    """Locate the combined manuscript PDF for a project."""
    normalized = validate_project_name(project_name)
    short_name = normalized.split("/")[-1]
    candidates = [
        _confined_release_path(repo_root, normalized, "output", "pdf", f"{short_name}_combined.pdf"),
        _confined_output_path(repo_root, normalized, "pdf", f"{short_name}_combined.pdf"),
        _confined_output_path(repo_root, normalized, "pdf", f"{normalized}_combined.pdf"),
    ]
    seen: set[Path] = set()
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if path.is_file():
            return path
    return None


def resolve_config_path(repo_root: Path, project_name: str) -> Path:
    """Return the canonical manuscript config path for a release."""
    project_root = _confined_release_path(repo_root, project_name)
    try:
        return resolve_publication_config_path(project_root)
    except ValueError as exc:
        raise PublishingError(str(exc)) from exc


def validate_release_tag(tag: str) -> None:
    """Reject empty or whitespace-containing release tags."""
    if not tag or not _TAG_PATTERN.match(tag):
        raise PublishingError(f"Invalid release tag: {tag!r}")


def _enrich_metadata_for_release(
    metadata: PublicationMetadata,
    request: ReleaseRequest,
    *,
    pdf_sha256: str,
    doi: str | None = None,
) -> PublicationMetadata:
    """Attach deposit description, integrity hash, and release linkage fields."""
    config_path = resolve_config_path(request.repo_root, request.project_name)
    abstract_source = resolve_abstract_source(
        request.repo_root,
        request.project_name,
        manuscript_abstract=config_path.parent / "00_abstract.md",
    )
    variables_path = resolve_variables_path(request.repo_root, request.project_name)
    gh_url = github_release_url(request.github_repo, request.tag)

    cross_links = DepositCrossLinks(
        project=request.project_name,
        tag=request.tag,
        github_repo=request.github_repo,
        pdf_sha256=pdf_sha256,
        doi=doi or metadata.doi,
        zenodo_record_url=zenodo_record_url_from_doi(doi) if doi else None,
        github_release_url=gh_url,
        release_name=request.release_name,
    )

    metadata.pdf_sha256 = pdf_sha256
    metadata.release_tag = request.tag
    metadata.github_release_url = gh_url
    metadata.deposit_description = build_deposit_description(
        abstract_source=abstract_source,
        variables_path=variables_path,
        cross_links=cross_links,
        override_text=metadata.zenodo_description_override,
    )
    return metadata


def prepare_release_bundle(
    request: ReleaseRequest,
    *,
    release_context: PublicationReleaseContext | None = None,
) -> ReleaseBundle:
    """Copy the combined PDF and write metadata/manifest into a release bundle directory."""
    validate_project_name(request.project_name)
    pdf_source = resolve_combined_pdf(request.repo_root, request.project_name)
    if pdf_source is None:
        raise PublishingError(
            f"Combined PDF not found for {request.project_name}. "
            "Run the render pipeline first (scripts/pipeline/stage_03_render.py)."
        )

    config_path = resolve_config_path(request.repo_root, request.project_name)
    if release_context is None:
        release_context = load_publication_release_context(
            config_path,
            allow_draft_abstract=request.allow_draft_abstract,
        )

    metadata = release_context.metadata

    bundle_dir = _confined_output_path(request.repo_root, request.project_name, "release_bundle")
    bundle_dir.mkdir(parents=True, exist_ok=True)
    for stale_pdf in bundle_dir.glob("*.pdf"):
        stale_pdf.unlink()

    pdf_sha256 = calculate_file_hash(pdf_source) or ""
    if not pdf_sha256:
        raise PublishingError(f"Could not compute SHA-256 for {pdf_source}")

    source_pdf_name = pdf_source.name
    deposit_name = build_deposit_filename(
        metadata=metadata,
        pdf_sha256=pdf_sha256,
        project_name=request.project_name,
        release_tag=request.tag,
        publish_context=release_context.deposit_context,
    )
    pdf_dest = bundle_dir / deposit_name
    shutil.copy2(pdf_source, pdf_dest)

    dest_sha256 = calculate_file_hash(pdf_dest) or ""
    if dest_sha256 != pdf_sha256:
        raise PublishingError(f"Release bundle hash mismatch for {pdf_dest}: expected {pdf_sha256}, got {dest_sha256}")

    existing_doi = release_context.prior_doi
    metadata = _enrich_metadata_for_release(
        metadata,
        request,
        pdf_sha256=pdf_sha256,
        doi=existing_doi,
    )

    metadata_path = bundle_dir / "publication_metadata.json"
    metadata_path.write_text(
        json.dumps(asdict(metadata), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    output_dir = pdf_source.parent.parent
    manifest = create_publication_package(output_dir, metadata)
    manifest["bundle_pdf"] = str(pdf_dest)
    manifest["pdf_sha256"] = pdf_sha256
    manifest["deposit_filename"] = deposit_name
    manifest["source_pdf_name"] = source_pdf_name
    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return ReleaseBundle(
        bundle_dir=bundle_dir,
        pdf_path=pdf_dest,
        metadata=metadata,
        manifest=manifest,
        pdf_sha256=pdf_sha256,
    )


def run_github_release(
    request: ReleaseRequest,
    bundle: ReleaseBundle,
    *,
    doi: str | None = None,
) -> str:
    """Create a GitHub release and attach the bundle PDF."""
    if request.dry_run:
        logger.info(
            "Dry run: would create GitHub release %s on %s",
            request.tag,
            request.github_repo,
        )
        return github_release_url(request.github_repo, request.tag)

    if not request.github_token:
        raise PublishingError("GitHub token is required (--github-token or GITHUB_TOKEN)")

    release_name = request.release_name or f"{bundle.metadata.title} ({request.tag})"
    abstract_source = resolve_abstract_source(
        request.repo_root,
        request.project_name,
        manuscript_abstract=resolve_config_path(request.repo_root, request.project_name).parent / "00_abstract.md",
    )
    abstract_plain = render_abstract_plaintext(
        abstract_source,
        variables_path=resolve_variables_path(request.repo_root, request.project_name),
        override_text=bundle.metadata.zenodo_description_override,
    )
    gh_url = github_release_url(request.github_repo, request.tag)
    version = bundle.metadata.paper_version or request.tag
    description = build_github_release_body(
        project_name=request.project_name,
        tag=request.tag,
        abstract_plaintext=abstract_plain,
        doi=doi,
        pdf_sha256=bundle.pdf_sha256,
        zenodo_record_url=zenodo_record_url_from_doi(doi) if doi else None,
        github_release_url=gh_url,
        version=version,
    )

    return create_github_release(
        request.tag,
        release_name,
        description,
        [bundle.pdf_path],
        request.github_token,
        request.github_repo,
        base_url=request.github_api_base_url,
        target_commitish=request.github_target_commit or "main",
    )


def default_render_fn(repo_root: Path, project_name: str) -> int:
    """Re-render the project PDF via the standard pipeline script."""
    validate_project_name(project_name)
    cmd = [
        "uv",
        "run",
        "python",
        str(repo_root / "scripts" / "pipeline" / "stage_03_render.py"),
        "--project",
        project_name,
    ]
    result = run_with_policy(cmd, cwd=repo_root, env=None, policy=_RELEASE_RENDER_POLICY)
    if result.stdout.strip():
        logger.info("Release re-render output: %s", result.stdout.strip()[-2000:])
    if result.stderr.strip():
        logger.warning("Release re-render diagnostics: %s", result.stderr.strip()[-2000:])
    return int(result.returncode)


def _write_receipt(receipt_path: Path, payload: dict[str, Any]) -> None:
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _update_transmission_artifacts(
    request: ReleaseRequest,
    *,
    doi: str | None,
    github_url: str | None,
    pdf_sha256: str,
    errors: list[str],
) -> None:
    """Append the release ledger and regenerate transmission bookends when enabled."""
    if errors and not request.dry_run:
        return

    project_root = _confined_release_path(request.repo_root, request.project_name)
    receipt_stub = {
        "project": request.project_name,
        "tag": request.tag,
        "github_repo": request.github_repo,
        "github_release_url": github_url,
        "doi": doi,
        "pdf_sha256": pdf_sha256,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sandbox": request.sandbox,
        "dry_run": request.dry_run,
    }
    try:
        from infrastructure.publishing.publication_ledger import (
            append_release_entry,
            ledger_path_for_project,
        )
        from infrastructure.transmission.transmission_bookends import (
            write_transmission_bookends,
        )

        append_release_entry(ledger_path_for_project(project_root), receipt_stub)
        write_transmission_bookends(project_root, request.project_name, repo_root=request.repo_root)
    except Exception as exc:  # noqa: BLE001 — bookends must not block release
        logger.warning("Transmission artifact update skipped: %s", exc)


def _persist_bundle_metadata(bundle: ReleaseBundle) -> None:
    """Rewrite ``publication_metadata.json`` after post-publish enrichment."""
    metadata_path = bundle.bundle_dir / "publication_metadata.json"
    metadata_path.write_text(
        json.dumps(asdict(bundle.metadata), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _hold_reserved_final_pdf(request: ReleaseRequest, bundle: ReleaseBundle) -> str | None:
    """Bind the actual rendered source and bundle before either reserved upload."""
    if not request.reserve_doi_first or request.skip_zenodo or request.dry_run:
        return None
    source_pdf = resolve_combined_pdf(request.repo_root, request.project_name)
    if (
        source_pdf is None
        or calculate_file_hash(source_pdf) != bundle.pdf_sha256
        or calculate_file_hash(bundle.pdf_path) != bundle.pdf_sha256
    ):
        raise PublishingError("Final DOI-bearing rendered PDF differs from the upload bundle")
    return bundle.pdf_sha256


def run_release_workflow(
    request: ReleaseRequest,
    *,
    render_fn: RenderFn | None = None,
    zenodo_publisher: Callable[..., Any] = publish_zenodo_for_release,
    github_publisher: Callable[..., str | None] = run_github_release,
    alphaxiv_publisher: Callable[..., Any] = publish_alphaxiv_for_release,
) -> ReleaseResult:
    """Execute Zenodo publish, GitHub release, DOI config update, and optional re-render."""
    validate_release_tag(request.tag)
    validate_project_name(request.project_name)
    renderer = render_fn or default_render_fn

    config_path = resolve_config_path(request.repo_root, request.project_name)
    release_context = load_publication_release_context(
        config_path,
        allow_draft_abstract=request.allow_draft_abstract,
    )
    existing_doi = release_context.prior_doi
    github_repo, github_tag, target_commit = request.github_repo, request.tag, request.github_target_commit
    if target_commit is not None and re.fullmatch(r"[0-9a-f]{40}", target_commit) is None:
        raise PublishingError("GitHub target must be a full standalone commit SHA")
    requires_standalone_commit = (
        request.reserve_doi_first
        and request.new_version
        and not request.skip_zenodo
        and not request.skip_github
        and not request.dry_run
    )
    if requires_standalone_commit and target_commit is None:
        raise PublishingError(
            "Reserve-first new-version release requires an explicit full standalone "
            "GitHub commit before DOI reservation"
        )

    github_url: str | None = None
    doi: str | None = existing_doi
    concept_doi: str | None = existing_doi
    version_doi: str | None = None
    config_updated = False
    render_exit_code: int | None = None
    errors: list[str] = []
    reserved_deposition: DepositionResult | None = None

    if request.reserve_doi_first and not request.skip_zenodo:
        try:
            reserve_phase = run_reserve_doi_first_phase(
                config_path=config_path,
                release_context=release_context,
                dry_run=request.dry_run,
                zenodo_token=request.zenodo_token,
                sandbox=request.sandbox,
                zenodo_base_url=request.zenodo_base_url,
                new_version=request.new_version,
                skip_rerender=request.skip_rerender,
                allow_draft_abstract=request.allow_draft_abstract,
                repo_root=request.repo_root,
                project_name=request.project_name,
                renderer=renderer,
            )
            concept_doi = reserve_phase.concept_doi
            version_doi = reserve_phase.version_doi
            doi = reserve_phase.doi
            config_updated = reserve_phase.config_updated
            render_exit_code = reserve_phase.render_exit_code
            reserved_deposition = reserve_phase.reserved_deposition
            release_context = reserve_phase.release_context
            existing_doi = reserve_phase.existing_doi
        except (PublishingError, MetadataError) as exc:
            errors.append(f"reserve_doi: {exc}")
            if not request.dry_run:
                raise

    if requires_standalone_commit:
        if (request.github_repo, request.tag, request.github_target_commit) != (github_repo, github_tag, target_commit):
            raise PublishingError("Reserve-first new-version release GitHub target changed after render")
        request = replace(request, github_repo=github_repo, tag=github_tag, github_target_commit=target_commit)

    bundle = prepare_release_bundle(request, release_context=release_context)
    final_rendered_pdf_sha256 = _hold_reserved_final_pdf(request, bundle)

    def _verify_bundle_hash(stage: str) -> None:
        """Re-verify bundle bytes at each provider boundary.

        The recorded hash must match the file on disk at every upload and
        after every provider, so bytes and their published receipt cannot
        diverge mid-workflow.
        """
        if calculate_file_hash(bundle.pdf_path) != bundle.pdf_sha256:
            raise PublishingError(
                f"Release bundle PDF changed before {stage}; "
                "refusing to proceed with bytes that differ from the recorded hash"
            )

    if not request.skip_zenodo:
        _verify_bundle_hash("zenodo upload")
        try:
            publish_result = zenodo_publisher(
                reserve_doi_first=request.reserve_doi_first,
                dry_run=request.dry_run,
                zenodo_token=request.zenodo_token,
                sandbox=request.sandbox,
                zenodo_base_url=request.zenodo_base_url,
                new_version=request.new_version,
                metadata=bundle.metadata,
                file_paths=[bundle.pdf_path],
                existing_doi=(existing_doi if (request.new_version or existing_doi) else None),
                concept_doi=concept_doi,
                version_doi=version_doi,
                reserved_deposition=reserved_deposition,
                doi=doi,
            )
            doi = publish_result.doi
            version_doi = version_doi or doi
            concept_doi = publish_result.concept_doi or concept_doi
            if doi and not request.dry_run:
                bundle.metadata = _enrich_metadata_for_release(
                    bundle.metadata,
                    request,
                    pdf_sha256=bundle.pdf_sha256,
                    doi=doi,
                )
                _persist_bundle_metadata(bundle)
                patch_deposition_description(
                    publish_result.deposition_id,
                    bundle.metadata,
                    request.zenodo_token or "",
                    sandbox=request.sandbox,
                    base_url=request.zenodo_base_url,
                )
        except PublishingError as exc:
            errors.append(f"zenodo: {exc}")
            if not request.dry_run:
                raise
        _verify_bundle_hash("after zenodo upload")

    if not request.skip_github:
        _verify_bundle_hash("github upload")
        try:
            _hold_reserved_final_pdf(request, bundle)
            github_url = github_publisher(request, bundle, doi=doi)
        except PublishingError as exc:
            errors.append(f"github: {exc}")
            if not request.dry_run:
                raise
        _verify_bundle_hash("after github upload")

    alphaxiv_result: Any = None
    if request.publish_alphaxiv:
        _verify_bundle_hash("alphaxiv upload")
        try:
            alphaxiv_result = alphaxiv_publisher(request, bundle, doi=doi, github_url=github_url)
            if not request.dry_run:
                alphaxiv_status = str(getattr(alphaxiv_result, "status", "error"))
                if alphaxiv_status == "published":
                    state_ref = getattr(alphaxiv_result, "url", None) or getattr(alphaxiv_result, "paper_id", None)
                    if not state_ref:
                        raise PublishingError("alphaXiv publish returned no paper URL or id")
                    update_alphaxiv_state(
                        config_path,
                        paper_url=str(state_ref),
                        paper_id=getattr(alphaxiv_result, "paper_id", None),
                        version=request.tag,
                        dry_run=False,
                    )
                elif alphaxiv_status != "in_review":
                    raise PublishingError(
                        getattr(alphaxiv_result, "error", None) or f"alphaXiv returned status {alphaxiv_status}"
                    )
        except (PublishingError, MetadataError) as exc:
            errors.append(f"alphaxiv: {exc}")
            if not request.dry_run:
                raise
        _verify_bundle_hash("after alphaxiv upload")

    if doi and doi != existing_doi and not request.reserve_doi_first:
        try:
            config_updated = update_publication_after_zenodo_deposit(
                config_path,
                doi,
                dry_run=request.dry_run,
            )
        except MetadataError as exc:
            errors.append(f"config: {exc}")
            if not request.dry_run:
                raise

    _update_transmission_artifacts(
        request,
        doi=doi,
        github_url=github_url,
        pdf_sha256=bundle.pdf_sha256,
        errors=errors,
    )

    if config_updated and not request.reserve_doi_first and not request.skip_rerender and not request.dry_run:
        render_exit_code = renderer(request.repo_root, request.project_name)
        if render_exit_code != 0:
            errors.append(f"render: exit code {render_exit_code}")

    _hold_reserved_final_pdf(request, bundle)
    receipt_path = bundle.bundle_dir / "RELEASE_RECEIPT.json"
    receipt = {
        "project": request.project_name,
        "tag": request.tag,
        "github_repo": request.github_repo,
        "github_release_url": github_url,
        "github_target_commit": request.github_target_commit,
        "final_rendered_pdf_sha256": final_rendered_pdf_sha256,
        "doi": doi,
        "concept_doi": concept_doi,
        "version_doi": version_doi,
        "config_updated": config_updated,
        "render_exit_code": render_exit_code,
        "dry_run": request.dry_run,
        "sandbox": request.sandbox,
        "bundle_dir": str(bundle.bundle_dir),
        "pdf_path": str(bundle.pdf_path),
        "deposit_filename": bundle.manifest.get("deposit_filename"),
        "source_pdf_name": bundle.manifest.get("source_pdf_name"),
        "pdf_sha256": bundle.pdf_sha256,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "errors": errors,
        "alphaxiv": (
            {
                "status": getattr(alphaxiv_result, "status", None),
                "url": getattr(alphaxiv_result, "url", None),
                "paper_id": getattr(alphaxiv_result, "paper_id", None),
                "action": getattr(alphaxiv_result, "action", None),
                "new_version_of": getattr(alphaxiv_result, "new_version_of", None),
                "error": getattr(alphaxiv_result, "error", None),
            }
            if alphaxiv_result is not None
            else None
        ),
    }
    _write_receipt(receipt_path, receipt)

    return ReleaseResult(
        bundle_dir=bundle.bundle_dir,
        github_release_url=github_url,
        doi=doi,
        config_updated=config_updated,
        render_exit_code=render_exit_code,
        receipt_path=receipt_path,
        concept_doi=concept_doi,
        version_doi=version_doi,
        dry_run=request.dry_run,
        errors=errors,
        pdf_sha256=bundle.pdf_sha256,
        alphaxiv_status=getattr(alphaxiv_result, "status", None) if alphaxiv_result is not None else None,
        alphaxiv_url=getattr(alphaxiv_result, "url", None) if alphaxiv_result is not None else None,
        alphaxiv_paper_id=getattr(alphaxiv_result, "paper_id", None) if alphaxiv_result is not None else None,
        alphaxiv_action=getattr(alphaxiv_result, "action", None) if alphaxiv_result is not None else None,
        alphaxiv_error=getattr(alphaxiv_result, "error", None) if alphaxiv_result is not None else None,
    )
