"""Beamer command preparation, ordered TeX transforms, and overflow validation.

The renderer owns subprocess execution and output lifecycle. This module owns
Beamer-specific preparation shared by archive and accessible profiles.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Final

from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._bibliography import (
    pandoc_bibliography_args as pandoc_bibliography_args,
    resolve_bibliography as resolve_bibliography,
)
from infrastructure.rendering._pdf_unicode_remap import _T, _map_prose_glyphs
from infrastructure.rendering._slides_codelisting import make_codelisting_slide_safe
from infrastructure.rendering._slides_framebreaks import split_long_slide_frames
from infrastructure.rendering._slides_math_header import (
    write_slides_math_header as write_slides_math_header,
)
from infrastructure.rendering._slides_tex_figures import (
    normalize_accessible_projection_latex as normalize_accessible_projection_latex,
)
from infrastructure.rendering._slides_tex_lexical import in_literal_span, literal_spans
from infrastructure.rendering._slides_tex_tables import inset_accessible_longtables as inset_accessible_longtables
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.latex_log_quality import (
    parse_latex_log_findings as parse_latex_log_findings,
)
from infrastructure.rendering.latex_texttt import (
    constrain_includegraphics_textheight as constrain_includegraphics_textheight,
    make_known_literals_breakable as make_known_literals_breakable,
    make_long_texttt_breakable as make_long_texttt_breakable,
    make_pandoc_reference_tokens_breakable as make_pandoc_reference_tokens_breakable,
    make_plain_table_paths_breakable as make_plain_table_paths_breakable,
)

logger = get_logger(__name__)
_ACCESSIBLE_BEAMER_ASPECT_RATIO = "169"
_SLIDES_FILENAME_ARG_RE: Final[re.Pattern[str]] = re.compile(
    r"\\(?:includegraphics|input|include)\b(?:\[[^\]]*\])?\{[^{}]*\}"
)
_SLIDES_GLYPH_REMAP: Final[dict[str, str]] = {
    # Beamer's Latin Modern text faces lack many glyphs Pandoc emits as
    # literal Unicode; xelatex silently drops each one from the projected
    # frame ("Missing character", exit code 0). Route the math families
    # through the math font like the established ``≥`` handling, wrapped in
    # ``\texorpdfstring`` exactly like the combined-PDF table so frametitle
    # and section moving arguments cannot trip hyperref's ``Extra \fi``
    # aux-write errors. Protected code regions (Highlighting/verbatim/
    # ``\passthrough``) and graphics filename arguments stay untouched.
    "✓": _T(r"\checkmark", "[ok]"),
    "≥": _T(r"\ge", ">="),
    "≤": _T(r"\leq", "<="),
    "≠": _T(r"\neq", "!="),
    "≈": _T(r"\approx", "~"),
    "≡": _T(r"\equiv", "=="),
    "≪": _T(r"\ll", "<<"),
    "≫": _T(r"\gg", ">>"),
    "±": _T(r"\pm", "+/-"),
    "×": _T(r"\times", "x"),
    "÷": _T(r"\div", "/"),
    "−": r"-",
    "·": _T(r"\cdot", "."),
    "∞": _T(r"\infty", "inf"),
    "∂": _T(r"\partial", "d"),
    "∇": _T(r"\nabla", "nabla"),
    "∝": _T(r"\propto", "prop"),
    "→": _T(r"\to", "->"),
    "←": _T(r"\leftarrow", "<-"),
    "↔": _T(r"\leftrightarrow", "<->"),
    "⇒": _T(r"\Rightarrow", "=>"),
    "⇐": _T(r"\Leftarrow", "<="),
    "⇔": _T(r"\Leftrightarrow", "<=>"),
    "∀": _T(r"\forall", "forall"),
    "∃": _T(r"\exists", "exists"),
    "∈": _T(r"\in", "in"),
    "∉": _T(r"\notin", "notin"),
    "⊆": _T(r"\subseteq", "subseteq"),
    "⊂": _T(r"\subset", "subset"),
    "⊇": _T(r"\supseteq", "supseteq"),
    "⊃": _T(r"\supset", "supset"),
    "∪": _T(r"\cup", "union"),
    "∩": _T(r"\cap", "intersection"),
    "⊥": _T(r"\perp", "perp"),
    "⊤": _T(r"\top", "top"),
    "α": _T(r"\alpha", "alpha"),
    "β": _T(r"\beta", "beta"),
    "γ": _T(r"\gamma", "gamma"),
    "δ": _T(r"\delta", "delta"),
    "ε": _T(r"\varepsilon", "epsilon"),
    "ζ": _T(r"\zeta", "zeta"),
    "η": _T(r"\eta", "eta"),
    "θ": _T(r"\theta", "theta"),
    "ι": _T(r"\iota", "iota"),
    "κ": _T(r"\kappa", "kappa"),
    "λ": _T(r"\lambda", "lambda"),
    "μ": _T(r"\mu", "mu"),
    "ν": _T(r"\nu", "nu"),
    "ξ": _T(r"\xi", "xi"),
    "π": _T(r"\pi", "pi"),
    "ρ": _T(r"\rho", "rho"),
    "σ": _T(r"\sigma", "sigma"),
    "τ": _T(r"\tau", "tau"),
    "υ": _T(r"\upsilon", "upsilon"),
    "φ": _T(r"\varphi", "phi"),
    "χ": _T(r"\chi", "chi"),
    "ψ": _T(r"\psi", "psi"),
    "ω": _T(r"\omega", "omega"),
    "Γ": _T(r"\Gamma", "Gamma"),
    "Δ": _T(r"\Delta", "Delta"),
    "Θ": _T(r"\Theta", "Theta"),
    "Λ": _T(r"\Lambda", "Lambda"),
    "Ξ": _T(r"\Xi", "Xi"),
    "Π": _T(r"\Pi", "Pi"),
    "Σ": _T(r"\Sigma", "Sigma"),
    "Φ": _T(r"\Phi", "Phi"),
    "Ψ": _T(r"\Psi", "Psi"),
    "Ω": _T(r"\Omega", "Omega"),
}


def _slide_bibliography_args(manuscript_dir: Path | None) -> list[str]:
    """Return the shared bibliography union for a section-level slide deck.

    Slide decks resolve in-text citations but deliberately suppress the repeated
    reference list: the combined manuscript and the dedicated references deck
    remain the reader-facing bibliography surfaces.
    """
    if manuscript_dir is None:
        return []
    bibliographies = resolve_bibliography(manuscript_dir)
    if not bibliographies:
        return []
    return [
        "--citeproc",
        *pandoc_bibliography_args(bibliographies),
        "--metadata",
        "suppress-bibliography=true",
    ]


def beamer_command(
    config: RenderingConfig,
    source_file: Path,
    temp_tex: Path,
    manuscript_dir: Path | None,
    figures_dir: Path | None,
    *,
    slide_level: int,
    accessible_resource_roots: tuple[Path, ...] = (),
    archive_json: bool = False,
) -> list[str]:
    """Prepare Pandoc arguments and the profile-specific math header."""
    output_dir = temp_tex.parent
    # Build pandoc command to convert markdown to LaTeX. A fixed slide
    # level is not safe for manuscript sections: when a source contains
    # h3/h4 headings, treating those headings as Beamer blocks wraps a
    # whole results section in one unbreakable box. Choose the deepest
    # present heading (capped at h4) so the source's semantic breaks
    # become frames; the Lua filter below then lets each frame split when
    # its body is still too long.
    slide_level = 2 if config.slides_profile == "accessible" else slide_level
    cmd = [
        config.pandoc_path,
        str(source_file),
        "-t",
        "beamer",
        "-o",
        str(temp_tex),
        "--standalone",
        f"--slide-level={slide_level}",
    ]
    if archive_json:
        cmd.extend(["-f", "json"])
    if config.slides_profile == "accessible":
        cmd.extend(
            [
                "-f",
                "json",
                f"--variable=aspectratio:{_ACCESSIBLE_BEAMER_ASPECT_RATIO}",
            ]
        )

    # Apply the allowframebreaks Lua filter so that long sections
    # without h2 sub-headings still split across slides instead of
    # triggering xelatex driver code 256 on overfull vboxes.
    allowframebreaks_filter = Path(__file__).with_name("_beamer_allowframebreaks.lua")
    if config.slides_profile == "archive" and allowframebreaks_filter.exists():
        cmd.extend(["--lua-filter", str(allowframebreaks_filter)])

    if config.slides_profile == "archive":
        cmd.extend(["--lua-filter", str(Path(__file__).with_name("_table_header_breaks.lua"))])

    # Keep formalism/equation labels source-owned and automatically
    # numbered in the slide deck just as they are in HTML/PDF/DOCX/EPUB.
    crossref = shutil.which("pandoc-crossref")
    if crossref:
        cmd.extend(["--filter", crossref])
    else:
        logger.warning("pandoc-crossref not on PATH; Beamer formalism numbers may remain unresolved.")

    # Beamer does not run citeproc implicitly. Without these arguments, every
    # manuscript citation survives as literal ``[@key]`` text in the
    # reviewer-facing PDF. Use the shared project bibliography union when
    # available; small renderer unit tests and standalone decks without one
    # retain Pandoc's normal no-bibliography behavior.
    cmd.extend(_slide_bibliography_args(manuscript_dir))
    if config.slides_profile == "archive":
        cmd.extend(
            [
                "--lua-filter",
                str(Path(__file__).with_name("_archive_figure_frames.lua")),
            ]
        )

    # Inject the math-font subset of the manuscript preamble so
    # \mid, \ll, \gg etc. render cleanly in slide decks without
    # pulling in the full combined-PDF preamble.
    preamble_file = manuscript_dir / "preamble.md" if manuscript_dir is not None else None
    if preamble_file is not None and preamble_file.exists():
        config.security().validate_source(preamble_file)
    math_header = write_slides_math_header(
        manuscript_dir,
        output_dir,
        accessible_policy=(config.accessible_slide_policy() if config.slides_profile == "accessible" else None),
    )
    if math_header is not None:
        cmd.extend(["-H", str(math_header)])

    # Add resource paths if provided
    resource_roots = accessible_resource_roots or tuple(
        path for path in (manuscript_dir, figures_dir) if path is not None
    )
    for resource_root in dict.fromkeys(resource_roots):
        cmd.extend(["--resource-path", str(resource_root)])

    return cmd


_HREF_URL_ARG_RE: Final[re.Pattern[str]] = re.compile(r"\\href\{([^{}]+)\}\{")


def _escape_ampersands_in_href_urls(tex_content: str) -> tuple[str, int]:
    """Escape ``&`` inside ``\\href`` URL arguments for beamer token safety.

    Beamer freezes every frame body as a token list before executing it, so a
    raw ``&`` inside a URL is read as an alignment tab when the frame's own
    table machinery later scans those tokens: inside a longtable cell the URL
    splits mid-argument and ``\\href`` scans on to the frame's end, where the
    ``\\par`` beamer issues is a forbidden control sequence. pandoc escapes
    text-level ``&`` but leaves link URLs raw. Escaping to ``\\&`` is safe in
    every other context because hyperref's ``\\hyper@normalise`` maps it back
    to a literal ``&`` (the combined-PDF article path needs no change: it
    reads tokens fresh). Verbatim spans are protected so literal code
    examples keep their bytes.

    Returns:
        The transformed text and the number of URL arguments escaped.
    """
    protected = literal_spans(tex_content)
    count = 0

    def _escape(match: re.Match[str]) -> str:
        nonlocal count
        if in_literal_span(match.start(), protected):
            return match.group(0)
        url = match.group(1)
        if "&" not in url:
            return match.group(0)
        count += 1
        return "\\href{" + url.replace("&", "\\&") + "}{"

    return _HREF_URL_ARG_RE.sub(_escape, tex_content), count


def transform_beamer_latex(
    tex_content: str,
    config: RenderingConfig,
    *,
    require_seqsplit: Callable[[], None],
    paginate: bool = True,
) -> str:
    """Apply ordered slide typography fixes and require wrapping capability.

    Cross-deck references and figure paths have already been resolved by the
    renderer. Preserve this order: URL-ampersand escaping precedes listing
    normalization; listing normalization precedes literal wrapping;
    accessible capability validation precedes figure normalization.
    """
    tex_content, href_escapes = _escape_ampersands_in_href_urls(tex_content)
    if href_escapes:
        logger.info(
            "Escaped & in %d \\href URL argument(s) for beamer token safety",
            href_escapes,
        )

    tex_content, codelisting_replacements = make_codelisting_slide_safe(
        tex_content,
        accessible_body_font_pt=(config.slides_body_font_pt if config.slides_profile == "accessible" else None),
    )
    if codelisting_replacements:
        logger.info("Replaced pandoc-crossref's listing float with a Beamer-safe block")

    tex_content, remapped_glyphs = _map_prose_glyphs(
        tex_content, _SLIDES_GLYPH_REMAP, extra_protected=_SLIDES_FILENAME_ARG_RE
    )
    if remapped_glyphs:
        logger.info("Remapped %d projection-unsupported glyph(s) to LaTeX math", remapped_glyphs)

    texttt_replacements = 0
    table_path_replacements = 0
    if config.slides_profile == "archive":
        tex_content, table_path_replacements = make_plain_table_paths_breakable(tex_content)
        if table_path_replacements:
            logger.info(
                "Made %d plain paragraph-table path span(s) breakable in slides",
                table_path_replacements,
            )
        tex_content, texttt_replacements = make_long_texttt_breakable(tex_content)
    if texttt_replacements:
        logger.info(
            "Made %d long monospace path span(s) breakable in slides",
            texttt_replacements,
        )

    tex_content, literal_replacements = make_known_literals_breakable(tex_content)
    if literal_replacements:
        logger.info("Made %d recurring long label(s) breakable in slides", literal_replacements)

    tex_content, reference_replacements = make_pandoc_reference_tokens_breakable(tex_content)
    if reference_replacements:
        logger.info(
            "Made %d unresolved cross-reference token(s) breakable in slides",
            reference_replacements,
        )

    if config.slides_profile == "accessible" and any(
        (texttt_replacements, literal_replacements, reference_replacements)
    ):
        require_seqsplit()

    if config.slides_profile == "accessible":
        tex_content, _ = inset_accessible_longtables(tex_content)
        tex_content, normalized_graphics, removed_empty_captions = normalize_accessible_projection_latex(tex_content)
        if normalized_graphics:
            logger.info(
                "Preserved aspect ratio for %d accessible slide figure(s)",
                normalized_graphics,
            )
        if removed_empty_captions:
            logger.info("Removed %d empty projected caption(s)", removed_empty_captions)

    # A long scientific caption is part of an unbreakable figure
    # environment. Keep the image legible but leave vertical room for
    # its accessibility/source caption on the same frame.
    if config.slides_profile == "archive":
        tex_content, graphics_replacements = constrain_includegraphics_textheight(tex_content, "0.40")
        if graphics_replacements:
            logger.info("Constrained %d slide figure height bound(s)", graphics_replacements)

    if config.slides_profile == "archive" and paginate:
        tex_content, framebreak_replacements = split_long_slide_frames(tex_content)
        if framebreak_replacements:
            logger.info(
                "Inserted safe frame breaks in %d dense slide frame(s)",
                framebreak_replacements,
            )

    return tex_content
