"""Emit a declared graphical abstract as the combined paper's first front-matter figure."""

from __future__ import annotations

from pathlib import Path

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._pdf_title_page_config import GraphicalAbstract
from infrastructure.rendering._pdf_title_page_images import _image_block
from infrastructure.rendering._pdf_title_page_latex import _latex_text

__all__ = ["graphical_abstract_latex", "graphical_abstract_markdown"]

_HEADING = "Graphical abstract"


def graphical_abstract_latex(abstract: GraphicalAbstract, config_file: Path) -> str:
    r"""Return the unnumbered front-matter figure for one validated declaration.

    The emitted ``height=\textheight`` is intentionally Pandoc's own image bound:
    because the block is placed before every numbered section, the combined
    postprocessor's first source-owned figure slot gives it
    ``rendering.front_matter_figure_height_fraction`` while later figures keep
    the ordinary figure bound.  The block carries no ``fig:`` label and no
    numbered ``\caption``, keeping the auxiliary publication asset outside the
    figure registry and the manuscript figure sequence.
    """
    image = _image_block(
        abstract.image,
        config_file,
        height=r"\textheight",
        width=r"\linewidth",
        alt=abstract.alt,
    )
    if not image:
        raise RenderingError("paper.graphical_abstract image could not be emitted")
    lines = [
        r"\clearpage",
        r"\begin{center}",
        r"{\Large\sffamily\bfseries " + _latex_text(_HEADING) + r"\par}",
        r"\vspace{0.8em}",
        image,
    ]
    if abstract.caption:
        lines.extend(
            [
                r"\par\vspace{0.75em}",
                r"{\small " + _latex_text(abstract.caption) + r"\par}",
            ]
        )
    lines.extend([r"\end{center}", r"\clearpage"])
    return "\n".join(lines)


def graphical_abstract_markdown(abstract: GraphicalAbstract, config_file: Path) -> str:
    """Return the combined-markdown fence that Pandoc passes through verbatim."""
    return "```{=latex}\n" + graphical_abstract_latex(abstract, config_file) + "\n```"
