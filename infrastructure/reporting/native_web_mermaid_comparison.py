"""Hold and independently replay the authored comparison AST for Web Mermaid."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import yaml

from infrastructure.rendering._paper_frontmatter import declared_frontmatter
from infrastructure.rendering._web_markdown_preprocess import html_safe_markdown
from infrastructure.rendering._web_mermaid_source import web_mermaid_parser_arguments
from infrastructure.rendering._web_source_context import compose_web_source_context
from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool
from infrastructure.reporting.native_format_portable_custody import producer_path
from infrastructure.reporting.native_web_mermaid_semantic_source import WebSemanticInput, authored_mermaid_comparison
from infrastructure.validation.output.render_formats import render_config_manuscript_dir

if TYPE_CHECKING:
    from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

WEB_BODY_SCHEMA = "template-native-semantic-source-observation-web-v4"
COMPARISON_SCHEMA = "template-native-html-mermaid-source-comparison-v1"
_INPUT = "authored-context.md"
_PROJECTION = "authored-comparison.md"
_DIRECTORY = "semantic-web-mermaid"
_PURPOSES = ("web-authored-markdown", "web-authored-positioned", "web-authored-comparison")
_FIELDS = {"schema_version", "writer", "input", "comparison", "ast", "tools"}


class WebComparison(NamedTuple):
    """Full authored parses before and after the authenticated raster substitutions."""

    authored: bytes
    comparison: bytes
    occurrences: tuple[dict[str, Any], ...]


def _binding(item: ArtifactSnapshot) -> dict[str, str]:
    return {"path": item.relative, "sha256": item.sha256}


def authored_context(
    root: Path,
    scope: str,
    sources: tuple[tuple[str, bytes], ...],
    web: WebSemanticInput,
    reader: SnapshotReader,
) -> bytes:
    """Use the exact unprocessed context chosen by the authenticated Web writer."""
    config = render_config_manuscript_dir(root / "projects" / scope) / "config.yaml"
    settings = yaml.safe_load(reader.read(config.relative_to(root).as_posix()).content)
    if settings is not None and not isinstance(settings, dict):
        raise ValueError("Web Mermaid authored source config is not a mapping")
    context = compose_web_source_context(tuple(data for _, data in sources), len(declared_frontmatter(settings)))
    if html_safe_markdown(context, render_citations=False).encode() != web.canonical.content:
        raise ValueError("Web Mermaid authored context differs from its entire genuine canonical writer input")
    return context.encode()


def _held_stdout(
    tool: dict[str, Any],
    held: ArtifactSnapshot,
    actual_input: Path,
    reader: SnapshotReader,
) -> ArtifactSnapshot:
    native = _file(tool["native_process_artifact"], reader).json_object()
    before = native.get("stdin_input_before", {})
    raw = tool["raw_stdout"]
    ast = _file({key: raw[key] for key in ("path", "sha256")}, reader)
    if (
        tool["cwd"] != str(actual_input.parent)
        or before.get("path") != str(actual_input)
        or before.get("sha256") != held.sha256
        or before.get("bytes") != len(held.content)
        or before != native.get("stdin_input_after")
        or raw["bytes"] != len(ast.content)
    ):
        raise ValueError("Web Mermaid comparison changed its exact observed Pandoc stdin/stdout")
    return ast


def observe_web_mermaid_comparison(
    root: Path,
    directory: Path,
    content: bytes,
    web: WebSemanticInput,
    reader: SnapshotReader,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
) -> tuple[WebComparison, dict[str, Any]]:
    """Retain both real source parsers and the separate authored comparison parse."""
    from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime

    runtime = CitationRuntime(root, directory / _DIRECTORY, env=env, deadline=deadline, run_id=run_id)
    input_path = runtime.freeze(_INPUT, content)
    source = reader.read(input_path.relative_to(root).as_posix())
    markdown, positioned = web_mermaid_parser_arguments()

    def parse(held: ArtifactSnapshot, arguments: tuple[str, ...], purpose: str) -> ArtifactSnapshot:
        runtime.tool("pandoc", list(arguments), purpose, stdin_path=held.path)
        tool = _tool(runtime.tools[-1], reader, run_id, "pandoc", purpose, list(arguments))
        if (tool["executable"], tool["executable_sha256"]) != web.pandoc_identity:
            raise ValueError("Web Mermaid authored comparison used different Pandoc bytes from the actual writer")
        return _held_stdout(tool, held, held.path, reader)

    first = parse(source, markdown, _PURPOSES[0])
    second = parse(source, positioned, _PURPOSES[1])
    comparison = authored_mermaid_comparison(content.decode(), first.content, second.content, web).encode()
    comparison_path = runtime.freeze(_PROJECTION, comparison)
    selected = reader.read(comparison_path.relative_to(root).as_posix())
    ast = parse(selected, markdown, _PURPOSES[2])
    runtime.unchanged()
    if not reader.unchanged():
        raise ValueError("Web Mermaid authored comparison inputs changed during observation")
    return WebComparison(first.content, ast.content, web.occurrences), {
        "schema_version": COMPARISON_SCHEMA,
        "writer": web.binding(),
        "input": _binding(source),
        "comparison": _binding(selected),
        "ast": _binding(ast),
        "tools": list(runtime.tools),
    }


def replay_web_mermaid_comparison(
    root: Path,
    directory: Path,
    content: bytes,
    web: WebSemanticInput,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    custody: dict[str, str],
    env: dict[str, str],
    deadline: float,
) -> WebComparison:
    """Verify the original comparison, then independently parse its whole input."""
    from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader

    if (
        not isinstance(raw, dict)
        or set(raw) != _FIELDS
        or raw["schema_version"] != COMPARISON_SCHEMA
        or raw["writer"] != web.binding()
        or not isinstance(raw["tools"], list)
        or len(raw["tools"]) != 3
    ):
        raise ValueError("Web Mermaid comparison does not bind its actual render-stage source and three parses")
    source, comparison = (_file(raw[key], reader) for key in ("input", "comparison"))
    if (
        source.path != directory / _DIRECTORY / _INPUT
        or source.content != content
        or (comparison.path != directory / _DIRECTORY / _PROJECTION)
    ):
        raise ValueError("Web Mermaid comparison does not retain its exact original authored context")
    markdown, positioned = web_mermaid_parser_arguments()
    observed = []
    for item, arguments, purpose, held in zip(
        raw["tools"],
        (markdown, positioned, markdown),
        _PURPOSES,
        (source, source, comparison),
        strict=True,
    ):
        tool = _tool(item, reader, run_id, "pandoc", purpose, list(arguments))
        if (tool["executable"], tool["executable_sha256"]) != web.pandoc_identity:
            raise ValueError("Web Mermaid comparison used a different original Pandoc executable")
        observed.append(_held_stdout(tool, held, producer_path(custody, root, held.path), reader))
    expected = authored_mermaid_comparison(content.decode(), observed[0].content, observed[1].content, web).encode()
    if expected != comparison.content or _binding(observed[2]) != raw["ast"]:
        raise ValueError("Web Mermaid comparison changed its independently identified authored figure substitutions")
    with current_pandoc_reader(
        root, reader, env=env, deadline=deadline, purpose="html-web-mermaid-comparison"
    ) as current:
        local = current.runtime.freeze(_INPUT, content)
        current_source = current.reader.read(local.relative_to(root).as_posix())
        fresh = [
            _held_stdout(
                current.tool("pandoc", list(arguments), purpose, stdin_path=local),
                current_source,
                local,
                current.reader,
            ).content
            for arguments, purpose in zip((markdown, positioned), _PURPOSES[:2], strict=True)
        ]
        independent = authored_mermaid_comparison(content.decode(), fresh[0], fresh[1], web).encode()
        if fresh[0] != observed[0].content or independent != expected:
            raise ValueError("independent Web Mermaid parser derived different authored substitutions")
        local_projection = current.runtime.freeze(_PROJECTION, independent)
        current_projection = current.reader.read(local_projection.relative_to(root).as_posix())
        output = current.tool("pandoc", list(markdown), _PURPOSES[2], stdin_path=local_projection)
        if _held_stdout(output, current_projection, local_projection, current.reader).content != observed[2].content:
            raise ValueError("independent Web Mermaid comparison AST differs from actual original observation")
    if not reader.unchanged():
        raise ValueError("Web Mermaid comparison sources changed during independent replay")
    return WebComparison(observed[0].content, observed[2].content, web.occurrences)
