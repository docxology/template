"""Combine manuscript markdown sections for combined PDF rendering."""

import re
from pathlib import Path

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._paper_frontmatter import PaperLayout, admit_paper_layout, combine_layout
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pdf_combined_transmission import _TRANSMISSION_END_PAGE_BREAK
from infrastructure.transmission.transmission_bookends import BEGIN_FILENAME, END_FILENAME

logger = get_logger(__name__)


def combine_manuscript_markdown_sections(
    source_files: list[Path],
    *,
    section_breaks: bool = True,
    paper_layout: PaperLayout | None = None,
    front_matter_figure: str | None = None,
) -> str:
    """Combine multiple markdown files into one document body.

    Args:
        source_files: Markdown files in manuscript order.
        section_breaks: Insert an explicit LaTeX page break between source sections when true.
        paper_layout: Optional admitted paper partition for complete front-matter pages.
        front_matter_figure: Optional raw LaTeX block emitted after any leading
            transmission begin bookend and before the first numbered section.

    Returns:
        Combined markdown content.

    Raises:
        RenderingError: If any file cannot be read or combined content is empty.
    """
    figure = front_matter_figure.strip() if front_matter_figure else ""
    if paper_layout is not None:
        layout = admit_paper_layout(paper_layout.manuscript_dir, tuple(source_files), paper_layout)
        if layout.frontmatter:
            composed = combine_layout(layout)
            return figure + "\n\n" + composed if figure else composed
    leading_bookends = 0
    if figure:
        while leading_bookends < len(source_files) and source_files[leading_bookends].name == BEGIN_FILENAME:
            leading_bookends += 1
    combined_parts: list[str] = [figure] if figure and not leading_bookends else []

    for i, md_file in enumerate(source_files):
        try:
            content = md_file.read_text(encoding="utf-8", errors="strict")

            if not content.endswith("\n"):
                content += "\n"

            content = content.rstrip() + "\n"

            header_attrs = re.findall(r"\{#([^}]+)\}", content)
            for attr in header_attrs:
                if attr.count("{") != attr.count("}"):
                    logger.warning(
                        "Potential unbalanced braces in %s header attribute: {#%s}",
                        md_file.name,
                        attr,
                    )

            combined_parts.append(content)
            if figure and i == leading_bookends - 1:
                combined_parts.append(figure)

            if section_breaks and i < len(source_files) - 1:
                page_break = _TRANSMISSION_END_PAGE_BREAK if source_files[i + 1].name == END_FILENAME else r"\newpage"
                combined_parts.append(f"\n```{{=latex}}\n{page_break}\n```\n")

        except UnicodeDecodeError as e:
            raise RenderingError(
                f"Failed to read markdown file (encoding error): {md_file.name}",
                context={
                    "file": str(md_file),
                    "error": str(e),
                    "position": i + 1,
                    "total_files": len(source_files),
                },
                suggestions=[
                    f"Check file encoding: {md_file}",
                    "Ensure file is UTF-8 encoded",
                    "Remove any non-UTF-8 characters from the file",
                ],
            ) from e
        except OSError as e:
            raise RenderingError(
                f"Failed to read markdown file: {md_file.name}",
                context={
                    "file": str(md_file),
                    "error": str(e),
                    "position": i + 1,
                    "total_files": len(source_files),
                },
                suggestions=[
                    f"Verify file exists and is readable: {md_file}",
                    "Check file permissions",
                    "Ensure file is valid markdown",
                ],
            ) from e

    combined = "\n\n".join(combined_parts)
    combined = combined.lstrip("\n\r")

    if not combined.strip():
        raise RenderingError(
            "Combined markdown is empty",
            context={
                "source_files": [str(f) for f in source_files],
                "file_count": len(source_files),
            },
            suggestions=[
                "Verify that all source markdown files contain content",
                "Check file permissions and encoding",
            ],
        )

    if combined.startswith("\ufeff"):
        logger.warning("Removing UTF-8 BOM from combined markdown")
        combined = combined[1:]

    if combined and combined[0] in ["(", ")", "[", "]", "{", "}"]:
        logger.warning(
            "Combined markdown starts with potentially problematic character: %r",
            combined[0],
        )

    return combined
