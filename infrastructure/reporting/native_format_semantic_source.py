"""Actual bounded source parsing for independent HTML semantic obligations."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_content_contracts import (
    SemanticContentContract,
    semantic_content_contract_from_ast,
)
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader
from infrastructure.rendering.manuscript_composition import COMPOSITION_RELATIVE_PATH, read_manuscript_composition
from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
from infrastructure.validation.output.render_formats import render_config_manuscript_dir
from infrastructure.validation.publication.rendered_provenance import validate_current_rendered_provenance
from infrastructure.rendering._combined_exports import combined_source_files
from infrastructure.rendering._paper_frontmatter import admit_paper_layout
from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast

if TYPE_CHECKING:
    from infrastructure.reporting.native_html_parse_cohort import HTMLParsePage

BODY_SCHEMA = "template-native-semantic-source-observation-v3"


def web_context_rebases_figures(algorithm: str, frontmatter_count: int) -> bool:
    """Select the recorded plain or paper writer. Never try a second algorithm."""
    if frontmatter_count:
        if algorithm == "web-renderer-paper-source-context-v3":
            return True
        if algorithm in (
            "web-renderer-paper-source-context-v2",
            "web-renderer-paper-frontmatter-v1",
            "shared-paper-frontmatter-markdown-v1",
        ):
            return False
    else:
        if algorithm == "web-renderer-source-context-v3":
            return True
        if algorithm in ("web-renderer-source-context-v2", "web-renderer-combine-v1", "shared-combined-markdown-v1"):
            return False
    raise ValueError("Web composition algorithm does not match the source partition")


def semantic_web_context(
    reader: SnapshotReader,
    scope: str,
    sources: tuple[tuple[str, bytes], ...],
    frontmatter_count: int,
) -> tuple[bytes, bytes]:
    """Bind authored and HTML-safe contexts to the same held composition."""
    from infrastructure.rendering._web_markdown_preprocess import html_safe_markdown

    prefix = f"projects/{scope}/"
    held = reader.read(prefix + COMPOSITION_RELATIVE_PATH.as_posix())
    receipt = read_manuscript_composition(held.path)
    if (
        receipt.project != scope
        or receipt.to_dict() != held.json_object()
        or len(receipt.ordered_inputs) != len(sources)
        or any(
            (prefix + row.path, row.size_bytes, row.sha256) != (name, len(data), hashlib.sha256(data).hexdigest())
            for row, (name, data) in zip(receipt.ordered_inputs, sources, strict=True)
        )
    ):
        raise ValueError("Web composition differs from the held Source inputs")
    context = compose_web_source_context(
        tuple(data for _, data in sources),
        frontmatter_count,
        rebase_figures=web_context_rebases_figures(receipt.algorithm, frontmatter_count),
    )
    content = html_safe_markdown(context, render_citations=False).encode()
    # Legacy v1 exports do not store ownership markers in their combined bytes.
    if not receipt.algorithm.endswith("-v1") and (
        len(content) != receipt.combined_size_bytes
        or hashlib.sha256(content).hexdigest() != receipt.combined_sha256
        or reader.read(prefix + receipt.combined_path).content != content
    ):
        raise ValueError("Web context differs from its recorded composition")
    return context.encode(), content


def semantic_source_plan(
    root: Path, scope: str, artifact: NativeArtifact, reader: SnapshotReader
) -> tuple[bytes, tuple[tuple[str, bytes], ...], tuple[tuple[str, bytes], ...]]:
    """Rebuild exact source transforms and ordering from current consumed bytes."""
    from infrastructure.rendering._bibliography import resolve_bibliography

    if artifact.format != "html" or not validate_current_rendered_provenance(root, scope).valid:
        raise ValueError("HTML semantics requires actual current consumed hydration")
    reader.read(f"projects/{scope}/manuscript/config.yaml")
    manuscript = render_config_manuscript_dir(root / "projects" / scope)
    config = manuscript / "config.yaml"
    if config.is_file():
        reader.read(config.relative_to(root).as_posix())
    layout = admit_paper_layout(manuscript, tuple(combined_source_files(discover_manuscript_files(manuscript))))
    paths = list(layout.complete)
    if not paths:
        raise ValueError("source-owned HTML artifact has no consumed source")
    sources = tuple(
        (item.relative, item.content) for item in (reader.read(path.relative_to(root).as_posix()) for path in paths)
    )
    _, content = semantic_web_context(reader, scope, sources, len(layout.frontmatter))
    bibliographies = tuple(
        (item.relative, item.content)
        for item in (reader.read(path.relative_to(root).as_posix()) for path in resolve_bibliography(manuscript))
    )
    if not reader.unchanged():
        raise ValueError("consumed semantic sources changed during reconstruction")
    return content, sources, bibliographies


def semantic_source_index(
    root: Path, scope: str, artifact: NativeArtifact, sources: tuple[tuple[str, bytes], ...]
) -> int | None:
    """Bind a split artifact to one exact source in the complete context."""
    if not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        return None
    name = artifact.id.removeprefix("section:").removesuffix(":html")
    expected = (render_config_manuscript_dir(root / "projects" / scope) / name).relative_to(root).as_posix()
    matches = [index for index, (path, _) in enumerate(sources) if path == expected]
    if len(matches) != 1:
        raise ValueError("section identity requires one exact source-relative manuscript")
    return matches[0]


def semantic_owned_sources(
    root: Path, scope: str, artifact: NativeArtifact, sources: tuple[tuple[str, bytes], ...]
) -> tuple[tuple[str, bytes], ...]:
    """Select original survival obligations, retaining full context elsewhere."""
    index = semantic_source_index(root, scope, artifact, sources)
    return sources if index is None else (sources[index],)


def semantic_contract_ast(
    root: Path, scope: str, artifact: NativeArtifact, sources: tuple[tuple[str, bytes], ...], ast: bytes
) -> bytes:
    """Project only owned blocks from the independently parsed complete AST."""
    return project_source_context_ast(
        ast, tuple(data for _, data in sources), semantic_source_index(root, scope, artifact, sources)
    )


def semantic_parser_options(root: Path, scope: str) -> list[str]:
    """Use the canonical HTML reader's section and configured metadata context."""
    from infrastructure.rendering.web_renderer import WebRenderer

    return [
        "--from=markdown+tex_math_dollars+raw_tex+header_attributes",
        "--to=json",
        "--number-sections",
        *WebRenderer._pandoc_metadata_args(render_config_manuscript_dir(root / "projects" / scope)),
    ]


def semantic_lua_filters(*, has_crossref: bool) -> tuple[Path, ...]:
    """Select the same ordered Source filters as the canonical HTML writer."""
    from infrastructure.rendering._pandoc_filters import combined_html_lua_filters

    rendering = Path(__file__).absolute().parents[1] / "rendering"
    return tuple(combined_html_lua_filters(rendering, has_crossref=has_crossref))


def _parser_snapshot(reader: SnapshotReader, path: Path, content: bytes, *, shared: bool) -> ArtifactSnapshot:
    """Write the manuscript copy once and check the exact bytes for every page."""
    if not shared:
        atomic_write_bytes_confined(reader.root, path, content, mode=0o600)
    snapshot = reader.read(path.relative_to(reader.root).as_posix())
    if snapshot.content != content:
        raise ValueError("HTML manuscript parser bytes differ from the current page inputs or stdout")
    return snapshot


def _shared_body_transcript(
    reader: SnapshotReader,
    directory: Path,
    scope: str,
    tool: dict[str, Any],
    child: dict[str, str] | None,
    args: list[str],
    inputs: list[ArtifactSnapshot],
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
) -> dict[str, Any]:
    """Rebuild the section's exact parser request before live tool validation in the witness adapter."""
    from infrastructure.core.pipeline.fingerprints import canonical_digest
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool_data
    from infrastructure.reporting.native_format_portable_custody import executable_observation

    if (child is not None) != ("--filter" in args):
        raise ValueError("HTML manuscript parser changed its Crossref selection")
    selected_env = env
    if child is not None:
        from infrastructure.reporting.native_crossref_pair import parent_launcher_binding, parent_observation
        from infrastructure.reporting.native_format_joint_source import source_environment
        from infrastructure.reporting.native_pdf_citation_runtime import file_observation
        from infrastructure.reporting.native_tool_producer import current_native_producer_operation

        owner = current_native_producer_operation()
        parent = parent_observation(child, reader)
        spec = _file(parent["specification"], reader).json_object()
        index = args.index("--filter") + 1
        if (
            owner is None
            or owner.run_id != run_id
            or owner.deadline != deadline
            or parent["parent_tool"] != tool["artifact"]
            or spec["scope"] != scope
            or spec["run_id"] != run_id
            or spec["parent_owner_pid"] != owner.owner_pid
            or spec["caller_deadline_monotonic"] != deadline
            or spec["crossref"] != file_observation(Path(args[index]))
        ):
            raise ValueError("HTML manuscript parser changed its actual Crossref parent or executable")
        selected_env = {**env, **source_environment(owner.source)}
        args = [*args[:index], str(_file(parent_launcher_binding(parent), reader).path), *args[index + 1 :]]
        directory = directory / "semantic-crossref-owner"
    binding, raw = _tool_data(tool["artifact"], reader, run_id, "pandoc", "semantic-pandoc", args, 0)
    pandoc = shutil.which("pandoc", path=selected_env.get("PATH"))
    if (
        _file(binding, reader).path != directory / "semantic-pandoc.json"
        or pandoc is None
        or executable_observation(Path(pandoc).resolve(strict=True)) != raw["executable_observation_before"]
        or raw["environment_digest"] != canonical_digest(selected_env)
        or raw["caller_deadline_monotonic"] != deadline
    ):
        raise ValueError("HTML manuscript parser changed its tool, environment or deadline")
    if child is not None:
        for item, retained in zip(inputs, raw["consumed_input_artifacts"], strict=True):
            frozen = _file(retained["artifact"], reader)
            if retained["observation"]["path"] != str(item.path) or frozen.content != item.content:
                raise ValueError("HTML manuscript parser consumed different input files")
    return raw


def observe_html_source(
    root: Path,
    directory: Path,
    scope: str,
    artifact: NativeArtifact,
    reader: SnapshotReader,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    page: HTMLParsePage | None = None,
) -> tuple[SemanticContentContract, dict[str, Any]]:
    """Project one page from its operation's genuine complete manuscript parse."""
    remaining(deadline)
    content, sources, bibliographies = semantic_source_plan(root, scope, artifact, reader)
    from infrastructure.reporting.native_web_mermaid_comparison import (
        WEB_BODY_SCHEMA,
        authored_context,
        observe_web_mermaid_comparison,
    )
    from infrastructure.reporting.native_web_mermaid_semantic_source import admitted_web_semantic_input

    web = admitted_web_semantic_input(scope, artifact, reader, content, run_id=run_id)
    web_record = None
    web_comparison_ast = None
    web_context = None
    if web is not None:
        web_context, web_record = observe_web_mermaid_comparison(
            root,
            directory,
            authored_context(root, scope, sources, web, reader),
            web,
            reader,
            env=env,
            deadline=deadline,
            run_id=run_id,
        )
        web_comparison_ast = semantic_contract_ast(root, scope, artifact, sources, web_context.comparison)
        content = web.writer.content
    parser_directory = directory if page is None else page.directory
    previous = page.body if page is not None and page.shared else None
    shared = previous is not None
    if shared != (parser_directory != directory):
        raise ValueError("HTML manuscript parser and section require distinct observation directories")
    snapshot_reader = SnapshotReader(root)
    consumed = _parser_snapshot(snapshot_reader, parser_directory / "semantic-source.md", content, shared=shared)
    inputs = [consumed]
    args = [str(consumed.path), *semantic_parser_options(root, scope)]
    copied = []
    sdk_root = Path(__file__).absolute().parents[2]
    sdk_reader = SnapshotReader(sdk_root)

    crossref = shutil.which("pandoc-crossref", path=env.get("PATH"))
    for index, original in enumerate(semantic_lua_filters(has_crossref=crossref is not None)):
        snapshot = sdk_reader.read(Path(original).relative_to(sdk_root).as_posix())
        target = parser_directory / f"semantic-filter-{index}.lua"
        inputs.append(_parser_snapshot(snapshot_reader, target, snapshot.content, shared=shared))
        args.extend(["--lua-filter", str(target)])
        copied.append(
            {
                "source": {"path": snapshot.relative, "sha256": snapshot.sha256},
                "consumed": {"path": target.relative_to(root).as_posix(), "sha256": snapshot.sha256},
            }
        )
    if crossref:
        args.extend(["--filter", crossref])
    for index, (_, data) in enumerate(bibliographies):
        target = parser_directory / f"semantic-bibliography-{index}.bib"
        inputs.append(_parser_snapshot(snapshot_reader, target, data, shared=shared))
        args.append(f"--bibliography={target}")
    if bibliographies:
        args.extend(["--citeproc", "--metadata=link-citations:true"])
    remaining(deadline)
    crossref_filter: dict[str, str] | None = None
    tool: dict[str, Any]
    if previous is not None:
        tool = previous["tool"]
        crossref_filter = previous["crossref_filter"]
    elif "--filter" in args:
        from infrastructure.reporting.native_crossref_pandoc import source_crossref_pandoc
        from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime

        runtime = CitationRuntime(
            root, directory / "semantic-crossref-owner", env=env, deadline=deadline, run_id=run_id
        )
        observed, crossref_filter = source_crossref_pandoc(
            runtime,
            scope,
            args,
            "semantic-pandoc",
            output_format="json",
            input_paths=tuple(item.path for item in inputs),
        )
        tool = {
            "artifact": runtime.tools[-1],
            "exit_code": observed["exit_code"],
            "original_exit_code": observed["original_exit_code"],
        }
    else:
        tool = native_tool_record(
            root, directory, "pandoc", args, env=env, deadline=deadline, run_id=run_id, purpose="semantic-pandoc"
        )
    if tool["exit_code"] != 0 or tool["original_exit_code"] != 0:
        raise ValueError("actual source Pandoc parse failed")
    if previous is None:
        from infrastructure.reporting.native_format_acceptance_evidence import _file

        raw = _file(tool["artifact"], snapshot_reader).json_object()
    else:
        raw = _shared_body_transcript(
            snapshot_reader,
            parser_directory,
            scope,
            tool,
            crossref_filter,
            args,
            inputs,
            env=env,
            deadline=deadline,
            run_id=run_id,
        )
    ast = raw["stdout"].encode()
    ast_snapshot = _parser_snapshot(snapshot_reader, parser_directory / "semantic-ast.json", ast, shared=shared)
    body = {
        "source": {"path": consumed.relative, "sha256": consumed.sha256},
        "ast": {"path": ast_snapshot.relative, "sha256": ast_snapshot.sha256},
        "tool": tool,
        "filters": copied,
        "bibliographies": [{"path": path, "sha256": hashlib.sha256(data).hexdigest()} for path, data in bibliographies],
        "crossref_filter": crossref_filter,
    }
    if previous is not None and previous != body:
        raise ValueError("HTML page substituted its complete manuscript parser evidence")
    from infrastructure.reporting.native_html_registry import held_registry
    from infrastructure.reporting.native_html_section_links import bind_section_links

    html_registry = held_registry(reader, scope)
    contract = semantic_content_contract_from_ast(
        artifact.id,
        (*sources, *bibliographies),
        semantic_contract_ast(root, scope, artifact, sources, ast),
        html_registry=html_registry,
    )
    contract = bind_section_links(contract, artifact, scope, sources, ast, reader, deadline=deadline)
    from infrastructure.reporting.native_format_semantic_original import observe_original_source

    contract, original_source = observe_original_source(
        root,
        directory,
        (*semantic_owned_sources(root, scope, artifact, sources), *bibliographies),
        contract,
        env=env,
        deadline=deadline,
        run_id=run_id,
        web_comparison_ast=web_comparison_ast,
        web_context=web_context,
        crossref=(sources, ast) if crossref_filter is not None else None,
        html_registry=html_registry,
    )
    if artifact.id != "manuscript:html" and not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        from dataclasses import replace

        contract = replace(
            contract,
            blockers=(*contract.blockers, f"{artifact.id}: domain projection is not a literal full manuscript"),
        )
    if not reader.unchanged() or not snapshot_reader.unchanged() or not sdk_reader.unchanged():
        raise ValueError("semantic consumed custody changed")
    remaining(deadline)
    return contract, {
        "schema_version": BODY_SCHEMA if web_record is None else WEB_BODY_SCHEMA,
        **body,
        "contract": contract.to_dict(),
        "original_source": original_source,
        **({"web_projection": web_record} if web_record is not None else {}),
    }
