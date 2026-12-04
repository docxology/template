"""Canonical repository metadata normalization for publication generators."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit


def normalized_repository_url(publication: Mapping[str, object] | None) -> str | None:
    """Return the explicit repository URL or derive one from ``owner/repo``.

    ``publication.repository_url`` is authoritative when present.  Otherwise
    ``publication.github_repository`` is interpreted as a GitHub ``owner/repo``
    slug. Empty and non-string values produce ``None``.
    """
    if publication is None:
        return None
    explicit = publication.get("repository_url")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    github_repository = publication.get("github_repository")
    if isinstance(github_repository, str) and github_repository.strip():
        return f"https://github.com/{github_repository.strip()}"
    return None


def draft_source_repository_url(
    publication: Mapping[str, object], project_root: Path, repo_root: Path | None = None
) -> str:
    """Locate the public source for the canonical Experiment Tree draft.

    Its standalone repository is a planned destination. This guide route stays
    with the generator so manuscript configuration and compiled outputs agree.
    Without an explicit repository root, identify the monorepo containing this
    project. An installed worker can read a different Source tree than its own.
    """
    source_path = Path("projects/templates/template_experiment_tree")
    release_status = str(publication.get("release_status") or "").strip()
    status = str(publication.get("status") or "").strip().lower()
    if (
        release_status != "unreleased"
        or status != "draft"
        or publication.get("github_repository") != "docxology/template_experiment_tree"
    ):
        return ""

    project = project_root.resolve()
    if repo_root is None:
        repo_root = project.parent.parent.parent
        if not (repo_root / "infrastructure" / "core" / "project_paths.py").is_file():
            return ""
    if project != repo_root.resolve() / source_path:
        return ""
    return f"https://github.com/docxology/template/tree/main/{source_path.as_posix()}"


def github_release_tag(url: str | None, repository: str | None) -> str:
    """Extract a Markdown-safe tag from a same-repository GitHub release permalink."""
    if not url or not repository or re.search(r"\s", url):
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    path = parts.path.removeprefix("/").split("/")
    if (
        parts.scheme == "https"
        and parts.netloc.lower() == "github.com"
        and not parts.query
        and not parts.fragment
        and len(path) == 5
        and "/".join(path[:2]).lower() == repository.lower()
        and path[2:4] == ["releases", "tag"]
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", path[4])
    ):
        return path[4]
    return ""


__all__ = ["draft_source_repository_url", "github_release_tag", "normalized_repository_url"]
