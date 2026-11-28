"""Confined file staging shared by manuscript static-site publishers."""

from __future__ import annotations

import re
from collections.abc import Mapping, Set
from dataclasses import replace
from pathlib import Path

from infrastructure.publishing.preflight import PublicationPayloadManifest
from infrastructure.publishing.publication_tree import copy_publication_source, publication_source_paths

_WEB_MERMAID_FIGURE_PREFIX = "mermaid_inline/web/"
_WEB_MERMAID_READER_FILE = re.compile(r"inline_mermaid_[0-9]{4,}_[0-9a-f]{12}\.(?:png|mmd)")


def _include_sibling_figure(relative: str) -> bool:
    if not relative.startswith(_WEB_MERMAID_FIGURE_PREFIX):
        return True
    return _WEB_MERMAID_READER_FILE.fullmatch(relative.removeprefix(_WEB_MERMAID_FIGURE_PREFIX)) is not None


def copy_sibling_figures(site_dir: Path, site_root: Path, *, selected: Set[str] | None = None) -> bool:
    """Copy approved sibling figures without altering reader text."""
    figures = site_dir.parent / "figures"
    if not figures.is_dir():
        return False

    def include(relative: str) -> bool:
        return (selected is None or relative in selected) and (
            figures.parent.name != "output" or _include_sibling_figure(relative)
        )

    destination = site_root / "figures"
    destination.mkdir(parents=True, exist_ok=True)
    copy_publication_source(figures, destination, include_path=include)
    return True


def manuscript_site_sources(site_dir: Path) -> dict[str, Path]:
    """Map deploy paths to project source files using the public figure filter."""
    sources = {path.relative_to(site_dir).as_posix(): path for path in publication_source_paths(site_dir)}
    figures = site_dir.parent / "figures"
    if figures.is_dir():
        for path in publication_source_paths(figures, include_path=_include_sibling_figure):
            relative = path.relative_to(site_dir.parent).as_posix()
            if relative in sources:
                raise ValueError(f"Netlify staged destination has multiple sources: {relative}")
            sources[relative] = path
    return sources


def stage_manuscript_site(site_dir: Path, site_root: Path, sources: Mapping[str, Path]) -> None:
    """Copy only the source files selected for a fresh manuscript site."""
    web_files = {path.relative_to(site_dir).as_posix() for path in sources.values() if path.is_relative_to(site_dir)}
    figures = site_dir.parent / "figures"
    figure_files = {path.relative_to(figures).as_posix() for path in sources.values() if path.is_relative_to(figures)}
    copy_publication_source(site_dir, site_root, include_path=web_files.__contains__)
    if figure_files:
        copy_sibling_figures(site_dir, site_root, selected=figure_files)


def validate_staged_manuscript_site(
    site_root: Path,
    sources: Mapping[str, Path],
    project_root: Path,
    preflight: Mapping[str, object],
) -> None:
    """Verify exact deploy paths and bytes against the admitted source manifest."""
    manifest = PublicationPayloadManifest.from_dict(preflight)
    admitted = {entry.path: entry for entry in manifest.payload}
    projected = []
    for relative, source in sorted(sources.items()):
        source_path = source.relative_to(project_root).as_posix()
        entry = admitted.get(source_path)
        if entry is None:
            raise ValueError(f"Netlify staged file has no admitted source: {source_path}")
        projected.append(replace(entry, path=relative))
    staged_paths = {path.relative_to(site_root).as_posix() for path in publication_source_paths(site_root)}
    if staged_paths != set(sources):
        raise ValueError("Netlify staged files differ from the admitted site layout")
    replace(manifest, payload=tuple(projected)).validate_current(site_root)
