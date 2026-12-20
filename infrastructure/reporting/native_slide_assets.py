"""Exact source-owned Beamer figure resolution and private reference inputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def archive_slide_document(plan: Any, ast: bytes) -> bytes:
    """Use the SDK's checked panel selection while retaining the original parsed AST."""
    if plan.profile != "archive" or b"data-slide-" not in ast:
        return ast
    from infrastructure.rendering._slides_accessibility_limits import (
        MAX_ARCHIVE_PANDOC_AST_NODES,
        validate_accessible_ast_limits,
    )
    from infrastructure.rendering._slides_presentation_variants import (
        expand_presentation_variants,
        relocate_presentation_panels,
    )

    source = plan.source[0]
    roots = (plan.manuscript_directory, plan.figures_directory)
    document = json.loads(ast)
    validate_accessible_ast_limits(document, source=source, maximum_nodes=MAX_ARCHIVE_PANDOC_AST_NODES)
    selected = expand_presentation_variants(
        document, source=source, roots=roots, figure_root=plan.figures_directory, preserve_figure_group=True
    )
    relocate_presentation_panels(
        selected,
        output_dir=plan.figures_directory.parent / "slides",
        source=source,
        roots=roots,
        figure_root=plan.figures_directory,
    )
    validate_accessible_ast_limits(selected, source=source, maximum_nodes=MAX_ARCHIVE_PANDOC_AST_NODES)
    return (json.dumps(selected, sort_keys=True, ensure_ascii=False) + "\n").encode()


def source_slide_images(root: Path, plan: Any, contract: Any, reader: SnapshotReader) -> dict[str, bytes]:
    """Reproduce current SDK's declared figures-directory filename resolution.

    fix_slides_figure_paths maps current generated images to ../figures/name.
    The admitted current pipeline's own figures directory is the sole native
    Beamer asset authority; unrelated manuscript files are never fallback data.
    """
    images = {}
    for row in contract.occurrences:
        if row.kind != "image":
            continue
        url = urlsplit(row.target)
        if url.scheme or url.netloc or url.query or url.fragment or "\\" in url.path:
            raise ValueError("source slide image is not one exact declared local figure")
        filename = Path(url.path).name
        if not filename or filename in {".", ".."}:
            raise ValueError("source slide figure has no original lexical filename")
        figure = plan.figures_directory / filename
        if not figure.is_relative_to(root):
            raise ValueError("source slide figures directory escapes its admitted source DATA")
        images[row.target] = reader.read(figure.relative_to(root).as_posix()).content
    if not reader.unchanged():
        raise ValueError("source-owned slide figure bytes changed during admission")
    return images


def freeze_source_slide_figures(root: Path, directory: Path, images: dict[str, bytes]) -> None:
    """Keep current SDK ../figures paths inside the fresh reference directory."""
    from infrastructure.reporting.native_format_acceptance_contracts import create_private_native_directory

    if not images:
        return
    create_private_native_directory(root, directory)
    selected: dict[str, bytes] = {}
    for target, content in images.items():
        name = Path(urlsplit(target).path).name
        if name in selected and selected[name] != content:
            raise ValueError("source slide figures collapse two different original pixel identities")
        selected[name] = content
    for name, content in selected.items():
        atomic_write_bytes_confined(root, directory / name, content, mode=0o600)
