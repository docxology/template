"""Citation generation functions for academic publishing."""

import re
from pathlib import Path

from markdown_it import MarkdownIt

from infrastructure.core.logging.utils import get_logger
from infrastructure.publishing.models import PublicationMetadata

logger = get_logger(__name__)


def format_authors_apa(authors: list[str]) -> str:
    """Format authors for APA style.

    Args:
        authors: List of author names

    Returns:
        APA-formatted author string
    """
    if not authors:
        return "Unknown Author"

    if len(authors) == 1:
        return authors[0]

    if len(authors) == 2:
        return f"{authors[0]} & {authors[1]}"

    # Three or more authors
    return f"{authors[0]}, et al."


def format_authors_mla(authors: list[str]) -> str:
    """Format authors for MLA style.

    Args:
        authors: List of author names

    Returns:
        MLA-formatted author string
    """
    if not authors:
        return "Unknown Author"

    if len(authors) == 1:
        return authors[0]

    if len(authors) == 2:
        return f"{authors[0]} and {authors[1]}"

    # Three or more authors
    return f"{authors[0]}, et al."


def _publication_year(metadata: PublicationMetadata) -> str:
    """Read the supplied year without substituting an unrelated edition."""
    return (metadata.publication_date or "").strip().split("-", 1)[0]


def generate_citation_bibtex(metadata: PublicationMetadata) -> str:
    """Generate BibTeX citation format.

    Args:
        metadata: Publication metadata

    Returns:
        BibTeX formatted citation
    """
    # Create a simple citation key
    first_author = metadata.authors[0].replace(" ", "").lower() if metadata.authors else "unknown"
    year = _publication_year(metadata)
    citation_key = f"{first_author}{year or 'nd'}"
    year_line = f"  year = {{{year}}},\n" if year else ""

    bibtex = f"""@software{{{citation_key},
  author = {{{" and ".join(metadata.authors)}}},
  title = {{{metadata.title}}},
{year_line}  publisher = {{{metadata.publisher or "Self-published"}}},
  url = {{{metadata.repository_url or ""}}},
  license = {{{metadata.license}}},
  abstract = {{{metadata.abstract}}},
  keywords = {{{", ".join(metadata.keywords)}}}
"""

    if metadata.doi:
        bibtex = bibtex.rstrip() + f",\n  doi = {{{metadata.doi}}}\n"

    bibtex += "}\n"

    return bibtex


def generate_citation_apa(metadata: PublicationMetadata) -> str:
    """Generate APA citation format.

    Args:
        metadata: Publication metadata

    Returns:
        APA formatted citation
    """
    authors_text = format_authors_apa(metadata.authors)
    year = _publication_year(metadata)

    citation = f"{authors_text} ({year or 'n.d.'}). {metadata.title}."

    if metadata.doi:
        citation += f" https://doi.org/{metadata.doi}"

    return citation


def generate_citation_mla(metadata: PublicationMetadata) -> str:
    """Generate MLA citation format.

    Args:
        metadata: Publication metadata

    Returns:
        MLA formatted citation
    """
    authors_text = format_authors_mla(metadata.authors)
    year = _publication_year(metadata)

    citation = f'{authors_text}. "{metadata.title}."'
    if year:
        citation += f" {year}."

    if metadata.repository_url:
        citation += f" {metadata.repository_url}."

    return citation


def generate_citations_markdown(metadata: PublicationMetadata) -> str:
    """Generate markdown section with all citation formats.

    Args:
        metadata: Publication metadata

    Returns:
        Markdown formatted citation section
    """
    section = """# Citation

If you use this template in your research, please cite:

## BibTeX

```bibtex
"""

    section += generate_citation_bibtex(metadata)

    section += """

## APA Style

"""

    section += generate_citation_apa(metadata)

    section += """

## MLA Style

"""

    section += generate_citation_mla(metadata)

    section += f"""

## Plain Text

{format_authors_apa(metadata.authors)}. ({_publication_year(metadata) or "n.d."}). {metadata.title}. {metadata.publisher or "Self-published"}.
"""

    if metadata.doi:
        section += f" https://doi.org/{metadata.doi}"

    section += "\n"

    return section


def manuscript_signals(content: str) -> tuple[set[str], int]:
    """Collect citation keys and figures from prose, excluding code and link targets."""
    citations: set[str] = set()
    figures = 0
    for block in MarkdownIt("commonmark").parse(content):
        if block.type != "inline":
            continue
        parts: list[str] = []
        for token in block.children or []:
            if token.type == "image":
                figures += 1
            if token.type == "text":
                parts.append(token.content)
            elif token.type in {"softbreak", "hardbreak", "image", "code_inline", "html_inline"}:
                parts.append(" ")
        text = "".join(parts)
        figures += len(re.findall(r"\\includegraphics\b", text))
        for group in re.findall(r"\\[a-z]*cite[a-z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]+)\}", text):
            citations.update(key.strip() for key in group.split(",") if key.strip() and key.strip() != "*")
        for cluster in re.findall(r"\[([^\[\]]*@[^][]*)\]", text):
            for key in re.findall(r"(?<![\w@])@([\w]+(?:[.:/#$%&+?<>~-]+[\w]+)*)", cluster):
                if not key.startswith(("fig:", "tbl:", "sec:", "eq:", "lst:", "def:", "thm:")):
                    citations.add(key)
        citations.update(re.findall(r"\[(\d+)\]", text))
        # Keep legacy short numeric citations without treating publication years as keys.
        citations.update(re.findall(r"\((\d{1,3})\)", text))
    return citations, figures


def extract_citations_from_markdown(markdown_files: list[Path]) -> list[str]:
    """Extract all citations from markdown files.

    Args:
        markdown_files: List of markdown files to analyze

    Returns:
        List of citation keys found
    """
    citations = set()

    for md_file in markdown_files:
        try:
            with open(md_file, "r", encoding="utf-8") as f:
                content = f.read()

            keys, _ = manuscript_signals(content)
            citations.update(keys)
        except (OSError, UnicodeDecodeError, re.error) as e:
            logger.debug(f"Cannot extract citations from {md_file}: {e}")
            continue

    return sorted(list(citations))
