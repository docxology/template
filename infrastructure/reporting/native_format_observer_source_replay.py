"""Independent current-reader semantic source and Office conversion replay."""

from __future__ import annotations

import hashlib
import json
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_acceptance_evidence import _ToolRequest
    from infrastructure.reporting.native_format_current_pandoc import CurrentPandocReader
    from infrastructure.reporting.native_html_crossref import HTMLFilterReplay
    from infrastructure.reporting.native_html_parse_cohort import HTMLParsePage

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_content_contracts import NativeContentContract
from infrastructure.reporting.native_format_portable_custody import producer_path
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def replay_office_conversion(
    root: Path,
    directory: Path,
    original: ArtifactSnapshot,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    custody: dict[str, str],
) -> ArtifactSnapshot:
    """Replay exact Office input, conversion command and original PDF bytes."""
    from infrastructure.reporting.native_format_acceptance_evidence import _tools

    pdf, requests = _office_requests(root, directory, original, raw, reader, custody)
    checked = _tools(reader, run_id, *requests)
    _check_office_runtime(raw, reader, run_id, checked)
    return pdf


def _office_requests(
    root: Path,
    directory: Path,
    original: ArtifactSnapshot,
    raw: dict[str, Any],
    reader: SnapshotReader,
    custody: dict[str, str],
) -> tuple[ArtifactSnapshot, tuple[_ToolRequest, _ToolRequest]]:
    """Derive Writer or Impress argv from the exact original Office input."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes

    kind = raw.get("kind")
    if raw.get("schema_version") != "template-native-office-conversion-v2" or kind not in {"docx", "pptx"}:
        raise ValueError("invalid actual Office conversion identity")
    consumed = _file(raw.get("input"), reader)
    pdf = _file(raw.get("pdf"), reader)
    if consumed.path != directory / f"input.{kind}" or consumed.content != original.content:
        raise ValueError("native Office did not consume exact source artifact")
    if pdf.path != directory / "input.pdf" or raw.get("observation") != parse_native_bytes("pdf", pdf.content):
        raise ValueError("native Office PDF bytes/structural observation differ")
    tools = raw.get("tool_artifacts")
    if not isinstance(tools, list) or len(tools) != 2:
        raise ValueError("Office conversion omitted its actual process receipts")
    profile = producer_path(custody, root, directory / "office-profile")
    filter_name = "writer_pdf_Export" if kind == "docx" else "impress_pdf_Export"
    filter_options = (
        '{"UseLosslessCompression":{"type":"boolean","value":"true"},'
        '"ReduceImageResolution":{"type":"boolean","value":"false"}}'
    )
    args = [
        f"-env:UserInstallation={profile.as_uri()}",
        "--headless",
        "--nologo",
        "--nodefault",
        "--nolockcheck",
        "--nofirststartwizard",
        "--convert-to",
        f"pdf:{filter_name}:{filter_options}",
        "--outdir",
        str(producer_path(custody, root, directory)),
        str(producer_path(custody, root, consumed.path)),
    ]
    return pdf, (
        (tools[0], "soffice", "office-version", ["--version"]),
        (tools[1], "soffice", "office-conversion", args),
    )


def _check_office_runtime(
    raw: dict[str, Any],
    reader: SnapshotReader,
    run_id: str,
    checked: tuple[dict[str, Any], ...],
) -> None:
    """Match both authenticated tool events to the retained operating system runtime."""
    from infrastructure.project.native_linux_office_custody import LAUNCHER, replay_linux_office_runtime
    from infrastructure.project.native_reader_runtime_custody import replay_retained_native_reader_runtime

    from infrastructure.reporting.native_format_acceptance_evidence import _file

    version, conversion = checked
    if any(version.get(key) != conversion.get(key) for key in ("executable", "executable_sha256")):
        raise ValueError("Office probe and conversion used different executable bytes")
    # Dispatch on the authenticated producer executable, independent of the replay host.
    before, after = raw["reader_runtime_before"], raw["reader_runtime_after"]
    if conversion["executable"] == str(LAUNCHER):
        replay_linux_office_runtime(
            before,
            after,
            reader=reader,
            run_id=run_id,
            executable=conversion["executable"],
            executable_sha256=conversion["executable_sha256"],
        )
    else:
        replay_retained_native_reader_runtime(
            before,
            after,
            read_artifact=lambda binding: _file(binding, reader).content,
            run_id=run_id,
            executable=conversion["executable"],
            executable_sha256=conversion["executable_sha256"],
        )


def _parse_current_body(
    current: CurrentPandocReader,
    replay: HTMLFilterReplay,
    *,
    scope: str,
    content: bytes,
    options: list[str],
    filters: list[bytes],
    has_filter: bool,
    original_bibs: tuple[tuple[str, bytes], ...],
) -> bytes:
    """Parse the complete manuscript inside the live reader's own Pandoc scope."""
    source = current.runtime.freeze("source.md", content)
    args = [str(source), *options]
    for index, content_bytes in enumerate(filters):
        filter_path = current.runtime.freeze(f"filter-{index}.lua", content_bytes)
        args.extend(["--lua-filter", str(filter_path)])
    if (current.crossref is not None) != has_filter:
        raise ValueError("HTML body changed Crossref selection across parser roles")
    if current.crossref is not None:
        args.extend(["--filter", current.crossref])
    local_bibs = []
    for index, (_, data) in enumerate(original_bibs):
        bib_path = current.runtime.freeze(f"bibliography-{index}.bib", data)
        args.append(f"--bibliography={bib_path}")
        local_bibs.append((str(bib_path), data))
    if original_bibs:
        args.extend(["--citeproc", "--metadata=link-citations:true"])
    if current.crossref is not None:
        result, current_filter = current.source_crossref_tool(
            args, "current-html-projected-ast", scope=scope, output_format="json"
        )
        replay.compare(
            "semantic-pandoc",
            current,
            current_filter,
            result,
            original_bibs=original_bibs,
            current_bibs=tuple(local_bibs),
        )
    else:
        result = current.tool("pandoc", args, "current-html-projected-ast")
    body: bytes = result["stdout"].encode()
    return body


def replay_html_source(
    root: Path,
    directory: Path,
    scope: str,
    artifact: NativeArtifact,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    replay: HTMLFilterReplay,
    run_id: str,
    custody: dict[str, str],
    deadline: float,
    env: dict[str, str],
    page: HTMLParsePage | None = None,
) -> NativeContentContract:
    """Validate every page against the complete reader-local Pandoc document."""
    from dataclasses import replace
    from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool
    from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
    from infrastructure.reporting.native_format_semantic_source import (
        BODY_SCHEMA,
        semantic_source_plan,
        semantic_contract_ast,
        semantic_owned_sources,
        semantic_parser_options,
        semantic_lua_filters,
    )
    from infrastructure.reporting.native_web_mermaid_comparison import (
        WEB_BODY_SCHEMA,
        authored_context,
        replay_web_mermaid_comparison,
    )
    from infrastructure.reporting.native_web_mermaid_semantic_source import admitted_web_semantic_input

    remaining(deadline)
    content, sources, bibliographies = semantic_source_plan(root, scope, artifact, reader)
    web = admitted_web_semantic_input(scope, artifact, reader, content, run_id=run_id)
    parser_fields = ("source", "ast", "tool", "filters", "bibliographies", "crossref_filter")
    fields = {"schema_version", "contract", "original_source", *parser_fields}
    expected_schema = BODY_SCHEMA
    if web is not None:
        fields.add("web_projection")
        expected_schema = WEB_BODY_SCHEMA
    if set(raw) != fields or raw.get("schema_version") != expected_schema:
        raise ValueError("invalid semantic source observation")
    parser_directory = directory if page is None else page.directory
    if page is not None and page.shared:
        if canonical_digest({key: raw[key] for key in parser_fields}) != canonical_digest(page.body):
            raise ValueError("section HTML parser evidence differs from the complete manuscript")
    elif parser_directory != directory:
        raise ValueError("HTML manuscript parser belongs to another attempt")
    web_comparison_ast = None
    web_context = None
    if web is not None:
        web_context = replay_web_mermaid_comparison(
            root,
            directory,
            authored_context(root, scope, sources, web, reader),
            web,
            raw["web_projection"],
            reader,
            run_id=run_id,
            custody=custody,
            env=env,
            deadline=deadline,
        )
        web_comparison_ast = semantic_contract_ast(root, scope, artifact, sources, web_context.comparison)
        content = web.writer.content
    consumed = _file(raw.get("source"), reader)
    ast = _file(raw.get("ast"), reader)
    if consumed.path != parser_directory / "semantic-source.md" or consumed.content != content:
        raise ValueError("semantic parse consumed different reconstructed source")
    if ast.path != parser_directory / "semantic-ast.json":
        raise ValueError("semantic AST belongs to another attempt")
    from infrastructure.reporting.native_html_registry import held_registry
    from infrastructure.reporting.native_html_section_links import bind_section_links

    html_registry = held_registry(reader, scope)
    contract = semantic_content_contract_from_ast(
        artifact.id,
        (*sources, *bibliographies),
        semantic_contract_ast(root, scope, artifact, sources, ast.content),
        html_registry=html_registry,
    )
    contract = bind_section_links(contract, artifact, scope, sources, ast.content, reader, deadline=deadline)
    from infrastructure.reporting.native_format_semantic_equations import owns_numbered_displays
    from infrastructure.reporting.native_format_semantic_original import replay_original_source
    from infrastructure.reporting.native_format_semantic_statements import statement_texts

    owned = semantic_owned_sources(root, scope, artifact, sources)
    contract = replay_original_source(
        root,
        directory,
        (*owned, *bibliographies),
        contract,
        raw["original_source"],
        reader,
        run_id=run_id,
        custody=custody,
        env=env,
        deadline=deadline,
        web_comparison_ast=web_comparison_ast,
        web_context=web_context,
        crossref=(sources, ast.content) if raw["crossref_filter"] is not None else None,
        html_registry=html_registry,
    )
    if artifact.id != "manuscript:html" and not (artifact.id.startswith("section:") and artifact.id.endswith(":html")):
        contract = replace(
            contract,
            blockers=(*contract.blockers, f"{artifact.id}: domain projection is not a literal full manuscript"),
        )
    if raw.get("contract") != contract.to_dict():
        raise ValueError("source semantic contract is not derived from actual admitted AST bytes")
    original_args = [str(producer_path(custody, root, consumed.path)), *semantic_parser_options(root, scope)]
    filters = raw.get("filters")
    selected_filters = semantic_lua_filters(has_crossref=raw["crossref_filter"] is not None)
    if not isinstance(filters, list) or len(filters) != len(selected_filters):
        raise ValueError("semantic source omitted the canonical Source Lua filters")
    sdk_root = Path(__file__).absolute().parents[2]
    sdk_reader = SnapshotReader(sdk_root)
    filter_bytes = []
    for index, (entry, selected) in enumerate(zip(filters, selected_filters, strict=True)):
        held = sdk_reader.read(selected.relative_to(sdk_root).as_posix())
        copied = _file(entry.get("consumed"), reader)
        if (
            entry.get("source") != {"path": held.relative, "sha256": held.sha256}
            or copied.path != parser_directory / f"semantic-filter-{index}.lua"
            or copied.content != held.content
        ):
            raise ValueError("semantic Lua filter differs from current source")
        filter_bytes.append(held.content)
        original_args.extend(["--lua-filter", str(producer_path(custody, root, copied.path))])
    expected_bibs = [{"path": path, "sha256": hashlib.sha256(data).hexdigest()} for path, data in bibliographies]
    if raw.get("bibliographies") != expected_bibs:
        raise ValueError("semantic bibliography source identity differs")
    crossref_child = raw["crossref_filter"]
    has_filter = crossref_child is not None
    if crossref_child is not None:
        from infrastructure.reporting.native_crossref_pair import parent_observation, parent_launcher_binding

        if page is None or not page.shared:
            replay.authenticate("semantic-pandoc", raw)
        graph = parent_observation(crossref_child, reader)
        wrapper = _file(parent_launcher_binding(graph), reader)
        original_args.extend(["--filter", str(producer_path(custody, root, wrapper.path))])
    original_bibs = []
    for index, (_, data) in enumerate(bibliographies):
        bib = reader.read((parser_directory / f"semantic-bibliography-{index}.bib").relative_to(root).as_posix())
        if bib.content != data:
            raise ValueError("semantic bibliography consumed bytes differ")
        original_args.append(f"--bibliography={producer_path(custody, root, bib.path)}")
        original_bibs.append((str(producer_path(custody, root, bib.path)), data))
    if bibliographies:
        original_args.extend(["--citeproc", "--metadata=link-citations:true"])
    transcript = _tool(raw["tool"]["artifact"], reader, run_id, "pandoc", "semantic-pandoc", original_args)
    if transcript.get("stdout", "").encode() != ast.content:
        raise ValueError("semantic AST differs from original Pandoc stdout")
    # Keep the first projection inside the live parser scope. Later sections
    # can consume only its reader-local bytes after successful scope closure.
    with ExitStack() as stack:
        if page is not None and page.shared:
            current_body = page.current_body
        else:
            current = stack.enter_context(
                current_pandoc_reader(
                    root, reader, env=env, deadline=deadline, purpose="html-projected-ast", crossref=has_filter
                )
            )
            current_body = _parse_current_body(
                current,
                replay,
                scope=scope,
                content=content,
                options=semantic_parser_options(root, scope),
                filters=filter_bytes,
                has_filter=has_filter,
                original_bibs=tuple(original_bibs),
            )
        # A section contract alone cannot identify changes to a statement in
        # another owner or to the Span attributes of numbered displays.
        equations = has_filter and web is None and owns_numbered_displays(artifact.id, owned)
        if equations or statement_texts(sources):
            if json.loads(ast.content)["blocks"] != json.loads(current_body)["blocks"]:
                if equations:
                    raise ValueError("independent numbered equation projection differs")
                raise ValueError("independent statement projection differs")
        independent = semantic_content_contract_from_ast(
            artifact.id,
            (*sources, *bibliographies),
            semantic_contract_ast(root, scope, artifact, sources, current_body),
            html_registry=html_registry,
        )
        independent = bind_section_links(independent, artifact, scope, sources, current_body, reader, deadline=deadline)
        if contract.blockers != (
            *independent.blockers,
            *raw["original_source"]["survival"]["blockers"],
        ) and artifact.id.startswith(("section:", "manuscript:")):
            raise ValueError("independent source unsupported obligations differ")
        independent = replace(
            independent,
            blockers=(*independent.blockers, *raw["original_source"]["survival"]["blockers"]),
            original_ast_sha256=contract.original_ast_sha256,
            original_source_occurrences=contract.original_source_occurrences,
        )
        expected = contract.to_dict()
        actual = independent.to_dict()
        expected.pop("ast_sha256", None)
        actual.pop("ast_sha256", None)
        if artifact.id != "manuscript:html" and not artifact.id.startswith("section:"):
            actual["blockers"] = list(contract.blockers)
        if expected != actual:
            raise ValueError("independent reader source AST semantics differ")
    if not sdk_reader.unchanged():
        raise ValueError("current reader semantic SDK source changed")
    remaining(deadline)
    if page is not None and not page.shared:
        page.retain_current_body(current_body)
    return contract
