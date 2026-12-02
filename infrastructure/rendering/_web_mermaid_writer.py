"""Prepare a trusted combined HTML writer input from actual Web PNGs."""

from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path
import re
import stat

from infrastructure.core.exceptions import RenderingError
from infrastructure.core.files.secure_write import (
    HeldDirectory,
    atomic_write_text_confined,
    hold_confined_directory,
    read_bytes_confined,
    unlink_confined,
)
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._mermaid_source_font_default import PROFILE_NAME, SCRIPT_NAME
from infrastructure.rendering._pdf_mermaid import WebMermaidOutput, replace_inline_mermaid
from infrastructure.rendering._web_mermaid_source import (
    WEB_MERMAID_RASTER_SUBDIR,
    WEB_MERMAID_WRITER_RELATIVE,
    WebMermaidSource,
    project_web_mermaid_figures,
    web_mermaid_sources,
)

logger = get_logger(__name__)
_RASTER_DIRECTORY = Path("figures") / "mermaid_inline" / WEB_MERMAID_RASTER_SUBDIR
_TOOL_AUXILIARIES = frozenset({"inline_mermaid.puppeteer.json", PROFILE_NAME, SCRIPT_NAME})
_OWNED_RASTER_FILE = re.compile(
    r"inline_mermaid_[0-9]{4,}_[0-9a-f]{12}\."
    r"(?:mmd|png(?:\.source-fonts\.json)?|mermaid-(?:process|cache)\.json|mermaid-v[0-9]+(?:\.mjs|-request\.json))"
)


def _reset_raster_files(held: HeldDirectory) -> None:
    """Clear only the renderer's own regular products in its fixed directory."""
    names = os.listdir(held.descriptor)
    for name in names:
        metadata = os.stat(name, dir_fd=held.descriptor, follow_symlinks=False)
        if (
            (name not in _TOOL_AUXILIARIES and _OWNED_RASTER_FILE.fullmatch(name) is None)
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
        ):
            raise RenderingError("Web Mermaid output contains an unexpected or linked entry")
    if not held.matches_path():
        raise RenderingError("Web Mermaid output directory changed before rendering")
    for name in names:
        os.unlink(name, dir_fd=held.descriptor)


def prepare_web_mermaid_writer(
    combined: Path,
    content: str,
    manuscript: Path,
    figures: Path,
    asts: tuple[bytes, bytes] | None,
    *,
    native: bool,
) -> Path:
    """Return the exact ordinary or native-custody HTML writer input."""
    output = combined.absolute().parent.parent
    writer = output / WEB_MERMAID_WRITER_RELATIVE
    raster_directory = output / _RASTER_DIRECTORY
    physical_manuscript = manuscript.resolve()
    if figures.absolute() != output / "figures" or not physical_manuscript.is_relative_to(output.parent.resolve()):
        if native:
            raise RenderingError("Web Mermaid native paths differ from their fixed project output roles")
        if asts is not None:
            logger.warning(
                "Inline Mermaid source retained in HTML because its figure location is not the output sibling"
            )
        return combined

    sources: tuple[WebMermaidSource, ...] = ()
    if asts is not None:
        try:
            sources = web_mermaid_sources(content, *asts)
        except ValueError:
            if native:
                raise
            logger.warning(
                "Inline Mermaid source retained in HTML because Pandoc source positions could not be verified"
            )
        if not sources:
            logger.debug("No independently position-bound inline Mermaid figures selected for HTML")

    projected = content
    if sources or raster_directory.exists() or raster_directory.is_symlink():
        metadata = output.lstat()
        root_identity = (metadata.st_dev, metadata.st_ino)
        with hold_confined_directory(
            output, _RASTER_DIRECTORY, expected_root_identity=root_identity, create=bool(sources)
        ) as held:
            _reset_raster_files(held)
            if sources:
                if read_bytes_confined(output, combined.absolute(), max_bytes=32 * 1024 * 1024) != content.encode():
                    raise RenderingError("Combined Web Markdown changed during inline Mermaid source selection")
                by_ordinal = {source.producer_ordinal: source for source in sources}
                raster_run = replace_inline_mermaid(
                    content,
                    manuscript,
                    web_output=WebMermaidOutput(raster_directory, frozenset(by_ordinal)),
                )
                uris = {}
                for raster in raster_run.web_rasters:
                    source = by_ordinal[raster.ordinal]
                    expected = output / source.raster_uri.removeprefix("../")
                    if (
                        raster.png != expected
                        or sha256(read_bytes_confined(output, expected, max_bytes=16 * 1024 * 1024)).hexdigest()
                        != raster.sha256
                    ):
                        raise RenderingError("Web Mermaid figure changed after native production")
                    uris[source] = source.raster_uri
                if len(uris) != len(sources):
                    logger.warning("Retaining %d unrendered Mermaid source block(s) in HTML", len(sources) - len(uris))
                if asts is None:
                    raise ValueError("Web Mermaid projection lost its actual Pandoc source parses")
                if uris:
                    projected = project_web_mermaid_figures(content, *asts, uris)
            if not held.matches_path():
                raise RenderingError("Web Mermaid output directory changed during rendering")

    if native or projected != content:
        atomic_write_text_confined(output, writer, projected)
        return writer
    if writer.exists() or writer.is_symlink():
        unlink_confined(output, writer)
    return combined
