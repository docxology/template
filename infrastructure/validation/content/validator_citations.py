"""Markdown citation key validation against BibTeX sources."""

from __future__ import annotations

import re
from pathlib import Path

from infrastructure.core.logging import DiagnosticEvent, DiagnosticSeverity
from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pandoc_filters import CROSS_REFERENCE_KEY_PREFIXES
from infrastructure.validation.content.formalism_labels import formalism_targets
from infrastructure.validation.content.diagnostic_codes import BibtexCode
from infrastructure.validation.content.markdown_strip import strip_code_and_math
from infrastructure.validation.content.validator_pitfalls import NON_RENDERED_MANUSCRIPT_FILES

logger = get_logger(__name__)

# Pandoc allows a citation key to contain punctuation only *internally*: a trailing
# ``.``, ``-`` or ``:`` terminates the key rather than belonging to it. Allowing the
# class to run to the end of the match made every sentence-final in-text citation a
# blocker — ``... by @parr2022active. That is ...`` was reported as the undefined key
# ``parr2022active.`` even though ``parr2022active`` is in the bib, and the combined
# PDF never got as far as Pandoc. The trailing ``[A-Za-z0-9_]`` makes the greedy class
# backtrack to the last word character, which is exactly Pandoc's rule. Single-letter
# keys stay legal through the optional group.
CITE_KEY_PATTERN = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z](?:[\w:.\-]*[A-Za-z0-9_])?)")
BIBTEX_KEY_PATTERN = re.compile(r"^@\w+\{\s*([^,\s}]+)\s*[,}]", re.MULTILINE)
# Keys that name a cross-reference rather than a bibliography entry. pandoc-crossref,
# formalism.lua or a manuscript's own environments resolve these, so the bibliography
# check leaves them alone. Read from the shared registry: a hand-written list here
# once knew only def/prop/thm of the formalism kinds, and blocked every manuscript
# that cited a remark, lemma, corollary, axiom, claim or example.
CROSSREF_PREFIXES = CROSS_REFERENCE_KEY_PREFIXES


def validate_citations(
    md_paths: list[str],
    repo_root: str | Path,
    bib_file: str | Path | list[str | Path] | None = None,
    *,
    include_documentation: bool = False,
) -> list[DiagnosticEvent]:
    """Verify citations; explicit consumed rosters may include documentation names."""
    repo_root_path = Path(repo_root)
    problems: list[DiagnosticEvent] = []
    if not md_paths:
        return problems

    if bib_file is None:
        bib_paths = sorted(Path(md_paths[0]).parent.glob("*.bib"))
    elif isinstance(bib_file, (list, tuple)):
        bib_paths = [Path(p) for p in bib_file if Path(p).exists()]
        missing = [str(p) for p in bib_file if not Path(p).exists()]
        if missing:
            raise FileNotFoundError(f"Explicitly provided BibTeX file(s) not found: {', '.join(missing)}")
    else:
        single = Path(bib_file)
        if not single.exists():
            raise FileNotFoundError(f"Explicitly provided BibTeX file not found: {single}")
        bib_paths = [single]

    if not bib_paths:
        return problems

    known_keys: set[str] = set()
    bib_names: list[str] = []
    for bib_path in bib_paths:
        try:
            bib_text = bib_path.read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            logger.warning(f"Failed to read BibTeX file {bib_path}: {e}")
            continue
        known_keys.update(k.strip() for k in BIBTEX_KEY_PATTERN.findall(bib_text))
        bib_names.append(bib_path.name)

    if not bib_names:
        return problems

    bib_label = bib_names[0] if len(bib_names) == 1 else ", ".join(bib_names)

    chapters = {
        Path(path): Path(path).read_text(encoding="utf-8")
        for path in md_paths
        if include_documentation or Path(path).name not in NON_RENDERED_MANUSCRIPT_FILES
    }
    targets = formalism_targets(chapters)
    for path_obj, text in chapters.items():
        try:
            rel: str | Path = path_obj.relative_to(repo_root_path)
        except ValueError:
            rel = path_obj
        rel_str = str(rel)

        prose = strip_code_and_math(text)
        seen_in_file: set[str] = set()
        for m in CITE_KEY_PATTERN.finditer(prose):
            key = m.group(1)
            if key in known_keys or key in targets or key in seen_in_file:
                continue
            if key.startswith(CROSSREF_PREFIXES):
                continue
            seen_in_file.add(key)
            problems.append(
                DiagnosticEvent(
                    severity=DiagnosticSeverity.ERROR,
                    category="MARKDOWN_CITATION",
                    message=f"Undefined citation key '@{key}' (not in {bib_label})",
                    code=BibtexCode.UNDEFINED_KEY,
                    file_path=rel_str,
                    fix_suggestion=(
                        f"Add an entry '@type{{{key}, ...}}' to {bib_names[0]} or "
                        "correct the citation key in the markdown."
                    ),
                )
            )
    return problems
