"""Retained pre-transform source semantics and independent survival obligations."""

from __future__ import annotations

import copy
import json
import hashlib
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.reporting.native_format_semantic_equations import (
    CrossrefContext,
    NumberedDisplay,
    owns_numbered_displays,
    prove_numbered_displays,
)
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot

from infrastructure.reporting.native_format_content_contracts import (
    SemanticContentContract,
    semantic_content_contract_from_ast,
    text_tokens,
)
from infrastructure.rendering._pandoc_filters import (
    CROSS_REFERENCE_KEY_PREFIXES,
    FORMALISM_LABEL_PREFIXES,
    PANDOC_CROSSREF_PREFIXES,
)

if TYPE_CHECKING:
    from infrastructure.reporting.native_web_mermaid_comparison import WebComparison

_ORIGINAL_SCHEMA = "template-html-original-source-observation-v1"
_WEB_ORIGINAL_SCHEMA = "template-html-original-source-observation-web-v2"
_ANCHORED_CROSSREF_PREFIXES = tuple(f"{prefix}:" for prefix in (*PANDOC_CROSSREF_PREFIXES, *FORMALISM_LABEL_PREFIXES))


def original_source_bytes(sources: tuple[tuple[str, bytes], ...]) -> bytes:
    """Assemble frozen original manuscripts before any HTML transformation."""
    parts = []
    manuscripts = [(name, data) for name, data in sources if not name.endswith(".bib")]
    for index, (_, data) in enumerate(manuscripts):
        parts.append(data.decode("utf-8").rstrip() + "\n")
        if index < len(manuscripts) - 1:
            parts.append("\n---\n\n")
    return "\n\n".join(parts).lstrip("\n\r").removeprefix("\ufeff").encode()


def inspect_original_source(
    artifact_id: str,
    sources: tuple[tuple[str, bytes], ...],
    original_ast: bytes,
    projected: SemanticContentContract,
    *,
    web_comparison_ast: bytes | None = None,
    web_context: WebComparison | None = None,
    crossref: CrossrefContext | None = None,
    html_registry: ArtifactSnapshot | None = None,
) -> dict[str, Any]:
    """Keep all original occurrences; check recognized semantic survival.

    Bibliographic display syntax has a separate identity obligation. It is
    omitted only from this comparison text view; the unmodified original AST
    ledger and citation records are retained and independently reconstructed.
    Unknown constructs and unproved compound transformations remain blocked.
    """
    original = semantic_content_contract_from_ast(artifact_id, sources, original_ast, html_registry=html_registry)
    document = copy.deepcopy(json.loads(original_ast if web_comparison_ast is None else web_comparison_ast))

    findings: list[dict[str, Any]] = []
    equations: dict[str, NumberedDisplay] = {}
    if crossref is not None and owns_numbered_displays(artifact_id, sources):
        if artifact_id != projected.artifact_id:
            raise ValueError("numbered display belongs to a different semantic artifact")
        proof = prove_numbered_displays(document, sources, projected, crossref)
        if web_comparison_ast is not None and proof:
            # A diagram replacement must not invent a display or change the
            # equation at an original occurrence. Prove both parses separately.
            authored = prove_numbered_displays(json.loads(original_ast), sources, projected, crossref)
            if proof != authored:
                proof = None
        if proof is None:
            findings.append({"code": "html.original.equation"})
        else:
            equations = proof

    def separate_citation_display(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("t") == "Cite":
                value["c"][1] = []
            for child in value.values():
                separate_citation_display(child)
        elif isinstance(value, list):
            for child in value:
                separate_citation_display(child)

    separate_citation_display(document)
    comparison = semantic_content_contract_from_ast(
        artifact_id, sources, json.dumps(document).encode(), html_registry=html_registry
    )
    projected_blocks = [
        *[list(block.tokens) for block in projected.blocks],
        *[block["tokens"] for note in projected.footnote_sources for block in note["blocks"]],
    ]
    projected_tokens = [token for block in projected_blocks for token in block]
    cursor = 0
    original_blocks = [
        *[list(block.tokens) for block in comparison.blocks],
        *[block["tokens"] for note in comparison.footnote_sources for block in note["blocks"]],
    ]
    for index, tokens in enumerate(original_blocks):
        position = next(
            (
                i
                for i in range(cursor, len(projected_tokens) - len(tokens) + 1)
                if projected_tokens[i : i + len(tokens)] == tokens
            ),
            None,
        )
        if position is None:
            findings.append({"code": "html.original.content", "block_index": index})
        else:
            cursor = position + len(tokens)
    projected_math = list(projected.mathematical_sources)
    cursor = 0
    for source_id, tex in original.mathematical_sources:
        display = equations.get(source_id)
        position = next(
            (
                i
                for i in range(cursor, len(projected_math))
                if (
                    projected_math[i] == (display["projected_id"], display["tex"])
                    if display is not None
                    else projected_math[i][1] == tex
                )
            ),
            None,
        )
        if position is None:
            findings.append({"code": "html.original.math", "source_id": source_id})
        else:
            cursor = position + 1
    from infrastructure.rendering._web_postprocess import deployed_figure_path

    projected_images = [target for _, target, _ in projected.image_sources]
    original_records = {row["source_id"]: row for row in original.registered_images}
    projected_records = {row["source_id"]: row for row in projected.registered_images}
    cursor = 0
    for source_id, target, _ in original.image_sources:
        # Legacy and reference-style images retain their authored target.
        # A v3 inline projection can also carry the exact writer destination.
        # Map only the authored side so other relative spellings stay distinct.
        destinations = (target, deployed_figure_path(target))
        position = next((i for i in range(cursor, len(projected_images)) if projected_images[i] in destinations), None)
        if position is None:
            findings.append({"code": "html.original.figure", "source_id": source_id})
        else:
            actual = projected_records.get(projected.image_sources[position][0])
            expected = original_records.get(source_id)
            if (actual is None) != (expected is None) or (
                actual is not None and expected is not None and actual != {**expected, "source_id": actual["source_id"]}
            ):
                findings.append({"code": "html.original.figure-registry", "source_id": source_id})
            cursor = position + 1
    projected_citations = [
        tuple(key for key in keys if not key.startswith(CROSS_REFERENCE_KEY_PREFIXES))
        for _, keys in projected.citation_sources
    ]
    projected_citations = [keys for keys in projected_citations if keys]
    projected_links = [target for _, target in projected.link_sources]
    citation_cursor = 0
    reference_cursor = 0
    text_cursor = 0
    for source_id, keys in original.citation_sources:
        references = [key for key in keys if key.startswith(CROSS_REFERENCE_KEY_PREFIXES)]
        bibliographic = tuple(key for key in keys if not key.startswith(CROSS_REFERENCE_KEY_PREFIXES))
        # The shipped filters resolve anchored cross-references to Link targets;
        # an undefined reference renders as literal Strong text and no link, so
        # the anchor is the independent resolution witness.
        anchored = [key for key in references if key.startswith(_ANCHORED_CROSSREF_PREFIXES)]
        resolved: list[int | None] = []
        for key in anchored:
            anchor = "#" + key
            position = next(
                (i for i in range(reference_cursor, len(projected_links)) if projected_links[i] == anchor), None
            )
            resolved.append(position)
            if position is not None:
                reference_cursor = position + 1
        for index, key in enumerate(anchored):
            if resolved[index] is not None or any(anchored[i] == key and resolved[i] is not None for i in range(index)):
                continue
            # pandoc-crossref renders a run of three or more references as a
            # numbered range and links only its endpoints, so a middle
            # reference stays resolved without carrying its own anchor. An
            # undefined reference has no anchor and renders as the explicit
            # ``¿key?`` marker, which keeps that case failing closed.
            bracketed = any(item is not None for item in resolved[:index]) and any(
                item is not None for item in resolved[index + 1 :]
            )
            marker = list(text_tokens("¿" + key + "?"))
            undefined = any(
                projected_tokens[i : i + len(marker)] == marker for i in range(len(projected_tokens) - len(marker) + 1)
            )
            if not bracketed or undefined:
                findings.append({"code": "html.original.reference", "source_id": source_id, "key": key})
        if not bibliographic:
            continue
        position = next(
            (i for i in range(citation_cursor, len(projected_citations)) if projected_citations[i] == bibliographic),
            None,
        )
        if position is not None:
            citation_cursor = position + 1
            continue
        visible = list(text_tokens("[" + "; ".join(bibliographic) + "]"))
        position = next(
            (
                i
                for i in range(text_cursor, len(projected_tokens) - len(visible) + 1)
                if projected_tokens[i : i + len(visible)] == visible
            ),
            None,
        )
        if position is None:
            findings.append({"code": "html.original.citation", "source_id": source_id})
        else:
            text_cursor = position + len(visible)
    if len(original.table_sources) != len(projected.table_sources):
        findings.append({"code": "html.original.table"})
    if len(original.footnote_sources) != len(projected.footnote_sources):
        findings.append({"code": "html.original.footnote"})
    link_cursor = 0
    for source_id, target in original.link_sources:
        position = next((i for i in range(link_cursor, len(projected_links)) if projected_links[i] == target), None)
        if position is None:
            findings.append({"code": "html.original.link", "source_id": source_id})
        else:
            link_cursor = position + 1
    blockers = [f"original-source: {blocker}" for blocker in original.blockers]
    from infrastructure.reporting.native_format_semantic_statements import statement_texts

    if web_comparison_ast is not None:
        blockers.extend(f"original-web-comparison: {blocker}" for blocker in comparison.blockers)
    if statement_texts(sources) or (crossref is not None and statement_texts(crossref[0])):
        from infrastructure.reporting.native_format_semantic_statement_projection import prove_statement_projection

        if web_comparison_ast is not None and (web_context is None or crossref is None):
            blockers.append("original-web-comparison: joint statement and diagram placement requires a witness")
        elif projected.artifact_id != artifact_id or not prove_statement_projection(
            sources, original_ast, projected, crossref, web_comparison_ast, web_context
        ):
            findings.append({"code": "html.original.statement"})
    return {
        "schema_version": (
            "template-html-original-source-survival-v1"
            if web_comparison_ast is None
            else "template-html-original-source-survival-web-v2"
        ),
        **(
            {"comparison_ast_sha256": hashlib.sha256(web_comparison_ast).hexdigest()}
            if web_comparison_ast is not None
            else {}
        ),
        **({"numbered_displays": equations} if equations else {}),
        "contract": original.to_dict(),
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }


def _bind_original(projected: SemanticContentContract, ast: bytes, survival: dict[str, Any]) -> SemanticContentContract:
    if survival["findings"]:
        raise ValueError(
            "source transformation lost original scientific obligations: " + json.dumps(survival["findings"])
        )
    return replace(
        projected,
        blockers=(*projected.blockers, *survival["blockers"]),
        original_ast_sha256=hashlib.sha256(ast).hexdigest(),
        original_source_occurrences=tuple(survival["contract"]["source_occurrences"]),
    )


def observe_original_source(
    root: Path,
    directory: Path,
    sources: tuple[tuple[str, bytes], ...],
    projected: SemanticContentContract,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    web_comparison_ast: bytes | None = None,
    web_context: WebComparison | None = None,
    crossref: CrossrefContext | None = None,
    html_registry: ArtifactSnapshot | None = None,
) -> tuple[SemanticContentContract, dict[str, Any]]:
    """Obtain an actual unfiltered pre-transform AST under the original deadline."""
    from infrastructure.core.files.secure_write import atomic_write_bytes_confined
    from infrastructure.reporting.native_format_acceptance_checks import native_tool_record
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    source = directory / "semantic-original-source.md"
    atomic_write_bytes_confined(root, source, original_source_bytes(sources), mode=0o600)
    args = [str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"]
    tool = native_tool_record(
        root, directory, "pandoc", args, env=env, deadline=deadline, run_id=run_id, purpose="semantic-original-pandoc"
    )
    if tool["exit_code"] != 0 or tool["original_exit_code"] != 0:
        raise ValueError("actual original source Pandoc parse failed")
    reader = SnapshotReader(root)
    ast = reader.read(tool["artifact"]["path"]).json_object()["stdout"].encode()
    ast_path = directory / "semantic-original-ast.json"
    atomic_write_bytes_confined(root, ast_path, ast, mode=0o600)
    ast_snapshot = reader.read(ast_path.relative_to(root).as_posix())
    source_snapshot = reader.read(source.relative_to(root).as_posix())
    survival = inspect_original_source(
        projected.artifact_id,
        sources,
        ast,
        projected,
        web_comparison_ast=web_comparison_ast,
        web_context=web_context,
        crossref=crossref,
        html_registry=html_registry,
    )
    bound = _bind_original(projected, ast, survival)
    if not reader.unchanged():
        raise ValueError("original source parse custody changed")
    return bound, {
        "schema_version": _ORIGINAL_SCHEMA if web_comparison_ast is None else _WEB_ORIGINAL_SCHEMA,
        "source": {"path": source_snapshot.relative, "sha256": source_snapshot.sha256},
        "ast": {"path": ast_snapshot.relative, "sha256": ast_snapshot.sha256},
        "tool": tool,
        "survival": survival,
    }


def _validate_survival_candidate_witness(recorded: object, survival: dict[str, Any]) -> None:
    """Compare candidate DATA only; this cannot admit original launch custody."""
    if recorded != survival:
        raise ValueError("original source occurrence/survival obligations changed")


def replay_original_source(
    root: Path,
    directory: Path,
    sources: tuple[tuple[str, bytes], ...],
    projected: SemanticContentContract,
    raw: dict[str, Any],
    reader: Any,
    *,
    run_id: str,
    custody: dict[str, str],
    env: dict[str, str],
    deadline: float,
    web_comparison_ast: bytes | None = None,
    web_context: WebComparison | None = None,
    crossref: CrossrefContext | None = None,
    html_registry: ArtifactSnapshot | None = None,
) -> SemanticContentContract:
    """Independently reparse original sources and all unsupported occurrences."""
    from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool
    from infrastructure.reporting.native_format_portable_custody import producer_path

    expected_schema = _ORIGINAL_SCHEMA if web_comparison_ast is None else _WEB_ORIGINAL_SCHEMA
    if raw.get("schema_version") != expected_schema:
        raise ValueError("original source occurrence custody is required")
    source, ast = _file(raw["source"], reader), _file(raw["ast"], reader)
    content = original_source_bytes(sources)
    if (
        source.path != directory / "semantic-original-source.md"
        or source.content != content
        or ast.path != directory / "semantic-original-ast.json"
    ):
        raise ValueError("original source/AST belongs to another source projection")
    args = [
        str(producer_path(custody, root, source.path)),
        "--from=markdown+tex_math_dollars+raw_tex+header_attributes",
        "--to=json",
    ]
    transcript = _tool(raw["tool"]["artifact"], reader, run_id, "pandoc", "semantic-original-pandoc", args)
    if transcript.get("stdout", "").encode() != ast.content:
        raise ValueError("original source AST differs from actual original parse stdout")
    survival = inspect_original_source(
        projected.artifact_id,
        sources,
        ast.content,
        projected,
        web_comparison_ast=web_comparison_ast,
        web_context=web_context,
        crossref=crossref,
        html_registry=html_registry,
    )
    _validate_survival_candidate_witness(raw.get("survival"), survival)
    with current_pandoc_reader(root, reader, env=env, deadline=deadline, purpose="html-original-ast") as current:
        local_source = current.runtime.freeze("source.md", content)
        process = current.tool("pandoc", [str(local_source), *args[1:]], "current-html-original-ast")
        independent = inspect_original_source(
            projected.artifact_id,
            sources,
            process["stdout"].encode(),
            projected,
            web_comparison_ast=web_comparison_ast,
            web_context=web_context,
            crossref=crossref,
            html_registry=html_registry,
        )
        expected = copy.deepcopy(survival)
        actual = copy.deepcopy(independent)
        expected["contract"].pop("ast_sha256", None)
        actual["contract"].pop("ast_sha256", None)
        if expected != actual:
            raise ValueError("independent original source occurrences or unsupported obligations differ")
    return _bind_original(projected, ast.content, survival)
