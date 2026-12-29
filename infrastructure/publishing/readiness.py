"""Publication readiness validation."""

import re
from pathlib import Path
from typing import Any

from infrastructure.publishing.citations import manuscript_signals

from infrastructure.core.logging.utils import get_logger

logger = get_logger(__name__)


def validate_publication_readiness(markdown_files: list[Path], pdf_files: list[Path]) -> dict[str, Any]:
    """Validate that the project is ready for publication.

    Args:
        markdown_files: List of markdown files
        pdf_files: List of PDF files

    Returns:
        Dictionary with publication readiness assessment
    """

    readiness: dict[str, Any] = {
        "ready_for_publication": True,
        "completeness_score": 0,
        "missing_elements": [],
        "recommendations": [],
        "skipped_files": [],
    }

    # Check document completeness by reading file content
    all_content = ""
    citations: set[str] = set()
    figure_count = 0
    for md_file in markdown_files:
        try:
            with open(md_file, "r", encoding="utf-8") as f:
                text = f.read()
                all_content += text + "\n"
                keys, figures = manuscript_signals(text)
                citations.update(keys)
                figure_count += figures
        except (OSError, UnicodeDecodeError) as e:
            logger.warning(f"Skipping unreadable file {md_file}: {e}")
            readiness["skipped_files"].append(str(md_file))
            continue

    # Check for section headings (e.g. "# Abstract", "## Introduction") rather than
    # bare substring matching to avoid false positives from body text mentions.
    _heading_re = re.compile(r"^\s*#{1,3}\s+", re.MULTILINE)
    headings_lower = {
        m.string[m.end() : m.end() + 60].split("\n")[0].strip().lower() for m in _heading_re.finditer(all_content)
    }

    def _has_section(*keywords: str) -> bool:
        return any(any(kw in h for h in headings_lower) for kw in keywords)

    has_abstract = _has_section("abstract")
    has_introduction = _has_section("introduction")
    has_methodology = _has_section("methodology", "methods", "approach")
    has_results = _has_section("results", "experimental", "evaluation", "findings")
    has_conclusion = _has_section("conclusion", "discussion", "summary")

    score = 0
    if has_abstract:
        score += 15
    if has_introduction:
        score += 15
    if has_methodology:
        score += 20
    if has_results:
        score += 20
    if has_conclusion:
        score += 15

    readiness["completeness_score"] = score

    if score < 80:
        readiness["ready_for_publication"] = False
        readiness["missing_elements"].append("Document structure incomplete")

    # Check PDF generation
    if not pdf_files:
        readiness["ready_for_publication"] = False
        readiness["missing_elements"].append("No PDF files generated")

    # Check for citations
    if not citations:
        readiness["recommendations"].append("Consider adding citations to related work")

    # Check for figures
    if figure_count == 0:
        readiness["recommendations"].append("Consider adding figures to illustrate key concepts")

    # Final assessment
    if readiness["ready_for_publication"]:
        readiness["recommendations"].append("Project appears ready for publication!")
    else:
        readiness["recommendations"].append("Address missing elements before publication")

    return readiness
