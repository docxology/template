"""Project self-contained SVG sources to vector graphics accepted by LaTeX."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

from infrastructure.core.determinism import deterministic_subprocess_env
from infrastructure.core.exceptions import RenderingError
from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pdf_figure_alts import (
    _balanced_brace_end,
    _balanced_square_end,
    _skip_space,
    _unwrap_path,
)
from infrastructure.rendering._slides_tex_lexical import commented_at, in_literal_span, literal_spans

_TEX_IMAGE = re.compile(r"\\(?:includegraphics|includesvg)\*?(?![\w@])")
_PANDOC_SVG_PACKAGE = re.compile(r"(?m)^\\usepackage\{svg\}\n")
_SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"
_CSS_URL = re.compile(r"url\(\s*([^)]+)\)", re.IGNORECASE)
_NON_VECTOR_ELEMENTS = {"filter", "foreignObject", "image", "mask", "script"}
_DERIVATIVES = ".vector"
_DERIVATIVE_NAME = re.compile(r"[0-9a-f]{64}\.pdf")
logger = get_logger(__name__)


def _image_argument(tex: str, command_end: int) -> tuple[int, int] | None:
    argument = _skip_space(tex, command_end)
    if tex[argument : argument + 1] == "[":
        argument = _skip_space(tex, _balanced_square_end(tex, argument))
    if tex[argument : argument + 1] != "{":
        return None
    return argument + 1, _balanced_brace_end(tex, argument) - 1


def _live(tex: str, start: int, literal: tuple[tuple[int, int], ...]) -> bool:
    return not (in_literal_span(start, literal) or commented_at(tex, start, literal))


def normalize_svg_includes(tex: str) -> str:
    """Allow the ordinary figure layout and alt binding to see Pandoc SVG includes."""
    if r"\includesvg" not in tex:
        return tex
    literal = literal_spans(tex)

    def normalize(match: re.Match[str]) -> str:
        command = match[0]
        if not command.startswith(r"\includesvg") or not _live(tex, match.start(), literal):
            return command
        argument = _image_argument(tex, match.end())
        if argument is None or Path(_unwrap_path(tex[slice(*argument)])).suffix.lower() != ".svg":
            return command
        return command.replace("includesvg", "includegraphics")

    updated = _TEX_IMAGE.sub(normalize, tex)
    if updated == tex:
        return tex
    literal = literal_spans(updated)
    if not any(
        match[0].startswith(r"\includesvg") and _live(updated, match.start(), literal)
        for match in _TEX_IMAGE.finditer(updated)
    ):
        updated = _PANDOC_SVG_PACKAGE.sub("", updated, count=1)
    return updated


def _validate_vector_svg(svg: bytes) -> None:
    try:
        root = fromstring(svg, forbid_dtd=True)
    except (ParseError, DefusedXmlException) as error:
        raise RenderingError("Combined PDF requires a well-formed SVG without a document type") from error
    if root.tag != _SVG_NAMESPACE + "svg":
        raise RenderingError("Combined PDF SVG has no SVG document root")
    for element in root.iter():
        name = element.tag.removeprefix(_SVG_NAMESPACE)
        if name in _NON_VECTOR_ELEMENTS:
            raise RenderingError(f"Combined PDF SVG cannot preserve the vector artwork in <{name}>")
        for attribute, value in element.attrib.items():
            if attribute.rsplit("}", 1)[-1] == "href" and name != "a" and not value.startswith("#"):
                raise RenderingError("Combined PDF SVG cannot use external drawing resources")
        styles = [*element.attrib.values()]
        if name == "style" and element.text:
            styles.append(element.text)
        for style in styles:
            if "@import" in style.lower() or any(
                not target.strip("\"' \t\r\n").startswith("#") for target in _CSS_URL.findall(style)
            ):
                raise RenderingError("Combined PDF SVG cannot use external drawing resources")


def _vector_pdf(svg: bytes, output_dir: Path) -> bytes:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    _validate_vector_svg(svg)
    converter = shutil.which("rsvg-convert")
    if converter is None:
        raise RenderingError("rsvg-convert is required to include SVG source in a combined PDF")
    try:
        result = subprocess.run(
            [converter, "--format=pdf"],
            input=svg,
            check=True,
            capture_output=True,
            timeout=30,
            env=deterministic_subprocess_env(repo_root=output_dir),
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RenderingError("Unable to render an SVG as a vector PDF") from error
    if not result.stdout.startswith(b"%PDF-"):
        raise RenderingError("rsvg-convert returned no PDF graphics")
    try:
        pages = PdfReader(BytesIO(result.stdout)).pages
        if len(pages) != 1 or pages[0].images:
            raise RenderingError("rsvg-convert could not preserve the SVG as a single vector graphic")
    except PdfReadError as error:
        raise RenderingError("rsvg-convert returned invalid PDF graphics") from error
    return result.stdout


def project_svg_graphics(tex: str, output_dir: Path, source_roots: tuple[Path, ...]) -> str:
    """Adapt live SVG include paths while preserving options, captions and authored files."""
    if ".svg" not in tex.lower():
        return tex
    output_dir = output_dir.resolve()
    roots = tuple(root.resolve() for root in source_roots)
    generated: set[str] = set()
    pieces: list[str] = []
    copied = 0
    literal = literal_spans(tex)
    for match in _TEX_IMAGE.finditer(tex):
        if match.start() < copied or not _live(tex, match.start(), literal):
            continue
        argument = _image_argument(tex, match.end())
        if argument is None:
            continue
        start, end = argument
        name = Path(_unwrap_path(tex[start:end]))
        if name.suffix.lower() != ".svg":
            continue
        source = (output_dir / name).resolve()
        if not any(source.is_relative_to(root) for root in roots) or not source.is_file():
            raise RenderingError("Combined PDF SVG must resolve to a local manuscript or figure file")
        data = source.read_bytes()
        derivative = f"{_DERIVATIVES}/{hashlib.sha256(data).hexdigest()}.pdf"
        if derivative not in generated:
            atomic_write_bytes_confined(output_dir, output_dir / derivative, _vector_pdf(data, output_dir))
            generated.add(derivative)
        pieces.extend((tex[copied:start], derivative))
        copied = end
    pieces.append(tex[copied:])
    return "".join(pieces)


def prune_svg_derivatives(tex: str, output_dir: Path) -> None:
    """Keep only SVG derivatives referenced by the successfully compiled TeX."""
    directory = output_dir / _DERIVATIVES
    if directory.is_symlink() or not directory.is_dir():
        return
    try:
        for entry in directory.iterdir():
            if (
                _DERIVATIVE_NAME.fullmatch(entry.name)
                and not entry.is_symlink()
                and entry.is_file()
                and f"{_DERIVATIVES}/{entry.name}" not in tex
            ):
                entry.unlink(missing_ok=True)
    except OSError as error:
        logger.warning("Could not prune obsolete SVG derivatives in %s: %s", directory, error)
