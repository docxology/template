"""Combined markdown preprocessing for PDF rendering."""

from __future__ import annotations

import re

import yaml
from markdown_it import MarkdownIt
from pathlib import Path
from typing import Any, NamedTuple

from infrastructure.core.logging.utils import get_logger
from infrastructure.rendering._pdf_mermaid import replace_inline_mermaid

logger = get_logger(__name__)

_FIG_PATH_REPLACEMENTS = [
    ("../../output/figures/", "../figures/"),
    ("../output/figures/", "../figures/"),
    ("output/figures/", "../figures/"),
]
_OUTPUT_FIGURES_PREFIX_RE = re.compile(r"^(?:\.\./)+output/figures/")

# Variable-depth relative figure paths (../../../figures/, ../../../../figures/,
# ...) escape the combined-markdown output directory by more levels than the
# fixed table covers (the table handles the 0-2 level forms); normalize any run
# of TWO OR MORE ../ before figures/ down to the single-level ../figures/ form
# the renderer resolves. Applied after the fixed table.
_ANY_DEPTH_FIGURES_RE = re.compile(r"(?:\.\./){2,}figures/")

_PLACEHOLDER_RE = re.compile(r"\{\{([^}]+)\}\}")
_FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n(?:---|\.\.\.)\r?\n", re.DOTALL)
_REF_DEF_RE = re.compile(
    r"^(?P<prefix>[ \t]*(?:>[ \t]*)*(?:(?:[-+*]|\d+[.)])[ \t]+)*"
    r"\[(?:[^\]\\\n]|\\.)+\]:[ \t]*(?:\r?\n[ \t]*(?:>[ \t]*)*)?<?)"
    r"(?P<dest>[^\s<>]+)",
    re.MULTILINE,
)
_HTML_IMG_TAG_RE = re.compile(r"<(?:img|source)\b[^>]*>", re.IGNORECASE)
_HTML_ATTR_RE = re.compile(
    r"""(?P<prefix>\b(?:src|srcset)\s*=\s*(?P<quote>["']))(?P<value>.*?)(?P=quote)""",
    re.IGNORECASE | re.DOTALL,
)
_INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics(?:\s*\[[^\]]*\])?\s*\{(?P<dest>[^{}\n]+)\}")

# Substitution boundary (do not merge with manuscript_injection.py):
# - This module: dotted YAML keys from flattened manuscript_vars (e.g. {{maturity.real}}).
# - manuscript_injection.py: UPPER_SNAKE project tokens from output/data/manuscript_variables.json.
# Regex patterns differ intentionally; unifying them is a separate behavior change.


class CombinedMarkdownResult(NamedTuple):
    """Result of preprocess_combined_markdown."""

    content: str
    mermaid_blocks_processed: int
    fig_paths_fixed: int
    manuscript_vars_substitutions: int


def flatten_manuscript_vars(data: Any, prefix: str = "") -> dict[str, str]:
    """Flatten nested YAML mapping to dotted keys with string values (for {{key}} substitution)."""
    flat: dict[str, str] = {}
    if isinstance(data, dict):
        for k, v in data.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                flat.update(flatten_manuscript_vars(v, key))
            elif isinstance(v, list):
                flat[key] = ", ".join(str(x) for x in v)
            elif isinstance(v, bool):
                flat[key] = str(v).lower()
            elif v is None:
                flat[key] = ""
            else:
                flat[key] = str(v)
    return flat


def substitute_manuscript_var_placeholders(content: str, flat: dict[str, str]) -> tuple[str, int]:
    """Replace ``{{name}}`` placeholders using flattened manuscript_vars.

    Handles ``{{maturity.*}}`` and ``{{verify.*}}`` summaries. Unknown keys are left unchanged.
    """
    maturity_summary = (
        f"{flat.get('maturity.real', '?')} real, "
        f"{flat.get('maturity.partial', '?')} partial, "
        f"{flat.get('maturity.aspirational', '?')} aspirational"
    )
    verify_parts = [f"{k}={flat[k]}" for k in sorted(flat) if k.startswith("verify.")]
    verify_summary = "; ".join(verify_parts) if verify_parts else "(no verify metrics in manuscript_vars)"

    n_subs = 0

    def repl(match: re.Match[str]) -> str:
        """Process repl."""
        nonlocal n_subs
        key = match.group(1).strip()
        if key == "maturity.*":
            n_subs += 1
            return maturity_summary
        if key == "verify.*":
            n_subs += 1
            return verify_summary
        if key in flat:
            n_subs += 1
            return flat[key]
        return match.group(0)

    out = _PLACEHOLDER_RE.sub(repl, content)
    return out, n_subs


def preprocess_combined_markdown(
    combined_content: str,
    manuscript_dir: Path | None = None,
) -> CombinedMarkdownResult:
    """Render Mermaid fences, normalise figure paths, and substitute variables.

    If ``manuscript_dir/manuscript_vars.yaml`` exists, ``{{dotted.key}}`` placeholders in the
    combined markdown are replaced with string values from the flattened YAML tree. Special
    keys ``{{maturity.*}}`` and ``{{verify.*}}`` expand to short summaries.

    Returns:
        CombinedMarkdownResult with processed content and counts of Mermaid renders,
        figure path fixes, and variable substitutions.
    """
    mermaid_result = replace_inline_mermaid(combined_content, manuscript_dir)
    if mermaid_result.diagrams_rendered:
        logger.info(f"✓ Rendered {mermaid_result.diagrams_rendered} Mermaid diagram block(s) into combined markdown")
    else:
        logger.debug("No Mermaid blocks rendered in combined markdown")
    normalized = normalize_combined_markdown(mermaid_result.content, manuscript_dir)
    return normalized._replace(mermaid_blocks_processed=mermaid_result.diagrams_rendered)


def _rewrite_figure_destination(destination: str) -> tuple[str, bool]:
    """Normalize a single asset destination prefix to ``../figures/``."""
    for old_prefix, new_prefix in _FIG_PATH_REPLACEMENTS:
        if destination.startswith(old_prefix):
            return new_prefix + destination[len(old_prefix) :], True
    for pattern in (_OUTPUT_FIGURES_PREFIX_RE, _ANY_DEPTH_FIGURES_RE):
        match = pattern.match(destination)
        if match is not None:
            return "../figures/" + destination[match.end() :], True
    return destination, False


def _rewrite_srcset_value(value: str) -> tuple[str, int]:
    """Rewrite figure prefixes inside an HTML ``srcset`` attribute."""
    fixed = 0
    parts: list[str] = []
    for candidate in value.split(","):
        leading = candidate[: len(candidate) - len(candidate.lstrip())]
        stripped = candidate.lstrip()
        if not stripped:
            parts.append(candidate)
            continue
        url, sep, rest = stripped.partition(" ")
        rewritten, changed = _rewrite_figure_destination(url)
        if changed:
            fixed += 1
        parts.append(f"{leading}{rewritten}{sep}{rest}")
    return ",".join(parts), fixed


def _rewrite_html_tag_attributes(tag: str) -> tuple[str, int]:
    """Rewrite figure prefixes in ``src`` / ``srcset`` attributes of an HTML tag."""
    fixed = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal fixed
        attr = match.group(0).lower()
        value = match.group("value")
        if attr.startswith("srcset"):
            rewritten, count = _rewrite_srcset_value(value)
            fixed += count
        else:
            rewritten, changed = _rewrite_figure_destination(value.strip())
            if changed:
                fixed += 1
                leading = value[: len(value) - len(value.lstrip())]
                trailing = value[len(value.rstrip()) :]
                rewritten = f"{leading}{rewritten}{trailing}"
            else:
                rewritten = value
        return f"{match.group('prefix')}{rewritten}{match.group('quote')}"

    return _HTML_ATTR_RE.sub(repl, tag), fixed


def _scan_inline_link_destination(text: str, open_paren: int) -> tuple[int, int, int] | None:
    """Locate ``(dest_start, dest_end, close_paren)`` after ``](`` or return None."""
    n = len(text)
    pos = open_paren + 1
    while pos < n and text[pos] in " \t\r\n":
        pos += 1
    if pos >= n:
        return None
    if text[pos] == "<":
        dest_start = pos + 1
        end = dest_start
        while end < n and text[end] not in ">\r\n":
            if text[end] == "\\" and end + 1 < n:
                end += 2
            else:
                end += 1
        if end >= n or text[end] != ">":
            return None
        dest_end = end
        close_pos = end + 1
    else:
        dest_start = pos
        depth = 0
        end = pos
        while end < n:
            ch = text[end]
            if ch == "\\" and end + 1 < n:
                end += 2
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            elif ch in " \t\r\n":
                break
            end += 1
        dest_end = end
        close_pos = end
    depth = 1
    in_quote: str | None = None
    scan = close_pos
    while scan < n and depth > 0:
        ch = text[scan]
        if ch == "\\" and scan + 1 < n:
            scan += 2
            continue
        if in_quote is not None:
            if ch == in_quote:
                in_quote = None
        elif ch in {'"', "'"}:
            in_quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return dest_start, dest_end, scan
        scan += 1
    return None


def _rewrite_noncode_slice(text: str, autolink_hrefs: set[str]) -> tuple[str, int]:
    """Rewrite active destinations inside a non-code Markdown slice."""
    out: list[str] = []
    pos = 0
    n = len(text)
    fixed = 0

    while pos < n:
        ch = text[pos]
        if ch == "`":
            ticks = 1
            while pos + ticks < n and text[pos + ticks] == "`":
                ticks += 1
            close = text.find("`" * ticks, pos + ticks)
            if close != -1:
                out.append(text[pos : close + ticks])
                pos = close + ticks
                continue
            out.append(text[pos : pos + ticks])
            pos += ticks
            continue

        if text.startswith("<!--", pos):
            end_comment = text.find("-->", pos + 4)
            if end_comment != -1:
                out.append(text[pos : end_comment + 3])
                pos = end_comment + 3
                continue

        if ch == "]" and pos + 1 < n and text[pos + 1] == "(":
            span = _scan_inline_link_destination(text, pos + 1)
            if span is not None:
                dest_start, dest_end, close_paren = span
                dest = text[dest_start:dest_end]
                rewritten, changed = _rewrite_figure_destination(dest)
                if changed:
                    fixed += 1
                out.append(text[pos:dest_start])
                out.append(rewritten)
                out.append(text[dest_end : close_paren + 1])
                pos = close_paren + 1
                continue

        if ch == "<":
            html_match = _HTML_IMG_TAG_RE.match(text, pos)
            if html_match is not None:
                rewritten_tag, count = _rewrite_html_tag_attributes(html_match.group(0))
                fixed += count
                out.append(rewritten_tag)
                pos = html_match.end()
                continue
            end_angle = text.find(">", pos + 1)
            if end_angle != -1:
                candidate = text[pos + 1 : end_angle]
                if candidate in autolink_hrefs:
                    rewritten, changed = _rewrite_figure_destination(candidate)
                    if changed:
                        fixed += 1
                        out.append(f"<{rewritten}>")
                        pos = end_angle + 1
                        continue

        if text.startswith("\\includegraphics", pos):
            tex_match = _INCLUDEGRAPHICS_RE.match(text, pos)
            if tex_match is not None:
                dest = tex_match.group("dest")
                rewritten, changed = _rewrite_figure_destination(dest.strip())
                if changed:
                    fixed += 1
                    leading = dest[: len(dest) - len(dest.lstrip())]
                    trailing = dest[len(dest.rstrip()) :]
                    d_start, d_end = tex_match.span("dest")
                    out.append(text[pos:d_start])
                    out.append(f"{leading}{rewritten}{trailing}")
                    out.append(text[d_end : tex_match.end()])
                    pos = tex_match.end()
                    continue

        out.append(ch)
        pos += 1

    return "".join(out), fixed


def _collect_inline_autolinks(tokens: list[Any], out: set[str]) -> None:
    """Collect autolink href targets from parsed CommonMark tokens."""
    for token in tokens:
        if token.type == "link_open" and token.markup == "autolink":
            href = token.attrGet("href")
            if isinstance(href, str) and href:
                out.add(href)
        if token.children:
            _collect_inline_autolinks(token.children, out)


def _normalize_figure_paths_in_destinations(content: str) -> tuple[str, int]:
    """Normalize figure prefixes only in Markdown destinations, HTML img tags, and \\includegraphics."""
    if "figures/" not in content:
        return content, 0

    prefix_lines = 0
    fm = _FRONTMATTER_RE.match(content)
    if fm is not None:
        prefix_lines = content[: fm.end()].count("\n")

    lines = content.splitlines(keepends=True)
    env: dict[str, Any] = {}
    tokens = MarkdownIt("commonmark").parse(content, env)

    autolink_hrefs: set[str] = set()
    active_ranges: list[tuple[int, int]] = []
    for token in tokens:
        if token.type in {"inline", "html_block"} and token.map is not None:
            start, end = token.map
            if end > prefix_lines:
                active_ranges.append((max(start, prefix_lines), end))
            if token.children:
                _collect_inline_autolinks(token.children, autolink_hrefs)

    ref_ranges: list[tuple[int, int]] = []
    for ref in (env.get("references") or {}).values():
        ref_map = ref.get("map")
        if isinstance(ref_map, list) and len(ref_map) == 2:
            start, end = int(ref_map[0]), int(ref_map[1])
            if end > prefix_lines:
                ref_ranges.append((max(start, prefix_lines), end))

    total_fixed = 0
    for start, end in sorted(set(ref_ranges)):
        slice_text = "".join(lines[start:end])

        def _ref_repl(match: re.Match[str]) -> str:
            nonlocal total_fixed
            rewritten, changed = _rewrite_figure_destination(match.group("dest"))
            if changed:
                total_fixed += 1
            return f"{match.group('prefix')}{rewritten}"

        updated = _REF_DEF_RE.sub(_ref_repl, slice_text)
        lines[start:end] = updated.splitlines(keepends=True)

    merged: list[tuple[int, int]] = []
    for start, end in sorted(active_ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    for start, end in merged:
        slice_text = "".join(lines[start:end])
        updated, count = _rewrite_noncode_slice(slice_text, autolink_hrefs)
        if count:
            total_fixed += count
            lines[start:end] = updated.splitlines(keepends=True)

    return "".join(lines), total_fixed


def normalize_combined_markdown(content: str, manuscript_dir: Path | None) -> CombinedMarkdownResult:
    """Normalize shared figure paths and variables after format-specific Mermaid replacement."""
    content, n_fig_paths = _normalize_figure_paths_in_destinations(content)
    if n_fig_paths:
        logger.info(f"✓ Normalised {n_fig_paths} figure path(s) to ../figures/ in combined markdown")

    n_vars = 0
    if manuscript_dir is not None:
        vars_path = manuscript_dir / "manuscript_vars.yaml"
        if vars_path.is_file():
            try:
                raw = yaml.safe_load(vars_path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as e:
                logger.warning("Could not load manuscript_vars.yaml for placeholder substitution: %s", e)
            else:
                if raw is None:
                    raw = {}
                if isinstance(raw, dict):
                    flat = flatten_manuscript_vars(raw)

                    # Augment with synthetic variables if present
                    if isinstance(raw.get("topics"), dict):
                        topics_dict = raw["topics"]
                        flat["total_topics"] = str(len(topics_dict))
                        # Build synthetic topic data dynamically
                        for topic_id, topic_data in topics_dict.items():
                            if isinstance(topic_data, dict):
                                # lean_chars derived from lean_sketch
                                sketch = topic_data.get("lean_sketch", "")
                                flat[f"topics.{topic_id}.lean_chars"] = str(len(sketch))

                                # Update maturity display string and icon based on mathlib_status
                                ml_status = topic_data.get("mathlib_status", "")
                                if ml_status == "real":
                                    flat[f"topics.{topic_id}.maturity"] = "real"
                                    flat[f"topics.{topic_id}.maturity_icon"] = "✅"
                                elif ml_status == "partial":
                                    flat[f"topics.{topic_id}.maturity"] = "partial"
                                    flat[f"topics.{topic_id}.maturity_icon"] = "🔶"
                                elif ml_status == "aspirational":
                                    flat[f"topics.{topic_id}.maturity"] = "aspirational"
                                    flat[f"topics.{topic_id}.maturity_icon"] = "🔷"

                    if isinstance(raw.get("areas"), dict):
                        areas_dict = raw["areas"]
                        flat["total_areas"] = str(len(areas_dict))

                    content, n_vars = substitute_manuscript_var_placeholders(content, flat)
                    if n_vars:
                        logger.info(
                            "✓ Substituted %s manuscript_vars placeholder(s) from %s",
                            n_vars,
                            vars_path.name,
                        )
                else:
                    logger.warning("manuscript_vars.yaml root must be a mapping; skipping placeholder substitution")

    return CombinedMarkdownResult(content, 0, n_fig_paths, n_vars)
