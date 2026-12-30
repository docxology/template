"""Own HTML hydration ordinals in genuine body and original-source parsers.

The two Source AST identities stay distinct. Complete annotated AST equality
joins the actual byte ordinals; existing whole browser/source/font/style/ink,
scientific, loader, controls and closing predicates remain required. No Core,
Common suite, owner, renderer or raster is created here.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering._web_markdown_preprocess import html_safe_markdown
from infrastructure.rendering._paper_frontmatter import declared_frontmatter
from infrastructure.rendering._web_source_context import compose_web_source_context
from infrastructure.rendering.manuscript_ordinal_anchors import (
    OrdinalAnchor,
    annotate_manuscript_ordinals,
    require_complete_ordinal_ast_equivalence,
    require_unannotated_parser_bytes,
)
from infrastructure.reporting.native_code_native_locations import HTMLOrdinalGroup
from infrastructure.reporting.native_crossref_pair import PARENT_SCHEMA, parent_launcher_binding, parent_observation
from infrastructure.reporting.native_crossref_pandoc import source_crossref_pandoc
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_html_source_metadata import HTML_WITNESS_SCHEMA
from infrastructure.reporting.native_format_joint_source import source_environment
from infrastructure.reporting.native_format_semantic_original import original_source_bytes
from infrastructure.reporting.native_format_semantic_source import (
    semantic_source_plan,
    semantic_source_index,
    semantic_owned_sources,
    semantic_parser_options,
    semantic_lua_filters,
    semantic_contract_ast,
    web_context_rebases_figures,
)
from infrastructure.validation.output.render_formats import render_config_manuscript_dir
from infrastructure.reporting.native_hydration_lineage import verified_sites
from infrastructure.reporting.native_hydration_reconstruction import observe_native_hydration_reconstruction
from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime, file_observation
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_web_mermaid_semantic_source import WebSemanticInput

PARSER_ARGUMENTS = ("--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json")
BODY_PURPOSE = "source-html-hydration-ordinal-ast"
ORIGINAL_PURPOSE = "source-html-original-hydration-ordinal-ast"


def _binding(snapshot: ArtifactSnapshot) -> dict[str, Any]:
    return {"path": snapshot.relative, "sha256": snapshot.sha256, "bytes": len(snapshot.content)}


def _held(value: dict[str, Any], reader: SnapshotReader) -> ArtifactSnapshot:
    snapshot = reader.read(value["path"])
    if value != {"path": snapshot.relative, "sha256": snapshot.sha256} and value != _binding(snapshot):
        raise ValueError("HTML ordinal evidence changed its complete held byte binding")
    return snapshot


def compose_html_ordinal_input(
    bodies: tuple[bytes, ...],
    *,
    frontmatter_count: int = 0,
    boundary_bodies: tuple[bytes, ...] | None = None,
    rebase_figures: bool = False,
) -> bytes:
    """Reuse canonical whole-context composition with stable ownership markers."""
    return html_safe_markdown(
        compose_web_source_context(
            bodies, frontmatter_count, boundary_bodies=boundary_bodies, rebase_figures=rebase_figures
        ),
        render_citations=False,
    ).encode()


def _frontmatter_count(reader: SnapshotReader, scope: str) -> int:
    config = render_config_manuscript_dir(reader.root / "projects" / scope) / "config.yaml"
    settings = (
        yaml.safe_load(reader.read(config.relative_to(reader.root).as_posix()).content) if config.is_file() else None
    )
    return len(declared_frontmatter(settings))


def _web_ordinal_input(
    scope: str,
    artifact: NativeArtifact,
    reader: SnapshotReader,
    canonical: bytes,
    body: dict[str, Any],
    run_id: str,
) -> WebSemanticInput | None:
    from infrastructure.reporting.native_web_mermaid_comparison import WEB_BODY_SCHEMA

    if body.get("schema_version") != WEB_BODY_SCHEMA:
        if "web_projection" in body:
            raise ValueError("legacy HTML ordinal input cannot claim a Web Mermaid projection")
        return None
    from infrastructure.reporting.native_web_mermaid_semantic_source import admitted_web_semantic_input

    web = admitted_web_semantic_input(scope, artifact, reader, canonical, run_id=run_id)
    witness = body.get("web_projection")
    if web is None or not isinstance(witness, dict) or witness.get("writer") != web.binding():
        raise ValueError("HTML ordinal Web input lacks its verified actual Stage writer and source occurrences")
    return web


def _web_ordinal_binding(web: WebSemanticInput) -> dict[str, Any]:
    return {"schema_version": "template-native-html-ordinal-web-projection-v1", "writer": web.binding()}


def _owned_occurrences(
    sources: tuple[tuple[str, bytes], ...],
    hydration: dict[str, Any],
    reader: SnapshotReader,
    source: NativeSourceContext,
    scope: str,
    artifact: NativeArtifact,
) -> tuple[list[tuple[int, int, str, int, int, str]], list[dict[str, Any]]]:
    index = semantic_source_index(reader.root, scope, artifact, sources)
    if index is None:
        return verified_sites(sources, hydration, reader, source)
    # The enclosing reconstruction has already compared the whole source.
    # Rebuild only this chapter's sites while keeping whole-parser indices.
    sites, occurrences = verified_sites((sources[index],), hydration, reader, source)
    return [(index, *site[1:]) for site in sites], occurrences


def _actual_parser(
    packet: dict[str, Any], expected: bytes, purpose: str, reader: SnapshotReader, owner: Any, *, cwd: Path
) -> tuple[ArtifactSnapshot, ArtifactSnapshot, dict[str, Any], dict[str, Any]]:
    markdown, ast = _held(packet["source"], reader), _held(packet["ast"], reader)
    tool = _held(packet["tool"]["artifact"], reader).json_object()
    owner.validate_tool(packet["tool"]["artifact"], tool, reader, run_id=owner.run_id)
    process = _held(tool["native_process_artifact"], reader).json_object()
    if (
        markdown.content != expected
        or tool["tool"] != "pandoc"
        or tool["purpose"] != purpose
        or tool["exit_code"] != 0
        or tool["original_exit_code"] != 0
        or tool["timed_out"] is not False
        or tool["custody_refused"] is not False
        or tool["diagnostic"] != ""
        or tool["stdout"].encode() != ast.content
        or process["cwd"] != str(cwd)
    ):
        raise ValueError("HTML ordinal input/AST is not its genuine completed Source parser")
    return markdown, ast, tool, process


def _body_arguments(
    body: dict[str, Any],
    markdown: ArtifactSnapshot,
    bibliographies: tuple[tuple[str, bytes], ...],
    reader: SnapshotReader,
    runtime: CitationRuntime,
    source: NativeSourceContext,
    *,
    scope: str,
) -> tuple[list[str], list[Path], str | None]:
    """Authenticate original filter/bibliography operands against current Source."""

    arguments = [str(markdown.path), *semantic_parser_options(reader.root, scope)]
    inputs = [markdown.path]
    filters = body["filters"]
    selected_filters = semantic_lua_filters(has_crossref=body["crossref_filter"] is not None)
    if not isinstance(filters, list) or len(filters) != len(selected_filters):
        raise ValueError("HTML ordinal parser omitted a Source-selected Lua filter")
    sdk_root = Path(__file__).absolute().parents[2]
    for index, (row, path) in enumerate(zip(filters, selected_filters, strict=True)):
        relative = Path(path).relative_to(sdk_root).as_posix()
        current = source.current_source_reader.read(relative)
        consumed = _held(row["consumed"], reader)
        if (
            row["source"] != {"path": relative, "sha256": current.sha256}
            or source.reference.read(relative) != current.content
            or consumed.content != current.content
            or consumed.path != markdown.path.parent / f"semantic-filter-{index}.lua"
        ):
            raise ValueError("HTML ordinal Lua input differs from the actual current Source filter")
        arguments.extend(["--lua-filter", str(consumed.path)])
        inputs.append(consumed.path)
    if body["bibliographies"] != [
        {"path": path, "sha256": hashlib.sha256(data).hexdigest()} for path, data in bibliographies
    ]:
        raise ValueError("HTML ordinal omitted/reordered Source bibliography inputs")
    nominated = (
        shutil.which("pandoc-crossref", path=runtime.env.get("PATH")) if body["crossref_filter"] is not None else None
    )
    if body["crossref_filter"] is not None:
        graph = parent_observation(body["crossref_filter"], reader)
        specification = _held(graph["specification"], reader).json_object()
        wrapper = _held(parent_launcher_binding(graph), reader)
        if (
            graph["parent_tool"] != body["tool"]["artifact"]
            or nominated is None
            or specification["crossref"] != file_observation(Path(nominated).resolve(strict=True))
        ):
            raise ValueError("HTML ordinal Crossref differs from the actual Source-selected executable")
        arguments.extend(["--filter", str(wrapper.path)])
    for index, (_, data) in enumerate(bibliographies):
        bib = reader.read(
            (markdown.path.parent / f"semantic-bibliography-{index}.bib").relative_to(reader.root).as_posix()
        )
        if bib.content != data:
            raise ValueError("HTML ordinal consumed bibliography changed")
        arguments.append(f"--bibliography={bib.path}")
        inputs.append(bib.path)
    if bibliographies:
        arguments.extend(["--citeproc", "--metadata=link-citations:true"])
    return arguments, inputs, nominated


def _owned_indices(
    root: Path,
    scope: str,
    artifact: NativeArtifact,
    sources: tuple[tuple[str, bytes], ...],
    anchors: tuple[OrdinalAnchor, ...],
) -> tuple[int, ...]:
    """Select by chapter while preserving every global marker and its ordinal."""
    chapter = semantic_source_index(root, scope, artifact, sources)
    indices = tuple(i for i, anchor in enumerate(anchors) if chapter is None or anchor.input_index == chapter)
    if not indices:
        raise ValueError("HTML ordinal projection lacks a selected anchor for this source")
    return indices


def _require_annotated_tools(ordinal: dict[str, Any], reader: SnapshotReader, *, shared: bool) -> None:
    """Bind exact tool roles, including the two Linux compiler calls and the baseline."""
    parser = ordinal["annotated_parser_tool"]
    original = ordinal["annotated_original_tool"]
    expected: list[dict[str, str]] = []
    crossref = ordinal["crossref_filter"]
    if crossref is not None:
        if parent_observation(crossref, reader)["parent_tool"] != parser:
            raise ValueError("HTML ordinal filter child belongs to another annotated parser")
        envelope = _held(crossref, reader).json_object()
        if envelope["schema_version"] == PARENT_SCHEMA:
            pair = _held(envelope["parent_loader_qualification"], reader).json_object()
            compiler = _held(pair["compiler"], reader).json_object()
            if pair["observed_tool"] != parser or pair["purpose"] != BODY_PURPOSE:
                raise ValueError("HTML ordinal changed the original loader qualification")
            if not shared:
                expected.extend((compiler["compiler_header_selection"], compiler["compiler"], pair["baseline_tool"]))
    expected.extend((parser, original))
    if ordinal["tool_bindings"] != expected or len({_held(item, reader).path for item in expected}) != len(expected):
        raise ValueError("HTML ordinal omitted, repeated or reordered its actual parser tools")


def _occurrences(
    tokens: list[dict[str, Any]],
    ranges: tuple[tuple[int, int], ...],
    positions: tuple[dict[str, Any], ...],
    contract_positions: tuple[dict[str, Any], ...],
    raw_ranges: tuple[tuple[int, int], ...],
    raw_positions: tuple[dict[str, Any], ...],
    anchors: tuple[OrdinalAnchor, ...],
) -> list[dict[str, Any]]:
    return [
        {
            "hydration": token,
            "parser_byte_range": list(span),
            "parser_carrier_byte_range": [span[0] - len(anchor.prefix), span[1] + len(anchor.suffix)],
            "ast": position,
            "contract_ast": contract_position,
            "original_parser_byte_range": list(raw_span),
            "original_parser_carrier_byte_range": [
                raw_span[0] - len(anchor.prefix),
                raw_span[1] + len(anchor.suffix),
            ],
            "original_ast": raw_position,
        }
        for token, span, position, contract_position, raw_span, raw_position, anchor in zip(
            tokens, ranges, positions, contract_positions, raw_ranges, raw_positions, anchors, strict=True
        )
    ]


def _contract_ordinal_positions(
    root: Path,
    scope: str,
    artifact: NativeArtifact,
    sources: tuple[tuple[str, bytes], ...],
    annotated_ast: bytes,
    actual_ast: bytes,
    anchors: tuple[OrdinalAnchor, ...],
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    """Keep full parser custody and independently map its exact owned projection."""
    complete = require_complete_ordinal_ast_equivalence(annotated_ast, actual_ast, anchors)
    # Both projections use the original source roster, never annotated boundary
    # digests or a value-based search for the selected containing role.
    projected = semantic_contract_ast(root, scope, artifact, sources, actual_ast)
    annotated_projected = semantic_contract_ast(root, scope, artifact, sources, annotated_ast)
    indices = _owned_indices(root, scope, artifact, sources, anchors)
    owned = require_complete_ordinal_ast_equivalence(annotated_projected, projected, tuple(anchors[i] for i in indices))
    return tuple(complete[i] for i in indices), owned


def observe_html_hydration_ordinals(
    scope: str,
    artifact: NativeArtifact,
    html_source: dict[str, Any],
    hydration: dict[str, Any],
    reader: SnapshotReader,
    runtime: CitationRuntime,
    *,
    source: NativeSourceContext,
    group: HTMLOrdinalGroup | None = None,
) -> dict[str, Any]:
    """One complete annotated body per loop, with a fresh original parser for every selected page."""
    owner = current_native_producer_operation()
    if (
        not isinstance(source, NativeSourceContext)
        or (group is not None and type(group) is not HTMLOrdinalGroup)
        or type(artifact) is not NativeArtifact
        or artifact.format != "html"
        or type(runtime) is not CitationRuntime
        or owner is None
        or owner.source is not source
        or reader.native_producer_operation is not owner
        or owner.owner_pid != os.getpid()
        or owner.run_id != source.bindings.run_id
        or runtime.run_id != owner.run_id
        or runtime.deadline != owner.deadline
        or reader.root != source.bindings.current_root
        or runtime.root != reader.root
        or not runtime.directory.is_relative_to(owner.stage_scope_directory(scope))
        or html_source.get("schema_version") != HTML_WITNESS_SCHEMA
        or set(html_source) != {"schema_version", "body", "source_metadata"}
        or hydration.get("schema_version") != "template-native-hydration-reconstruction-v3"
        or hydration.get("scope") != scope
        or hydration.get("source_binding") != [source.reference.commit, source.reference.source_identity]
        or hydration.get("content_digest")
        != canonical_digest({key: value for key, value in hydration.items() if key != "content_digest"})
    ):
        raise ValueError("HTML ordinal parser requires actual live Source, same scope/clock and held complete inputs")
    owner.verify(reader, run_id=owner.run_id, deadline=owner.deadline)
    source.verify_correspondence(source.reference, reader.root, reader, owner.deadline)
    runtime.unchanged()
    reconstructed = observe_native_hydration_reconstruction(
        source, scope, hydration["pipeline_run_id"], hydration["plan_digest"], reader, deadline=owner.deadline
    )
    if reconstructed != hydration:
        raise ValueError("HTML ordinal differs from the genuine complete Source hydration reconstruction")
    content, sources, bibliographies = semantic_source_plan(reader.root, scope, artifact, reader)
    combined = artifact.id == "manuscript:html"
    if not combined and not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        raise ValueError("HTML ordinal requires its actual complete manuscript or Source-relative section")
    bodies = tuple(data for _, data in sources)
    frontmatter_count = _frontmatter_count(reader, scope)
    rebase_figures = web_context_rebases_figures(hydration["algorithm"], frontmatter_count)
    if (
        compose_html_ordinal_input(bodies, frontmatter_count=frontmatter_count, rebase_figures=rebase_figures)
        != content
    ):
        raise ValueError("HTML ordinal own held input composition differs from the actual HTMLsafe writer")
    body = html_source["body"]
    web = _web_ordinal_input(scope, artifact, reader, content, body, owner.run_id)
    if web is not None:
        content = web.writer.content
    body_cwd = (
        _held(body["source"], reader).path.parent / "semantic-crossref-owner"
        if body["crossref_filter"] is not None
        else reader.root
    )
    markdown, ast, original_tool, _ = _actual_parser(body, content, "semantic-pandoc", reader, owner, cwd=body_cwd)
    arguments, inputs, crossref = _body_arguments(body, markdown, bibliographies, reader, runtime, source, scope=scope)
    expected_env = {**runtime.env, **source_environment(source)} if crossref is not None else runtime.env
    if original_tool["command"][1:] != arguments or original_tool["environment_digest"] != canonical_digest(
        expected_env
    ):
        raise ValueError("HTML ordinal original parser changed exact Source-selected arguments/environment")
    original = body["original_source"]
    raw_markdown, raw_ast, raw_tool, _ = _actual_parser(
        original,
        original_source_bytes(semantic_owned_sources(reader.root, scope, artifact, sources)),
        "semantic-original-pandoc",
        reader,
        owner,
        cwd=reader.root,
    )
    if (
        raw_tool["command"][1:] != [str(raw_markdown.path), *PARSER_ARGUMENTS]
        or raw_tool["environment_digest"] != canonical_digest(runtime.env)
        or any(raw_tool[key] != original_tool[key] for key in ("executable", "executable_sha256"))
    ):
        raise ValueError("HTML original source parser changed its actual unfiltered Source profile")
    selected, occurrences = _owned_occurrences(sources, hydration, reader, source, scope, artifact)
    attempt: dict[str, Any] = {
        "scope": scope,
        "artifact_id": artifact.id,
        "run_id": owner.run_id,
        "source_binding": [source.reference.commit, source.reference.source_identity],
        "hydration_digest": hydration["content_digest"],
        "source_inputs": [_binding(reader.read(path)) for path, _ in sources],
        "dotted_variables": hydration.get("dotted_variables"),
        "actual_parser_input": _binding(markdown),
        "actual_parser_ast": _binding(ast),
        "actual_parser_tool": body["tool"]["artifact"],
        "actual_original_input": _binding(raw_markdown),
        "actual_original_ast": _binding(raw_ast),
        "actual_original_tool": original["tool"]["artifact"],
        "tool_bindings": [],
        "comparison_completed": False,
        "occurrences": [],
    }
    if web is not None:
        attempt["web_projection"] = _web_ordinal_binding(web)
    referenced: list[dict[str, str]] = []
    try:
        if selected:
            if group is None:
                annotated_bodies, all_anchors = annotate_manuscript_ordinals(bodies, tuple(selected))
                shared = None
            else:
                annotated_bodies, all_anchors, shared = group.begin(
                    reader,
                    artifact,
                    sources,
                    selected,
                    occurrences,
                    scope=scope,
                    run_id=owner.run_id,
                    body=body,
                    hydration=hydration,
                    nomination=runtime.env,
                )
            annotated = compose_html_ordinal_input(
                annotated_bodies,
                frontmatter_count=frontmatter_count,
                boundary_bodies=bodies,
                rebase_figures=rebase_figures,
            )
            if web is not None:
                from infrastructure.reporting.native_html_mermaid_ordinals import transport_web_ordinal_markers

                annotated = transport_web_ordinal_markers(annotated, all_anchors, web)
            complete_ranges = require_unannotated_parser_bytes(annotated, markdown.content, all_anchors)
            indices = _owned_indices(reader.root, scope, artifact, sources, all_anchors)
            anchors = tuple(all_anchors[i] for i in indices)
            ranges = tuple(complete_ranges[i] for i in indices)
            if shared is not None:
                local = _held(shared["annotated_markdown"], reader).path
                local_ast = _held(shared["annotated_ast"], reader).path
                current_crossref = shared["crossref_filter"]
                parser = shared["annotated_parser_tool"]
                result = _held(parser, reader).json_object()
                referenced.append(parser)
            else:
                local = runtime.freeze("html-ordinal-source.md", annotated)
                local_args = [str(local), *arguments[1:]]
                current_crossref = None
                if crossref is not None:
                    local_args[local_args.index("--filter") + 1] = crossref
                    result, current_crossref = source_crossref_pandoc(
                        runtime,
                        scope,
                        local_args,
                        BODY_PURPOSE,
                        output_format="json",
                        input_paths=(local, *inputs[1:]),
                        cwd=body_cwd,
                    )
                else:
                    result = runtime.tool(
                        "pandoc", local_args, BODY_PURPOSE, input_paths=(local, *inputs[1:]), cwd=body_cwd
                    )
                parser = runtime.tools[-1]
                local_ast = runtime.freeze("html-ordinal-source.ast.json", result["stdout"].encode())
            owner.validate_tool(parser, result, reader, run_id=owner.run_id)
            attempt["annotated_parser_tool"] = parser
            expected_args = [str(local), *arguments[1:]]
            if current_crossref is not None:
                graph = parent_observation(current_crossref, reader)
                wrapper = _held(parent_launcher_binding(graph), reader)
                expected_args[expected_args.index("--filter") + 1] = str(wrapper.path)
            if (
                (current_crossref is None) != (crossref is None)
                or reader.read(local.relative_to(reader.root).as_posix()).content != annotated
                or reader.read(local_ast.relative_to(reader.root).as_posix()).content != result["stdout"].encode()
                or result["command"][1:] != expected_args
                or result["purpose"] != BODY_PURPOSE
                or result["cwd"] != str(body_cwd)
                or result["environment_digest"] != canonical_digest(expected_env)
                or any(result[key] != original_tool[key] for key in ("executable", "executable_sha256"))
            ):
                raise ValueError("HTML annotated body changed its actual Source-selected parser inputs or output")
            positions, contract_positions = _contract_ordinal_positions(
                reader.root, scope, artifact, sources, result["stdout"].encode(), ast.content, all_anchors
            )
            raw_content = original_source_bytes(
                semantic_owned_sources(
                    reader.root,
                    scope,
                    artifact,
                    tuple((path, data) for (path, _), data in zip(sources, annotated_bodies, strict=True)),
                )
            )
            raw_ranges = require_unannotated_parser_bytes(raw_content, raw_markdown.content, anchors)
            raw_local = runtime.freeze("html-ordinal-original.md", raw_content)
            raw_result = runtime.tool(
                "pandoc",
                [str(raw_local), *PARSER_ARGUMENTS],
                ORIGINAL_PURPOSE,
                input_paths=(raw_local,),
                cwd=reader.root,
            )
            owner.validate_tool(runtime.tools[-1], raw_result, reader, run_id=owner.run_id)
            attempt["annotated_original_tool"] = runtime.tools[-1]
            if any(raw_result[key] != raw_tool[key] for key in ("executable", "executable_sha256")):
                raise ValueError("HTML annotated original changed the genuine unfiltered parser bytes")
            raw_local_ast = runtime.freeze("html-ordinal-original.ast.json", raw_result["stdout"].encode())
            raw_positions = require_complete_ordinal_ast_equivalence(
                raw_result["stdout"].encode(), raw_ast.content, anchors
            )
            attempt.update(
                {
                    "annotated_markdown": _binding(reader.read(local.relative_to(reader.root).as_posix())),
                    "annotated_ast": _binding(reader.read(local_ast.relative_to(reader.root).as_posix())),
                    "annotated_original_markdown": _binding(reader.read(raw_local.relative_to(reader.root).as_posix())),
                    "annotated_original_ast": _binding(reader.read(raw_local_ast.relative_to(reader.root).as_posix())),
                    "crossref_filter": current_crossref,
                    "occurrences": _occurrences(
                        occurrences, ranges, positions, contract_positions, raw_ranges, raw_positions, anchors
                    ),
                }
            )
        attempt["tool_bindings"] = [*referenced, *runtime.tools]
        if selected:
            _require_annotated_tools(attempt, reader, shared=bool(referenced))
        owner.verify(reader, run_id=owner.run_id, deadline=owner.deadline)
        source.verify_correspondence(source.reference, reader.root, reader, owner.deadline)
        runtime.unchanged()
        if not reader.unchanged():
            raise ValueError("HTML ordinal complete Source/parser/native custody changed before closing")
        remaining(owner.deadline)
        attempt["comparison_completed"] = True
        return {
            **attempt,
            "claim_boundary": "own HTML complete byte/AST ordinals; native whole-role predicates remain required",
        }
    except BaseException as error:
        attempt["tool_bindings"] = [*referenced, *runtime.tools]
        if not hasattr(error, "native_ordinal_attempt"):
            setattr(error, "native_ordinal_attempt", attempt)
        raise


def replay_html_hydration_ordinals(
    artifact: NativeArtifact,
    ordinal: dict[str, Any],
    hydration: dict[str, Any],
    inputs: list[dict[str, Any]],
    reader: SnapshotReader,
    *,
    custody: dict[str, Any],
    run_id: str,
    html_source: dict[str, Any] | None = None,
    group: HTMLOrdinalGroup | None = None,
) -> dict[str, Any]:
    """Read back both exact Original ASTs under genuine transported custody.

    This executes neither parser nor Core. The enclosing independently checked
    browser Source packet is required, so retained argv cannot select filters,
    bibliographies or a Crossref owner. Fresh Current observations stay separate.
    """
    from infrastructure.reporting.native_format_acceptance_evidence import _tool
    from infrastructure.reporting.native_format_joint_source import require_native_operation
    from infrastructure.reporting.native_format_portable_custody import producer_path
    from infrastructure.reporting.native_crossref_replay import CrossrefFilterReaderOperation

    operation = require_native_operation(reader)
    scope = ordinal["scope"]
    if (
        scope not in operation.originals
        or (group is not None and type(group) is not HTMLOrdinalGroup)
        or operation.originals[scope].run_id != run_id
        or ordinal["run_id"] != run_id
        or ordinal["artifact_id"] != artifact.id
        or artifact.format != "html"
        or ordinal["source_binding"] != [operation.source.reference.commit, operation.source.reference.source_identity]
        or ordinal["hydration_digest"] != hydration["content_digest"]
        or ordinal["comparison_completed"] is not True
        or ordinal["dotted_variables"] != hydration.get("dotted_variables")
        or ordinal["source_inputs"] != inputs
        or html_source is None
        or html_source.get("schema_version") != HTML_WITNESS_SCHEMA
    ):
        raise ValueError("HTML ordinal readback differs from its actual Source/scope/Original custody")
    content, sources, bibliographies = semantic_source_plan(reader.root, scope, artifact, reader)
    if [_binding(reader.read(path)) for path, _ in sources] != inputs:
        raise ValueError("HTML ordinal readback omitted/reordered own Source inputs")
    selected, tokens = _owned_occurrences(sources, hydration, reader, operation.source, scope, artifact)
    body = html_source["body"]
    web = _web_ordinal_input(scope, artifact, reader, content, body, run_id)
    if web is not None:
        if ordinal.get("web_projection") != _web_ordinal_binding(web):
            raise ValueError("HTML ordinal replay changed its admitted Web Mermaid writer projection")
        content = web.writer.content
    elif "web_projection" in ordinal:
        raise ValueError("legacy HTML ordinal replay cannot claim a Web Mermaid projection")
    markdown, ast = _held(ordinal["actual_parser_input"], reader), _held(ordinal["actual_parser_ast"], reader)
    raw_markdown, raw_ast = (
        _held(ordinal["actual_original_input"], reader),
        _held(ordinal["actual_original_ast"], reader),
    )
    if (
        markdown.content != content
        or raw_markdown.content != original_source_bytes(semantic_owned_sources(reader.root, scope, artifact, sources))
        or _held(body["source"], reader) != markdown
        or _held(body["ast"], reader) != ast
        or _held(body["original_source"]["source"], reader) != raw_markdown
        or _held(body["original_source"]["ast"], reader) != raw_ast
        or ordinal["actual_parser_tool"] != body["tool"]["artifact"]
        or ordinal["actual_original_tool"] != body["original_source"]["tool"]["artifact"]
    ):
        raise ValueError("HTML ordinal readback changed its own filtered/original Source AST identity")
    args = [
        str(producer_path(custody, reader.root, markdown.path)),
        *semantic_parser_options(reader.root, scope),
    ]
    filters = body["filters"]

    selected_filters = semantic_lua_filters(has_crossref=body["crossref_filter"] is not None)
    if not isinstance(filters, list) or len(filters) != len(selected_filters):
        raise ValueError("HTML ordinal readback changed the exact Source Lua roster")
    sdk_root = Path(__file__).absolute().parents[2]
    for index, (row, path) in enumerate(zip(filters, selected_filters, strict=True)):
        current = operation.source.current_source_reader.read(Path(path).relative_to(sdk_root).as_posix())
        copied = _held(row["consumed"], reader)
        if (
            row["source"] != {"path": current.relative, "sha256": current.sha256}
            or current.content != operation.source.reference.read(current.relative)
            or copied.content != current.content
            or copied.path != markdown.path.parent / f"semantic-filter-{index}.lua"
        ):
            raise ValueError("HTML ordinal readback changed actual Source Lua bytes")
        args.extend(["--lua-filter", str(producer_path(custody, reader.root, copied.path))])
    if body["bibliographies"] != [
        {"path": path, "sha256": hashlib.sha256(data).hexdigest()} for path, data in bibliographies
    ]:
        raise ValueError("HTML ordinal readback changed Source bibliography identity/order")
    if body["crossref_filter"] is not None:
        CrossrefFilterReaderOperation(
            operation.source, body["crossref_filter"], reader, scope=scope, run_id=run_id, deadline=operation.deadline
        ).replay()
        graph = parent_observation(body["crossref_filter"], reader)
        if graph["parent_tool"] != ordinal["actual_parser_tool"]:
            raise ValueError("HTML ordinal body filter belongs to a different original parser")
        wrapper = _held(parent_launcher_binding(graph), reader)
        args.extend(["--filter", str(producer_path(custody, reader.root, wrapper.path))])
    for index, (_, data) in enumerate(bibliographies):
        bib = reader.read(
            (markdown.path.parent / f"semantic-bibliography-{index}.bib").relative_to(reader.root).as_posix()
        )
        if bib.content != data:
            raise ValueError("HTML ordinal readback consumed different bibliography bytes")
        args.append(f"--bibliography={producer_path(custody, reader.root, bib.path)}")
    if bibliographies:
        args.extend(["--citeproc", "--metadata=link-citations:true"])
    actual = _tool(ordinal["actual_parser_tool"], reader, run_id, "pandoc", "semantic-pandoc", args)
    raw_actual = _tool(
        ordinal["actual_original_tool"],
        reader,
        run_id,
        "pandoc",
        "semantic-original-pandoc",
        [str(producer_path(custody, reader.root, raw_markdown.path)), *PARSER_ARGUMENTS],
    )
    if actual["stdout"].encode() != ast.content or raw_actual["stdout"].encode() != raw_ast.content:
        raise ValueError("HTML ordinal original AST bytes differ from genuine OS stdout")
    if not selected:
        if ordinal["occurrences"] or ordinal["tool_bindings"] or any(key.startswith("annotated_") for key in ordinal):
            raise ValueError("HTML ordinal absence claimed an unselected fresh parser")
    else:
        context_bodies = tuple(data for _, data in sources)
        if group is None:
            bodies, all_anchors = annotate_manuscript_ordinals(context_bodies, tuple(selected))
            shared = None
        else:
            bodies, all_anchors, shared = group.begin(
                reader,
                artifact,
                sources,
                selected,
                tokens,
                scope=scope,
                run_id=run_id,
                body=body,
                hydration=hydration,
                nomination=custody,
                retained=ordinal,
            )
        indices = _owned_indices(reader.root, scope, artifact, sources, all_anchors)
        anchors = tuple(all_anchors[i] for i in indices)
        frontmatter_count = _frontmatter_count(reader, scope)
        annotated = compose_html_ordinal_input(
            bodies,
            frontmatter_count=frontmatter_count,
            boundary_bodies=context_bodies,
            rebase_figures=web_context_rebases_figures(hydration["algorithm"], frontmatter_count),
        )
        if web is not None:
            from infrastructure.reporting.native_html_mermaid_ordinals import transport_web_ordinal_markers

            annotated = transport_web_ordinal_markers(annotated, all_anchors, web)
        raw_annotated = original_source_bytes(
            semantic_owned_sources(
                reader.root,
                scope,
                artifact,
                tuple((path, data) for (path, _), data in zip(sources, bodies, strict=True)),
            )
        )
        complete_ranges = require_unannotated_parser_bytes(annotated, markdown.content, all_anchors)
        ranges = tuple(complete_ranges[i] for i in indices)
        raw_ranges = require_unannotated_parser_bytes(raw_annotated, raw_markdown.content, anchors)
        local, local_ast = _held(ordinal["annotated_markdown"], reader), _held(ordinal["annotated_ast"], reader)
        raw_local, raw_local_ast = (
            _held(ordinal["annotated_original_markdown"], reader),
            _held(ordinal["annotated_original_ast"], reader),
        )
        if local.content != annotated or raw_local.content != raw_annotated:
            raise ValueError("HTML annotated original readback differs from full Source byte transforms")
        local_args = [str(producer_path(custody, reader.root, local.path)), *args[1:]]
        crossref = ordinal["crossref_filter"]
        if crossref is not None:
            if body["crossref_filter"] is None:
                raise ValueError("HTML annotated parser acquired an unselected filter")
            CrossrefFilterReaderOperation(
                operation.source, crossref, reader, scope=scope, run_id=run_id, deadline=operation.deadline
            ).replay()
            wrapper = _held(parent_launcher_binding(parent_observation(crossref, reader)), reader)
            local_args[local_args.index("--filter") + 1] = str(producer_path(custody, reader.root, wrapper.path))
        elif body["crossref_filter"] is not None:
            raise ValueError("HTML annotated parser omitted its actual Source filter")
        annotated_tool = _tool(ordinal["annotated_parser_tool"], reader, run_id, "pandoc", BODY_PURPOSE, local_args)
        original_tool = _tool(
            ordinal["annotated_original_tool"],
            reader,
            run_id,
            "pandoc",
            ORIGINAL_PURPOSE,
            [str(producer_path(custody, reader.root, raw_local.path)), *PARSER_ARGUMENTS],
        )
        if (
            annotated_tool["stdout"].encode() != local_ast.content
            or original_tool["stdout"].encode() != raw_local_ast.content
            or any(
                annotated_tool[key] != actual[key] or original_tool[key] != raw_actual[key]
                for key in ("executable", "executable_sha256")
            )
        ):
            raise ValueError("HTML annotated readback changed genuine ToolAPI/parser identity")
        _require_annotated_tools(ordinal, reader, shared=shared is not None)
        positions, contract_positions = _contract_ordinal_positions(
            reader.root, scope, artifact, sources, local_ast.content, ast.content, all_anchors
        )
        raw_positions = require_complete_ordinal_ast_equivalence(raw_local_ast.content, raw_ast.content, anchors)
        expected = _occurrences(tokens, ranges, positions, contract_positions, raw_ranges, raw_positions, anchors)
        if ordinal["occurrences"] != expected:
            raise ValueError("HTML ordinal readback changed/omitted/reordered actual complete occurrence sites")
    operation.verify(reader)
    if not reader.unchanged():
        raise ValueError("HTML ordinal transported Original custody changed before closing")
    remaining(operation.deadline)
    return ordinal


from infrastructure.reporting._native_html_endpoints import (  # noqa: E402, F401
    _table_native_projection,
    html_native_endpoints,
)

__all__ = [
    "compose_html_ordinal_input",
    "html_native_endpoints",
    "observe_html_hydration_ordinals",
    "replay_html_hydration_ordinals",
]
