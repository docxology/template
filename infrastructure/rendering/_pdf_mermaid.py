"""Render inline Mermaid fences for combined PDF builds.

Pandoc does not render Mermaid diagrams by itself. Combined PDF rendering
therefore converts each fenced Mermaid block into a deterministic PNG and
replaces the fence with a normal Markdown image reference before Pandoc runs.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from infrastructure.core.exceptions import RenderingError
from infrastructure.core.files.secure_write import read_bytes_confined
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering.chrome import resolve_chrome_executable as _resolve_chrome_executable
from infrastructure.rendering._pdf_title_page_latex import _latex_graphic_alt_text
from infrastructure.rendering._mermaid_native_profile import find_native_profile
from infrastructure.rendering._mermaid_source_font_default import (
    PROFILE_NAME,
    SCRIPT_NAME,
    default_font_profile_bytes,
    default_font_script_bytes,
)
from infrastructure.rendering.native_render_custody import native_render_custody
from infrastructure.rendering.security import run_isolated_subprocess

logger = get_logger(__name__)

_MERMAID_BLOCK_RE: Final[re.Pattern[str]] = re.compile(
    r"```\s*mermaid\s*\n(?P<source>.*?)```"
    r"(?P<alts>(?:\s*<!--\s*alt:\s*.*?\s*-->)+)?"
    r"(?P<caption>\s*\n[ \t]*\*(?!\*)(?P<caption_text>[^\n]+?)\*[ \t]*(?=\n|$))?",
    flags=re.DOTALL | re.IGNORECASE,
)
_ALT_RE: Final[re.Pattern[str]] = re.compile(r"<!--\s*alt:\s*(?P<alt>.*?)\s*-->", flags=re.DOTALL)
_SQUARE_LABEL_RE: Final[re.Pattern[str]] = re.compile(
    r"(?P<prefix>\b[A-Za-z][\w.-]*)\[(?P<label>(?![\"`])[^]\n]*<br/>[^]\n]*)\]"
)
_BRACE_LABEL_RE: Final[re.Pattern[str]] = re.compile(
    r"(?P<prefix>\b[A-Za-z][\w.-]*)\{(?P<label>(?![\"`])[^}\n]*<br/>[^}\n]*)\}"
)
_STATE_DESCRIPTION_RE: Final[re.Pattern[str]] = re.compile(r"^\s*[A-Za-z_][\w.-]*\s*:")
_PUPPETEER_RUNTIME_CONFIG_NAME: Final[str] = "inline_mermaid.puppeteer.json"
_VERBATIM_END_MARKER: Final[str] = r"\end{verbatim}"


@dataclass(frozen=True)
class WebMermaidOutput:
    """A confined Web producer directory and the typed source's exact ordinals."""

    directory: Path
    ordinals: frozenset[int]


@dataclass(frozen=True)
class WebMermaidRaster:
    """Current successful native bytes at one exact source position."""

    ordinal: int
    png: Path
    sha256: str


@dataclass(frozen=True)
class MermaidReplacementResult:
    """Result of replacing inline Mermaid fences."""

    content: str
    diagrams_rendered: int
    portable_content: str | None = None
    diagram_png_sha256: tuple[str, ...] = ()
    web_rasters: tuple[WebMermaidRaster, ...] = ()


# Bind only successful rasters from the current combined PDF. Never discover
# images by scanning another invocation's retained output directory.
SlideRasters = dict[str, tuple[Path, str]]
_SLIDE_RASTERS: ContextVar[SlideRasters | None] = ContextVar("slide_rasters", default=None)


@contextmanager
def slide_rasters(images: SlideRasters | None) -> Iterator[None]:
    """Scope the producer and the subsequent archive refresh to one export."""
    token = _SLIDE_RASTERS.set(images)
    try:
        yield
    finally:
        _SLIDE_RASTERS.reset(token)


def has_slide_rasters() -> bool:
    """Whether this export has diagrams to associate by exact source."""
    return bool(_SLIDE_RASTERS.get())


def _slide_digest(figures_dir: Path, path: Path) -> str:
    try:
        data = read_bytes_confined(figures_dir, path, max_bytes=16 * 1024 * 1024)
    except (OSError, ValueError) as exc:
        raise RenderingError("Cannot read current Mermaid slide figure") from exc
    if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RenderingError("Current Mermaid slide figure is not a PNG")
    return hashlib.sha256(data).hexdigest()


def slide_raster_name(source: str, figures_dir: Path) -> str | None:
    """Resolve a Pandoc diagram against its complete source and current PNG."""
    images = _SLIDE_RASTERS.get()
    key = hashlib.sha256(source.strip().encode()).hexdigest()
    if not images or key not in images:
        return None
    path, digest = images[key]
    if (
        path.parent != figures_dir / "mermaid_inline"
        or not re.fullmatch(r"inline_mermaid_[0-9]{4,}_[0-9a-f]{12}\.png", path.name)
        or _slide_digest(figures_dir, path) != digest
    ):
        raise RenderingError("Current Mermaid slide figure differs from the combined PDF")
    return path.name


def _portable_literal_code_ranges(content: str) -> tuple[tuple[int, int], ...]:
    """Locate literal block code using the parser's original source line maps."""
    from markdown_it import MarkdownIt

    line_offsets = [0, *(end.end() for end in re.finditer(r"\r\n|\r|\n", content)), len(content)]
    ranges = []
    for token in MarkdownIt("commonmark").parse(content):
        if token.map is None:
            continue
        start, end = token.map
        if token.type == "fence":
            if token.info.casefold().split(maxsplit=1)[:1] == ["mermaid"]:
                continue
            # CommonMark also accepts fences without a closer. Only protect
            # complete fences here because the portable Pandoc dialect differs.
            body_lines = token.content.count("\n")
            if token.content and not token.content.endswith("\n"):
                body_lines += 1
            if end - start != body_lines + 2:
                continue
        elif token.type != "code_block":
            continue
        ranges.append((line_offsets[start], line_offsets[end]))
    return tuple(ranges)


def replace_inline_mermaid(
    content: str,
    manuscript_dir: Path | None,
    *,
    home: Path | None = None,
    include_portable: bool = False,
    web_output: WebMermaidOutput | None = None,
) -> MermaidReplacementResult:
    """Render Mermaid fences and prepare the LaTeX and optional portable forms.

    Args:
        content: Combined Markdown content.
        manuscript_dir: Manuscript directory for resolving project output paths.
        home: Home-directory override forwarded to Chrome resolution.
        include_portable: Also prepare semantic figures for DOCX/EPUB from the same
            PNGs, leaving literal code examples and unrendered fences readable.
        web_output: Produce only the source-positioned Web PNGs in their own
            confined directory, returning successful raster bindings.

    Returns:
        Rewritten content and the number of Mermaid blocks processed.
    """
    if include_portable and web_output is not None:
        raise ValueError("Web and portable Mermaid output roles are exclusive")
    if not _MERMAID_BLOCK_RE.search(content) or (web_output is not None and not web_output.ordinals):
        return MermaidReplacementResult(content, 0)
    if manuscript_dir is None:
        logger.warning("Mermaid blocks found but no manuscript_dir was supplied; leaving fences unchanged")
        return MermaidReplacementResult(content, 0)

    output_dir = web_output.directory if web_output is not None else _inline_mermaid_dir(Path(manuscript_dir))
    mmdc = shutil.which("mmdc")
    if web_output is not None and mmdc is None:
        logger.warning("Inline Mermaid source retained in HTML because Mermaid CLI 'mmdc' was not found")
        return MermaidReplacementResult(content, 0)
    output_dir.mkdir(parents=True, exist_ok=True)
    chromium_args = () if web_output is not None else ("--no-sandbox",)
    puppeteer_config = _find_puppeteer_config(Path(manuscript_dir))
    runtime_chrome_executable: Path | None = None
    if puppeteer_config is None:
        chrome_executable = _resolve_chrome_executable(home=home)
        if chrome_executable is None:
            render_disabled_reason = "no Chrome resolved"
        else:
            render_disabled_reason = None
            runtime_chrome_executable = chrome_executable
            puppeteer_config = _write_puppeteer_runtime_config(output_dir, chrome_executable, args=chromium_args)
    else:
        render_disabled_reason = None
    expected_artifacts = _expected_inline_artifacts(content, web_output.ordinals if web_output is not None else None)
    _prune_inline_mermaid_dir(output_dir, expected_artifacts)

    block_index = 0
    diagrams_rendered = 0
    portable_parts: list[str] = []
    portable_cursor = 0
    diagram_png_sha256: list[str] = []
    literal_code = _portable_literal_code_ranges(content) if include_portable else ()
    web_rasters: list[WebMermaidRaster] = []

    def _replace(match: re.Match[str]) -> str:
        nonlocal block_index, diagrams_rendered, portable_cursor
        block_index += 1
        if web_output is not None and block_index not in web_output.ordinals:
            return match.group(0)
        raw_source = match.group("source").strip()
        source = _normalise_mermaid_source(raw_source) if raw_source else ""
        caption_text = _caption_text(match)
        alt = _first_alt(match.group("alts")) or caption_text or "Mermaid diagram"
        caption = _caption_for_markdown(caption_text or alt)
        fallback_source = source or raw_source
        stem = f"inline_mermaid_{block_index:04d}_{_source_hash(source)}"
        if not source:
            logger.warning("Inline Mermaid block %s is empty; falling back to verbatim figure", stem)
            return _mermaid_fallback_figure(fallback_source, caption)
        if render_disabled_reason is not None:
            logger.warning("Inline Mermaid block %s falling back: %s", stem, render_disabled_reason)
            return _mermaid_fallback_figure(fallback_source, caption)
        if mmdc is None:
            raise RenderingError(
                "Mermaid CLI 'mmdc' is required to render inline Mermaid diagrams for PDF output. "
                "From the repository root, run `npm ci` and add `node_modules/.bin` to PATH, then rerun the PDF render."
            )
        try:
            if web_output is not None:
                (output_dir / f"{stem}.png").unlink(missing_ok=True)
            png_path = _render_mermaid(
                mmdc=mmdc,
                output_dir=output_dir,
                stem=stem,
                source=source,
                puppeteer_config=puppeteer_config,
                original_source=match.group("source"),
                consumer="web" if web_output is not None else "portable" if include_portable else "pdf",
            )
        except RenderingError as exc:
            logger.warning("%s", exc)
            if web_output is not None:
                (output_dir / f"{stem}.png").unlink(missing_ok=True)
            return _mermaid_fallback_figure(fallback_source, caption)
        if web_output is not None:
            png = read_bytes_confined(output_dir, png_path, max_bytes=16 * 1024 * 1024)
            if len(png) < 33 or not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise RenderingError("Current inline Mermaid Web figure is not a PNG")
            web_rasters.append(WebMermaidRaster(block_index, png_path, hashlib.sha256(png).hexdigest()))
        if include_portable and not any(start <= match.start() < end for start, end in literal_code):
            try:
                png_bytes = read_bytes_confined(output_dir.parent, png_path, max_bytes=16 * 1024 * 1024)
            except (OSError, ValueError) as exc:
                raise RenderingError("Cannot bind the current inline Mermaid PNG for portable output") from exc
            portable_parts.extend(
                (content[portable_cursor : match.start()], portable_mermaid_figure_markdown(match, png_path.name))
            )
            portable_cursor = match.end()
            diagram_png_sha256.append(hashlib.sha256(png_bytes).hexdigest())
        images = _SLIDE_RASTERS.get()
        if images is not None and web_output is None and not include_portable:
            key = hashlib.sha256(raw_source.encode()).hexdigest()
            images[key] = (png_path, _slide_digest(output_dir.parent, png_path))
        diagrams_rendered += 1
        return inline_mermaid_figure_markdown(match, png_path.name)

    try:
        rewritten = _MERMAID_BLOCK_RE.sub(_replace, content)
    finally:
        if puppeteer_config is not None and runtime_chrome_executable is not None:
            # mmdc must read the real executable path during its synchronous
            # subprocess.  Once that subprocess has finished (successfully or
            # otherwise), the tracked sidecar is publication evidence rather
            # than an executable runtime config and must not retain a local
            # home-directory prefix.
            _persist_portable_puppeteer_runtime_config(
                puppeteer_config,
                runtime_chrome_executable,
                home=home,
                args=chromium_args,
            )
    logger.info("Rendered %d inline Mermaid diagram(s) for the combined manuscript", diagrams_rendered)
    if web_output is not None:
        return MermaidReplacementResult(content, diagrams_rendered, web_rasters=tuple(web_rasters))
    if not include_portable:
        return MermaidReplacementResult(rewritten, diagrams_rendered)
    portable_parts.append(content[portable_cursor:])
    return MermaidReplacementResult(rewritten, diagrams_rendered, "".join(portable_parts), tuple(diagram_png_sha256))


def portable_mermaid_figure_markdown(match: re.Match[str], png_name: str) -> str:
    """Write a semantic figure carrying its visible caption and alternative text."""
    caption = _caption_text(match)
    alternative = _first_alt(match.group("alts")) or caption or "Mermaid diagram"
    return (
        f"\n![{caption or alternative}](../figures/mermaid_inline/{png_name})"
        f"{{width=82% data-template-max-height=4.2in "
        f'style="max-height: 4.2in; height: auto; object-fit: contain;" '
        f"alt={json.dumps(alternative, ensure_ascii=False)}}}\n"
    )


def inline_mermaid_figure_markdown(match: re.Match[str], png_name: str) -> str:
    """Return the Source positive replacement; no render or native admission."""
    caption_text = _caption_text(match)
    alt = _first_alt(match.group("alts")) or caption_text or "Mermaid diagram"
    caption = _caption_for_markdown(caption_text or alt)
    rel_path = f"../figures/mermaid_inline/{png_name}"
    escaped_caption = _latex_caption(caption)
    escaped_alt = _latex_graphic_alt_text(alt)
    return (
        "\n\\begin{figure}[htbp]\n"
        "\\centering\n"
        "\\includegraphics[width=0.82\\linewidth,height=4.2in,keepaspectratio,"
        f"alt={{{escaped_alt}}}]{{{rel_path}}}\n"
        f"\\caption{{{escaped_caption}}}\n"
        "\\end{figure}\n"
    )


def _inline_mermaid_dir(manuscript_dir: Path) -> Path:
    """Return the project output directory for inline Mermaid images."""
    if manuscript_dir.name == "manuscript" and manuscript_dir.parent.name == "output":
        return manuscript_dir.parent / "figures" / "mermaid_inline"
    if manuscript_dir.name == "manuscript" and manuscript_dir.parent.name == "docs":
        return manuscript_dir.parent.parent / "output" / "figures" / "mermaid_inline"
    if manuscript_dir.name == "manuscript":
        return manuscript_dir.parent / "output" / "figures" / "mermaid_inline"
    return manuscript_dir / "output" / "figures" / "mermaid_inline"


def _expected_inline_artifacts(content: str, ordinals: frozenset[int] | None = None) -> set[str]:
    """Return the exact inline Mermaid artifact filenames for this build."""
    expected: set[str] = set()
    for index, match in enumerate(_MERMAID_BLOCK_RE.finditer(content), start=1):
        if ordinals is not None and index not in ordinals:
            continue
        source = _normalise_mermaid_source(match.group("source").strip())
        stem = f"inline_mermaid_{index:04d}_{_source_hash(source)}"
        expected.add(f"{stem}.mmd")
        expected.add(f"{stem}.png")
    return expected


def _prune_inline_mermaid_dir(output_dir: Path, expected_artifacts: set[str]) -> None:
    """Remove stale inline Mermaid render artifacts without discarding cache hits."""
    for pattern in ("inline_mermaid_*.png", "inline_mermaid_*.mmd"):
        for artifact in output_dir.glob(pattern):
            if artifact.name not in expected_artifacts:
                artifact.unlink()


def _find_puppeteer_config(start: Path) -> Path | None:
    """Walk upward to find a project-level Puppeteer config for mmdc."""
    for candidate in (start, *start.parents):
        config = candidate / ".puppeteer.json"
        if config.is_file():
            return config
    return None


def _write_puppeteer_runtime_config(
    output_dir: Path, chrome_executable: Path, *, args: tuple[str, ...] = ("--no-sandbox",)
) -> Path:
    runtime_config = output_dir / _PUPPETEER_RUNTIME_CONFIG_NAME
    runtime_config.write_text(
        json.dumps(
            {
                "executablePath": str(chrome_executable),
                "args": args,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return runtime_config


def _persist_portable_puppeteer_runtime_config(
    runtime_config: Path,
    chrome_executable: Path,
    *,
    home: Path | None,
    args: tuple[str, ...] = ("--no-sandbox",),
) -> None:
    """Replace the runtime Chrome path with a clone-independent placeholder."""
    resolved_chrome = chrome_executable.expanduser().resolve()
    resolved_home = (home or Path.home()).expanduser().resolve()
    try:
        relative_chrome = resolved_chrome.relative_to(resolved_home)
    except ValueError:
        portable_chrome = f"<system>/{resolved_chrome.as_posix().lstrip('/')}"
    else:
        portable_chrome = f"<home>/{relative_chrome.as_posix()}"
    runtime_config.write_text(
        json.dumps(
            {
                "executablePath": portable_chrome,
                "args": args,
            }
        )
        + "\n",
        encoding="utf-8",
    )


_ALLOWED_FONT_DIRECTIVE = re.compile(
    r'(?m)^%%\{\s*init\s*:\s*\{\s*"themeVariables"\s*:\s*\{\s*"fontSize"\s*:\s*"[1-9][0-9]?px"\s*\}\s*\}\s*\}%%\s*\n?'
)


def _source_identity(source: str) -> str:
    """Return normalized source identity excluding allowed font presentation directives.

    Every full normalized source byte remains separately bound by the native
    producer and web receipts; only the stable artifact stem ignores an admitted
    presentation font directive.
    """
    return _ALLOWED_FONT_DIRECTIVE.sub("", source)


def _source_identity_sha256(source: str) -> str:
    return hashlib.sha256(_source_identity(source).encode("utf-8")).hexdigest()


def _source_hash(source: str) -> str:
    return _source_identity_sha256(source)[:12]


def _normalise_mermaid_source(source: str) -> str:
    """Return a render-ready Mermaid source while preserving diagram semantics.

    Older manuscript sections used literal ``\n`` escapes inside node and edge
    labels. Mermaid CLI is stricter than the Markdown previewers that tolerated
    those escapes, so normalise them according to the diagram grammar before
    rendering.
    """
    if _diagram_kind(source).startswith("statediagram"):
        return _normalise_state_diagram_text(source)
    normalised = source.replace(r"\n", "<br/>")
    normalised = _normalise_sequence_diagram_text(normalised)
    return _quote_html_break_labels(normalised)


def _diagram_kind(source: str) -> str:
    """Return the first non-empty Mermaid directive in lowercase."""
    for line in source.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped.lower()
    return ""


def _normalise_state_diagram_text(source: str) -> str:
    """Make prose-heavy state-diagram labels acceptable to Mermaid.

    State diagrams allow labels after a single colon, but additional colons in
    the label body are parsed as syntax. Keep literal line breaks valid for this
    grammar and replace only those secondary prose colons.
    """
    lines: list[str] = []
    for line in source.replace("<br/>", r"\n").splitlines():
        lines.append(_normalise_state_label_line(line))
    return "\n".join(lines)


def _normalise_state_label_line(line: str) -> str:
    stripped = line.lstrip()
    lowered = stripped.lower()
    is_state_description = _STATE_DESCRIPTION_RE.match(line) is not None
    if (
        "-->" not in stripped
        and not lowered.startswith(("note left of ", "note right of ", "note over "))
        and not is_state_description
    ):
        return line
    head, separator, label = line.partition(":")
    if not separator:
        return line
    label = label.replace(":", " -")
    label = label.replace(";", ",")
    return f"{head}:{label}"


def _normalise_sequence_diagram_text(source: str) -> str:
    """Make prose-heavy sequence-diagram labels acceptable to Mermaid."""
    if _diagram_kind(source) != "sequencediagram":
        return source
    return source.replace(";", ",")


def _quote_html_break_labels(source: str) -> str:
    """Quote flowchart labels that contain HTML breaks.

    Mermaid treats ``<br/>`` followed by punctuation in unquoted node labels as
    syntax, so labels such as ``A[step<br/>(detail)]`` must become
    ``A["step<br/>(detail)"]``. Already quoted labels are left unchanged.
    """

    def quote_square(match: re.Match[str]) -> str:
        """Process quote square."""
        label = _mermaid_quoted_label(match.group("label"))
        return f'{match.group("prefix")}["{label}"]'

    def quote_brace(match: re.Match[str]) -> str:
        """Process quote brace."""
        label = _mermaid_quoted_label(match.group("label"))
        return f'{match.group("prefix")}{{"{label}"}}'

    source = _SQUARE_LABEL_RE.sub(quote_square, source)
    return _BRACE_LABEL_RE.sub(quote_brace, source)


def _mermaid_quoted_label(label: str) -> str:
    return label.replace('"', "&quot;")


def _first_alt(raw_alts: str | None) -> str:
    if not raw_alts:
        return ""
    match = _ALT_RE.search(raw_alts)
    if match is None:
        return ""
    return " ".join(match.group("alt").split())


def _caption_text(match: re.Match[str]) -> str:
    raw_caption = match.group("caption_text")
    if raw_caption is None:
        return ""
    return " ".join(raw_caption.split())


def _caption_for_markdown(text: str) -> str:
    """Return caption text that is accessible and LaTeX-font friendly."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("**", "")
    text = text.replace("*", "")
    text = text.replace("`", "")
    replacements = {
        "α": "alpha",
        "β": "beta",
        "γ": "gamma",
        "δ": "delta",
        "ε": "epsilon",
        "θ": "theta",
        "κ": "kappa",
        "λ": "lambda",
        "μ": "mu",
        "π": "pi",
        "σ": "sigma",
        "φ": "phi",
        "χ": "chi",
        "Δ": "Delta",
        "Σ": "Sigma",
        "Ψ": "Psi",
        "🔬": "clinical",
        "🫛": "pea genetics",
        "📊": "data",
        "🌿": "plant",
        "💧": "water",
        "🌬️": "wind",
        "🌬": "wind",
        "☀️": "sunlight",
        "☀": "sunlight",
        "⚖️": "balance",
        "⚖": "balance",
        "↑": "increased",
        "↓": "decreased",
        "→": "to",
        "←": "from",
        "↔": "between",
        "≈": "about",
        "∼": "about",
        "≤": "less than or equal to",
        "≥": "greater than or equal to",
        "∝": "is proportional to",
        "√": "square root",
        "⊣": "inhibits",
        "⇌": "reversible reaction",
        "∣": "|",
        "×": "x",
        "°": " degrees ",
        "⁺": "+",
        "⁻": "-",
        "¹": "1",
        "²": "2",
        "³": "3",
        "₀": "0",
        "₁": "1",
        "₂": "2",
        "₃": "3",
        "₄": "4",
        "₅": "5",
        "₆": "6",
        "₇": "7",
        "₈": "8",
        "₉": "9",
        "ᵢ": "_i",
        "—": "-",
        "–": "-",
        "’": "'",
        "“": '"',
        "”": '"',
        "\ufe0f": "",
    }
    for glyph, replacement in replacements.items():
        text = text.replace(glyph, replacement)
    text = text.encode("ascii", "ignore").decode("ascii")
    return " ".join(text.split())


def _latex_caption(text: str) -> str:
    """Escape sanitized caption text for a raw LaTeX caption."""
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def _mermaid_fallback_figure(source: str, caption: str) -> str:
    body = source or "(empty mermaid diagram)"
    body = body.replace(_VERBATIM_END_MARKER, r"\end {verbatim}")
    escaped_caption = _latex_caption(caption)
    return (
        "\n\\begin{figure}[htbp]\n"
        "\\centering\n"
        "\\begin{verbatim}\n"
        f"{body}\n"
        "\\end{verbatim}\n"
        f"\\caption{{{escaped_caption}}}\n"
        "\\end{figure}\n"
    )


def _markdown_alt(text: str) -> str:
    cleaned = " ".join(text.split())
    cleaned = cleaned.replace("[", "(").replace("]", ")")
    return cleaned or "Mermaid diagram"


def _render_mermaid(
    *,
    mmdc: str,
    output_dir: Path,
    stem: str,
    source: str,
    puppeteer_config: Path | None,
    original_source: str | None = None,
    consumer: str = "pdf",
) -> Path:
    """Render one Mermaid source string to PNG with strict failure handling."""
    mmd_path = output_dir / f"{stem}.mmd"
    png_path = output_dir / f"{stem}.png"
    # Native profile and font inputs are reconstructed before cache admission.

    mmd_path.write_text(source + "\n", encoding="utf-8")
    profile = None
    inputs: tuple[Path, ...] = (mmd_path, *((puppeteer_config,) if puppeteer_config is not None else ()))
    try:
        entry = Path(mmdc).resolve(strict=True)
        manifest = entry.parent.parent / "package.json"
        if entry.name == "cli.js" and entry.parent.name == "src" and manifest.is_file():
            if manifest.stat().st_size > 1024 * 1024:
                raise ValueError("selected Mermaid package declaration exceeds its finite profile bound")
            metadata = json.loads(manifest.read_bytes())
            if isinstance(metadata, dict) and metadata.get("name") == "@mermaid-js/mermaid-cli":
                profile = find_native_profile(metadata.get("version"))
        if profile is None:
            raise ValueError("selected Mermaid entrypoint has no admitted runtime profile")
        module = profile.adapter
        package = module.selected_package(mmdc)
        node = shutil.which("node")
        if node is None:
            raise ValueError("the selected Mermaid API requires its admitted Node executable")
        adapter = output_dir / f"{stem}.mermaid-{profile.suffix}.mjs"
        request = output_dir / f"{stem}.mermaid-{profile.suffix}-request.json"
        if profile.sdk_fonts:
            helper = output_dir / SCRIPT_NAME
            fonts = output_dir / PROFILE_NAME
            helper.write_bytes(default_font_script_bytes())
            fonts.write_bytes(default_font_profile_bytes())
            inputs = (*inputs, helper, fonts)
        adapter.write_bytes(module.adapter_bytes())
        request.write_bytes(
            module.request_bytes(
                package,
                mmd_path.absolute(),
                png_path.absolute(),
                "png",
                puppeteer_config.absolute() if puppeteer_config is not None else None,
            )
        )
        cmd = [str(Path(node).resolve(strict=True)), str(adapter.absolute()), str(request.absolute())]
        inputs = (*inputs, adapter, request)
        policy = module.POLICY
    except (OSError, ValueError) as exc:
        raise RenderingError(f"Mermaid rectangular viewport profile admission failed: {exc}") from exc
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(part for part in (env.get("PATH", ""), os.defpath) if part)
    if env.get("NODE_OPTIONS") or env.get("NODE_PATH"):
        raise RenderingError("Mermaid profile cannot admit environment-supplied JavaScript/module overrides")

    before = {str(path.absolute()): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    cache = output_dir / f"{stem}.mermaid-cache.json"
    cache_binding = {"policy": policy, "inputs": before, "source": source, "mmdc": str(Path(mmdc).resolve(strict=True))}
    cache_identity_complete = True
    if profile.bind_inline_tooling:
        source_lock = package.parents[2] / "package-lock.json"
        cache_identity_complete = (
            source_lock.is_file() and not source_lock.is_symlink() and source_lock.stat().st_size <= 4 * 1024 * 1024
        )
        if cache_identity_complete:
            try:
                selected_node = Path(node).resolve(strict=True)
                with selected_node.open("rb") as stream:
                    node_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
                cache_binding["tooling"] = {
                    "source_lock_sha256": hashlib.sha256(source_lock.read_bytes()).hexdigest(),
                    "node_path": str(selected_node),
                    "node_sha256": node_sha256,
                    "cli_manifest_sha256": hashlib.sha256((package / "package.json").read_bytes()).hexdigest(),
                    "cli_api_sha256": hashlib.sha256((package / "src/index.js").read_bytes()).hexdigest(),
                }
            except OSError:
                cache_identity_complete = False
    custody = native_render_custody("native-origin Mermaid production lacks its independently admitted Source owner")
    if (
        custody is None
        and cache_identity_complete
        and png_path.is_file()
        and png_path.stat().st_size > 0
        and cache.is_file()
    ):
        try:
            cached = json.loads(cache.read_bytes())
        except (ValueError, OSError):
            cached = None
        if cached == {**cache_binding, "png_sha256": hashlib.sha256(png_path.read_bytes()).hexdigest()}:
            return png_path
    started_at_monotonic = time.monotonic()

    try:
        # Intentionally convert every mmdc execution failure into a documented
        # caller-side fallback so combined PDF rendering can continue.
        # The launcher is called from this frame: native custody verifies
        # this exact function as its caller.
        completed = (
            None
            if custody is None
            else custody.mermaid_launcher()(
                cmd,
                mmd_path,
                png_path,
                role="inline",
                consumer=consumer,
                raw_source=source if original_source is None else original_source,
                input_paths=inputs,
                environment=env,
                timeout=90,
            )
        )
        if completed is None:
            completed = run_isolated_subprocess(cmd, env=env, timeout=90)
    except subprocess.TimeoutExpired as exc:
        raise RenderingError(f"mmdc timed out while rendering {stem}") from exc
    except OSError as exc:
        raise RenderingError(f"Could not execute mmdc while rendering {stem}: {exc}") from exc

    after = {str(path.absolute()): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    (output_dir / f"{stem}.mermaid-process.json").write_text(
        json.dumps(
            {
                "role": "actual parent launch observation; enclosing genuine custody admission required",
                "invocation_policy": policy,
                "command": completed.args,
                "pid": completed.pid,
                "original_exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
                "started_at_monotonic": started_at_monotonic,
                "duration_seconds": time.monotonic() - started_at_monotonic,
                "original_child_timeout_seconds": 90,
                "input_sha256_before": before,
                "input_sha256_after": after,
            },
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    if before != after:
        raise RenderingError("Mermaid original source/adapter/request/config changed during native rendering")

    if completed.returncode != 0:
        stderr = completed.stderr.strip() or completed.stdout.strip()
        raise RenderingError(f"mmdc failed for {stem}: {stderr[:800]}")
    if not png_path.is_file() or png_path.stat().st_size == 0:
        raise RenderingError(f"mmdc reported success for {stem} but did not produce a PNG")
    cache.write_text(
        json.dumps({**cache_binding, "png_sha256": hashlib.sha256(png_path.read_bytes()).hexdigest()}, sort_keys=True)
        + "\n"
    )
    return png_path


__all__ = ["MermaidReplacementResult", "_resolve_chrome_executable", "replace_inline_mermaid"]
