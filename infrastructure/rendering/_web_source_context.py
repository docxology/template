"""Deterministic source boundaries and exact slices of canonical Pandoc HTML.

These markers carry ownership only. Pandoc's actual whole-document filters own
all numbering and citation semantics; no HTML labels or references are inferred.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from html.parser import HTMLParser

from markdown_it import MarkdownIt

from infrastructure.core.exceptions import RenderingError
from infrastructure.rendering._paper_frontmatter import compose_frontmatter
from infrastructure.rendering._web_postprocess import _HTML_ATTRIBUTE_TOKEN_RE, deployed_figure_path
from infrastructure.rendering.manuscript_hydration_replay import combine_held_manuscripts

WEB_SOURCE_ALGORITHM = "web-renderer-source-context-v3"
WEB_PAPER_SOURCE_ALGORITHM = "web-renderer-paper-source-context-v3"
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
_EXTRA_RAW_TEXT = frozenset({"textarea", "title", "xmp", "iframe", "noembed", "noframes", "plaintext"})


def web_section_filename(source_file: Path, manuscript_dir: Path) -> str:
    """Bind nested and sanitized HTML paths to the complete source identity."""
    source = Path(os.path.abspath(source_file))
    manuscript = Path(os.path.abspath(manuscript_dir))
    try:
        identity = source.relative_to(manuscript)
        nested = len(identity.parts) > 1
    except ValueError:
        identity = source
        nested = True
    parent_name = source.parent.name
    raw_stem = f"{parent_name}__{source.stem}" if parent_name else source.stem
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_stem).strip("-._") or "section"
    if nested or safe_stem != raw_stem:
        # The reserved separator cannot occur in an unhashed safe name.
        digest = hashlib.sha256(identity.as_posix().encode("utf-8")).hexdigest()
        safe_stem = f"{safe_stem[:160]}~{digest}"
    return f"{safe_stem}.html"


def source_context_tokens(bodies: tuple[bytes, ...]) -> tuple[tuple[str, str], ...]:
    """Bind ordinal ownership to the complete ordered bytes, not filenames/IDs."""
    digest = hashlib.sha256()
    for body in bodies:
        digest.update(len(body).to_bytes(8, "big"))
        digest.update(body)
    prefix = "template-web-source-" + digest.hexdigest() + "-"
    if any(prefix.encode() in body for body in bodies):
        raise RenderingError("Manuscript collides with its reserved web source boundary namespace")
    return tuple((f"{prefix}{index}-start", f"{prefix}{index}-end") for index in range(len(bodies)))


_FIGURE_PREFIX = re.compile(r"\]\([ \t]*(?:\n[ \t]*)?<?(?P<root>(?:(?:\.\./)*output/|(?:\.\./){2,})figures/)")


# Pandoc treats these as opaque, whereas CommonMark can see images inside.
_OPAQUE = re.compile(
    r"\A---[ \t]*\n(?![ \t]*\n).*?\n(?:---|\.\.\.)[ \t]*(?=\n|\Z)"
    r"|(?<![\\`])(?:\\\\)*(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"
    r"|\\begin\{(?P<env>[A-Za-z@]+\*?)\}"
    r".*?\\end\{(?P=env)\}"
    r"|\\verb\*?(?P<delimiter>[^\sA-Za-z])[^\n]*?(?P=delimiter)"
    r"|\\\[.*?\\\]|\\\(.*?\\\)"
    r"|(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$(?!\s)(?:\\.|[^$\\\n])*?(?<!\s)\$(?!\d)"
    r"|<!--.*?-->|(?i:<(?P<tag>pre|script|style|textarea)\b[^>]*>.*?</(?P=tag)>)",
    re.DOTALL,
)
_BARE_IMAGE_SPACES = re.compile(
    r"""(?:[^()<>\n]|\([^()<>\n]*\))*?\.(?:png|jpe?g|svg|pdf|webp|gif)(?=\s*(?:\)|["']|\())""", re.IGNORECASE
)
_TEX_DEFINITION = re.compile(
    r"\\(?:newcommand|renewcommand|providecommand|DeclareRobustCommand)\*?\s*"
    r"(?:\{\s*\\[A-Za-z@]+\s*\}|\\[A-Za-z@]+)(?:\s*\[[^\]\n]*\]){0,2}\s*\{"
    r"|\\(?:[a-zA-Z@]+)\*?(?:\[[^\]\n]*\])*\{"
    r"|\\(?:[egx]?def)\s*\\[A-Za-z@]+[^{\n]*\{"
)


def _hide_macro_images(text: str, marker: str) -> str:
    """Protect braced TeX arguments, including nested macro definitions."""
    pieces: list[str] = []
    offset = 0
    for match in _TEX_DEFINITION.finditer(text):
        if match.start() < offset:
            continue
        depth = 1
        end = match.end()
        while end < len(text) and depth:
            char = text[end]
            end += 1
            if char == "\\" and end < len(text):
                end += 1
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
        if depth:
            break
        pieces.append(text[offset : match.end()])
        pieces.append(text[match.end() : end].replace(marker, "literal-figure-"))
        offset = end
    return "".join(pieces) + text[offset:]


def _web_figure_destinations(text: str) -> str:
    """Rebase inline images only, leaving examples, prose and links byte-exact.

    Parse a marked copy so repeated targets in fenced code and real figures
    can be distinguished. Replace only the directory prefix in the original
    string. Titles, escapes, attributes and percent encoding belong to Pandoc.
    """
    matches = list(_FIGURE_PREFIX.finditer(text))
    if not matches:
        return text
    marker = "web-figure-"
    while marker in text:
        marker += "x"
    replacements = {f"{marker}{m.start()}/": m for m in matches}

    # Mark just the candidate destinations. Pandoc accepts unquoted spaces in
    # paths. Escape them in the parser copy only, never in the emitted text.
    parts: list[str] = []
    cursor = 0
    for label, match in replacements.items():
        parts.extend((text[cursor : match.start("root")], label))
        cursor = match.end("root")
        if not match[0].removesuffix(match["root"]).endswith("<"):
            path = _BARE_IMAGE_SPACES.match(text, cursor)
            if path is not None:
                parts.append(path[0].replace(" ", "%20"))
                cursor = path.end()
    parts.append(text[cursor:])
    marked = "".join(parts)
    images: list[re.Match[str]] = []

    def hide(value: re.Match[str]) -> str:
        return value[0].replace(marker, "literal-figure-")

    marked = _hide_macro_images(_OPAQUE.sub(hide, marked), marker)
    # In the parser copy, give a footnote the same four-column continuation
    # as a list item. Deeper code stays literal. Keep normal reference parsing
    # so image-like examples inside link titles are not treated as figures.
    marked = re.sub(r"(?m)^ {0,3}\[\^[^\]\s]+\]:[ \t]*", "-   ", marked)
    parser = MarkdownIt("commonmark").disable("html_block")
    for token in parser.parse(marked):
        for child in token.children or ():
            if child.type == "image":
                root = str(child.attrGet("src")).partition("/")[0] + "/"
                if root in replacements:
                    images.append(replacements[root])
    chunks: list[str] = []
    offset = 0
    for match in images:
        chunks.append(text[offset : match.start("root")])
        chunks.append(deployed_figure_path(match["root"]))
        offset = match.end("root")
    chunks.append(text[offset:])
    return "".join(chunks)


def compose_web_source_context(
    bodies: tuple[bytes, ...],
    frontmatter_count: int = 0,
    *,
    boundary_bodies: tuple[bytes, ...] | None = None,
    rebase_figures: bool = True,
) -> str:
    """Frame every source while retaining Pandoc's whole-document YAML metadata.

    Raw HTML comments survive formalism, Crossref and citeproc without adding
    containers to their AST. Frontmatter keeps its original enclosing layout.
    """
    if (
        not bodies
        or not 0 <= frontmatter_count <= len(bodies)
        or not any(body.strip().removeprefix(b"\xef\xbb\xbf") for body in bodies)
    ):
        raise RenderingError("Web source context requires a complete nonempty ordered manuscript")
    if boundary_bodies is not None and len(boundary_bodies) != len(bodies):
        raise RenderingError("Web source context annotation changed its complete input roster")
    tokens = source_context_tokens(bodies if boundary_bodies is None else boundary_bodies)
    annotated = []
    for body, (start, end) in zip(bodies, tokens, strict=True):
        text = body.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        if rebase_figures:
            text = _web_figure_destinations(text)
        prefix = f"```{{=html}}\n<!--{start}-->\n```\n\n"
        annotated.append((prefix + text.rstrip() + f"\n\n```{{=html}}\n<!--{end}-->\n```\n").encode())
    held = tuple(annotated)
    if frontmatter_count:
        return compose_frontmatter(held, frontmatter_count, "\n---\n\n")
    return combine_held_manuscripts(held, separator="\n---\n\n").decode()


class _SourceDocument(HTMLParser):
    """Locate only real body/boundary tokens; never reserialize authored HTML."""

    def __init__(self, content: str, tokens: tuple[tuple[str, str], ...]) -> None:
        super().__init__(convert_charrefs=False)
        self.expected = {token for pair in tokens for token in pair}
        self.markers: dict[str, tuple[int, int, tuple[tuple[str, str], ...]]] = {}
        self.stack: list[tuple[str, str]] = []
        self.template_depth = 0
        self.body_start: int | None = None
        self.body_end: int | None = None
        self.lines = [0]
        self.lines.extend(index + 1 for index, character in enumerate(content) if character == "\n")
        self.feed(content)
        self.close()

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = self.get_starttag_text()
        if raw is None:
            raise RenderingError("Canonical HTML element has no original start tag")
        if tag in _EXTRA_RAW_TEXT:
            self.set_cdata_mode(tag)
        if tag == "template":
            self.template_depth += 1
        if tag == "body" and not self.template_depth:
            if self.body_start is not None:
                raise RenderingError("Canonical HTML has multiple body elements")
            self.body_start = self._offset() + len(raw)
            self.stack = []
        elif self.body_start is not None and self.body_end is None and tag not in _VOID:
            self.stack.append((tag, raw))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # HTML's self-closing flag does not close nonvoid elements, notably template.
        self.handle_starttag(tag, attrs)
        if tag in {"script", "style"}:
            self.set_cdata_mode(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "template" and self.template_depth:
            self.template_depth -= 1
        if self.body_start is None or self.body_end is not None:
            return
        if tag == "body" and not self.template_depth:
            self.body_end = self._offset()
        else:
            for index in range(len(self.stack) - 1, -1, -1):
                if self.stack[index][0] == tag:
                    del self.stack[index:]
                    break
                if self.stack[index][0] == "template":
                    break

    def handle_comment(self, data: str) -> None:
        if data not in self.expected or self.template_depth:
            return
        if self.body_start is None or self.body_end is not None or data in self.markers:
            raise RenderingError("Canonical HTML has an invalid or repeated source boundary")
        offset = self._offset()
        self.markers[data] = (offset, offset + len(data) + 7, tuple(self.stack))


def _reopen_ancestor(tag: str, raw: str) -> str:
    """Retain layout, not a second ownership claim for an ancestor's anchor."""
    removals = [
        (match.start(), match.end())
        for match in _HTML_ATTRIBUTE_TOKEN_RE.finditer(raw, len(tag) + 1)
        if match.group("name").lower() == "id" or (tag == "a" and match.group("name").lower() == "name")
    ]
    for first, last in reversed(removals):
        raw = raw[:first] + raw[last:]
    return raw


def split_canonical_html(
    content: str, bodies: tuple[bytes, ...], *, byte_limit: int | None = None
) -> tuple[str, tuple[str, ...]]:
    """Return marker-free index and source-owned pages with the identical shell.

    Generated title/TOC content, bibliography and footnotes stay in index;
    the existing exact fragment router supplies their cross-page destinations.
    Ancestor markup is retained for authored raw HTML and paper frontmatter.
    Script, code and template contents are copied unchanged, not interpreted as
    boundaries. Missing/changed boundaries fail closed rather than guessing.
    """
    tokens = source_context_tokens(bodies)
    document = _SourceDocument(content, tokens)
    if document.body_start is None or document.body_end is None:
        raise RenderingError("Canonical HTML lacks a complete body")
    expected = [token for pair in tokens for token in pair]
    if set(document.markers) != set(expected):
        raise RenderingError("Canonical HTML did not retain every ordered source boundary")
    ordered = [document.markers[token] for token in expected]
    if any(left[1] > right[0] for left, right in zip(ordered, ordered[1:])):
        raise RenderingError("Canonical HTML reordered source boundaries")
    parts = []
    cursor = 0
    for first, last, _ in ordered:
        parts.append(content[cursor:first])
        cursor = last
    parts.append(content[cursor:])
    combined = "".join(parts)

    prefix, suffix = content[: document.body_start], content[document.body_end :]
    remaining = None if byte_limit is None else byte_limit - len(combined.encode())
    if remaining is not None and remaining < 0:
        raise RenderingError("Untrusted HTML publication exceeds its aggregate byte budget")
    shell_bytes = 0 if remaining is None else len(prefix.encode()) + len(suffix.encode())
    pages = []
    for start, end in tokens:
        first, ancestors = document.markers[start][1], document.markers[start][2]
        last, _, closing = document.markers[end]
        opening = "".join(_reopen_ancestor(tag, raw) for tag, raw in ancestors)
        inner = content[first:last]
        closing_tags = "".join(f"</{tag}>" for tag, _ in reversed(closing))
        if remaining is not None:
            remaining -= shell_bytes + len(opening.encode()) + len(inner.encode()) + len(closing_tags.encode())
            if remaining < 0:
                raise RenderingError("Untrusted HTML publication exceeds its aggregate byte budget")
        pages.append(prefix + opening + inner + closing_tags + suffix)
    return combined, tuple(pages)


def project_source_context_ast(ast: bytes, bodies: tuple[bytes, ...], source_index: int | None = None) -> bytes:
    """Select exact ordered RawBlock boundaries in the real resolved AST.

    This projection never resolves a citation or reconstructs a text label. The
    complete parser result remains the custody record; the selected blocks carry
    their original attributes, citation structures and globally resolved values.
    """
    if source_index is not None and not 0 <= source_index < len(bodies):
        raise RenderingError("Source AST projection has an invalid source ordinal")
    document = json.loads(ast)
    tokens = source_context_tokens(bodies)
    expected = [token for pair in tokens for token in pair]
    markers = {f"<!--{token}-->": token for token in expected}
    seen = []
    selected = []
    current: int | None = None
    for block in document["blocks"]:
        raw = block.get("c")
        token = (
            markers.get(raw[1].strip())
            if block.get("t") == "RawBlock" and isinstance(raw, list) and raw[0] == "html"
            else None
        )
        if token is not None:
            seen.append(token)
            if token.endswith("-start"):
                current = next(index for index, pair in enumerate(tokens) if pair[0] == token)
            else:
                current = None
        elif source_index is None or current == source_index:
            selected.append(block)
    if seen != expected:
        raise RenderingError("Resolved source AST did not retain every ordered ownership boundary")
    document["blocks"] = selected
    if source_index is not None and source_index:
        # Only the first source owns whole-document YAML metadata.
        document["meta"] = {}
    return json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
