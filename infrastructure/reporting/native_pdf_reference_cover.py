"""Bind the renderer-selected title artwork independently of manuscript image nodes."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.rendering._pdf_title_page_config import _front_matter_options, _rendering_options
from infrastructure.rendering._pdf_title_page_images import _cover_image_block, _section_cover_image_path
from infrastructure.rendering.config import render_config_manuscript_dir
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

_COVER = re.compile(r"(?:figures|assets/cover)/[A-Za-z0-9][A-Za-z0-9_-]{0,180}\.png")


def _declaration(config: dict[str, Any]) -> tuple[str, str] | None:
    """Follow generate_title_page_body's choice of book or paper opening."""
    if not isinstance(config, dict):
        raise ValueError("PDF cover requires a Source configuration mapping")
    visual = _front_matter_options(config).get("page_two_visual")
    if isinstance(visual, dict) and visual.get("image"):
        raise ProjectionSourceUnsupported("PDF publishing-page artwork needs separate Source admission")
    book = config.get("book")
    chosen = "book" if isinstance(book, dict) and book.get("title") else "paper"
    declared = None
    for section in ("book", "paper"):
        group = config.get(section) or {}
        cover = group.get("cover") if isinstance(group, dict) else None
        if not cover:
            continue
        if not isinstance(cover, dict):
            raise ProjectionSourceUnsupported("PDF cover configuration must be a mapping")
        if "image" not in cover:
            continue
        name = cover["image"]
        if section != chosen or not isinstance(name, str) or not _COVER.fullmatch(name):
            raise ProjectionSourceUnsupported("PDF cover requires one applicable project-relative PNG")
        declared = section, name
    return declared


def select_pdf_cover(scope: str | None, inputs: PDFSourceInputs, reader: SnapshotReader) -> dict[str, str] | None:
    """Require the actual production resolver to select an admitted project member."""
    config = yaml.safe_load(inputs.config[1])
    declared = _declaration(config)
    if declared is None:
        return None
    if scope not in PUBLIC_PROJECT_NAMES:
        raise ProjectionSourceUnsupported("PDF cover requires an admitted project scope")
    section, name = declared
    held = reader.read(inputs.config[0])
    project = reader.public_path(f"projects/{scope}")
    if held.content != inputs.config[1] or held.path != render_config_manuscript_dir(project) / "config.yaml":
        raise ValueError("PDF cover config differs from the selected manuscript")
    # The hydrated layout prefers output/<name> to the project's source
    # manuscript. Only invoke the renderer once a project-local file exists,
    # so its general fallback cannot choose an ancestor manuscript.
    folders = [held.path.parent, project / "output", project / "manuscript"]
    for folder in folders:
        path = reader.public_path((folder / name).relative_to(reader.root).as_posix())
        if path.is_file():
            break
    else:
        raise ProjectionSourceUnsupported("PDF cover has no admitted project member")
    if _section_cover_image_path(config, held.path, section) != path:
        raise ProjectionSourceUnsupported("PDF cover writer selected a different project member")
    asset = reader.read(path.relative_to(reader.root).as_posix())
    return {"section": section, "name": name, "path": asset.relative, "sha256": asset.sha256}


def verify_staged_cover(
    inputs: PDFSourceInputs, cover: dict[str, str] | None, source: Path, reader: SnapshotReader
) -> None:
    """Reopen only a config-derived private path, including during portable replay."""
    declared = _declaration(yaml.safe_load(inputs.config[1]))
    if declared is None and cover is None:
        return
    if cover is None or declared != (cover["section"], cover["name"]):
        raise ValueError("PDF projection omitted or substituted a configured cover")
    if reader.read((source / cover["name"]).as_posix()).sha256 != cover["sha256"]:
        raise ValueError("PDF private cover differs from the Source selection")


def stage_pdf_cover(
    source: Path, scope: str | None, inputs: PDFSourceInputs, reader: SnapshotReader
) -> dict[str, str] | None:
    """Provide the real cover to the title writer without adding a Pandoc input."""
    config = reader.read((source / "config.yaml").relative_to(reader.root).as_posix())
    if config.content != inputs.config[1]:
        raise ValueError("PDF private title configuration changed before injection")
    cover = select_pdf_cover(scope, inputs, reader)
    if cover is not None:
        path = source / cover["name"]
        if path.exists() or path.is_symlink():
            raise ValueError("PDF cover staging requires a fresh private operand")
        asset = reader.read(cover["path"])
        atomic_write_bytes_confined(reader.root, path, asset.content, mode=0o600)
        verify_staged_cover(inputs, cover, source.relative_to(reader.root), reader)
    return cover


def cover_commands(inputs: PDFSourceInputs, cover: dict[str, str], source: Path) -> tuple[str, str]:
    """Relocate just the exact generated cover command for both private TeX jobs."""
    return configured_cover_commands(inputs.config[1], cover, source)


def configured_cover_commands(config_bytes: bytes, cover: dict[str, str], source: Path) -> tuple[str, str]:
    """Regenerate the writer's command from the frozen config in the current reader."""
    config = yaml.safe_load(config_bytes)
    if _declaration(config) != (cover["section"], cover["name"]):
        raise ValueError("PDF title artwork differs from the frozen declaration")
    section, name = cover["section"], cover["name"]
    fraction = "0.62" if section == "book" else _rendering_options(config)["cover_height_fraction"]
    block = _cover_image_block(config, source / "config.yaml", height=fraction + r"\textheight", section_name=section)
    operand = r"{\detokenize{" + name + "}}"
    if not block.endswith(operand) or block.count(operand) != 1:
        raise ValueError("PDF title writer changed the exact configured cover operand")
    return block, block.removesuffix(operand) + r"{\detokenize{../projection/source/" + name + "}}"
