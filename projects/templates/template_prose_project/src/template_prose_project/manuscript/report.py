"""Assemble the final review report (markdown).

The report is structured as a series of Markdown sections:

1. **Title and top-line counts** — files, words, sentences, paragraphs,
   weighted-average readability scores, unique citation keys.
2. **Checks table** — one row per :class:`~src.pipeline.CheckResult`;
   a ✅/❌ emoji and the check message.
3. **Per-file metrics table** (optional, controlled by ``include_per_file_table``)
   — word count, sentence count, FRE, FKGL, Fog, citations, hedges, passives.
4. **Outline** (optional, controlled by ``include_outline``) — heading
   structure per file.
5. **Quality flags** (optional, controlled by ``include_quality_flags``) —
   files with long sentences, passive-voice candidates, or hedge words.

The only public entry point is :func:`write_review_report`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from ..pipeline import CheckResult
from ..pipeline.prose_facade import ManuscriptReportLike, render_outline


def _table_cell(value: str) -> str:
    """Keep text on one row and escape pipes, including those inside code spans."""
    # Double preceding backslashes so the final escape always belongs to the pipe.
    return re.sub(r"(\\*)\|", r"\1\1\\|", " ".join(value.splitlines()))


def write_review_report(
    output_path: Path | str,
    *,
    title: str,
    manuscript_report: ManuscriptReportLike,
    checks: Iterable[CheckResult],
    include_per_file_table: bool = True,
    include_outline: bool = True,
    include_quality_flags: bool = True,
) -> Path:
    """Write a markdown review report and return its path.

    Args:
        output_path: Destination for the report.  Parent directories are
            created automatically.
        title: Report heading (typically ``config.title``).
        manuscript_report: Aggregated analysis produced by
            :func:`infrastructure.prose.analyze_manuscript`.
        checks: Iterable of :class:`~src.pipeline.CheckResult` objects.
            Consumed once (converted to a list internally).
        include_per_file_table: When ``True`` and the manuscript has at least
            one file, append a per-file metrics table.
        include_outline: When ``True`` and the manuscript has at least one
            file, append a heading-outline section.
        include_quality_flags: When ``True``, append a quality-flags section
            listing long sentences, passive-voice candidates, and hedge words
            for every file that has at least one flag.

    Returns:
        The resolved :class:`~pathlib.Path` of the written report.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    checks = list(checks)
    all_passed = all(c.passed for c in checks)

    lines: list[str] = []
    lines.append(f"# {title}")
    lines.append("")
    lines.append(
        f"_Files:_ **{len(manuscript_report.files)}** · "
        f"_words:_ **{manuscript_report.total_words}** · "
        f"_sentences:_ **{manuscript_report.total_sentences}** · "
        f"_paragraphs:_ **{manuscript_report.total_paragraphs}**"
    )
    lines.append("")
    lines.append(
        f"_Avg FRE:_ {manuscript_report.avg_flesch_reading_ease} · "
        f"_avg FKGL:_ {manuscript_report.avg_flesch_kincaid_grade} · "
        f"_avg Gunning Fog:_ {manuscript_report.avg_gunning_fog} · "
        f"_unique citation keys:_ {len(manuscript_report.citation_keys)}"
    )
    lines.append("")

    lines.append(f"## Checks {'✅' if all_passed else '⚠️'}")
    lines.append("")
    lines.append("| Check | Result | Detail |")
    lines.append("|---|---|---|")
    for c in checks:
        emoji = "✅" if c.passed else "❌"
        lines.append(f"| `{_table_cell(c.name)}` | {emoji} | {_table_cell(c.message)} |")
    lines.append("")

    if include_per_file_table and manuscript_report.files:
        lines.append("## Per-file metrics")
        lines.append("")
        lines.append("| File | Words | Sentences | FRE | FKGL | Fog | Citations | Hedges | Passives |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for f in manuscript_report.files:
            m = f.metrics
            q = f.quality
            lines.append(
                f"| `{_table_cell(f.name)}` | {m.word_count} | {m.sentence_count} | "
                f"{m.flesch_reading_ease} | {m.flesch_kincaid_grade} | "
                f"{m.gunning_fog} | {q.citation_count} | "
                f"{q.hedge_count} | {q.passive_count} |"
            )
        lines.append("")

    if include_outline and manuscript_report.files:
        lines.append("## Outline")
        lines.append("")
        for f in manuscript_report.files:
            lines.append(f"### `{f.name}`")
            lines.append("")
            outline_text = render_outline(f.structure)
            if outline_text:
                lines.append(outline_text)
            else:
                lines.append("_(no headings)_")
            lines.append("")

    if include_quality_flags:
        flagged = []
        for f in manuscript_report.files:
            q = f.quality
            if (q.long_sentence_count or q.passive_count or q.hedge_count) and q.word_count:
                flagged.append((f.name, q))
        if flagged:
            lines.append("## Quality flags")
            lines.append("")
            for name, q in flagged:
                lines.append(f"### `{name}`")
                lines.append("")
                if q.long_sentence_count:
                    lines.append(f"- {q.long_sentence_count} long sentence(s)")
                if q.passive_count:
                    lines.append(f"- {q.passive_count} potential passive-voice sentence(s)")
                if q.hedge_count:
                    lines.append(f"- {q.hedge_count} hedge word(s): " + ", ".join(sorted(set(q.hedge_words))[:10]))
                lines.append("")

    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out
