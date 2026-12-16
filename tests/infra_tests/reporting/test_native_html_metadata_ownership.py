"""Typed metadata assignment controls using the actual JSON writer extension."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_html_metadata import compile_html_config_metadata
from infrastructure.reporting.native_format_html_source_metadata import metadata_contract
from infrastructure.reporting.native_html_metadata_ownership import MetadataInputs, bind_projected_metadata

SOURCES = (("report.md", b"Observations.\n"), ("refs.bib", b"@book{r,title={Book}}\n"))
BIBS = (("/held/refs.bib", SOURCES[1][1]),)
CONFIG = b"paper:\n  title: Two words\n  subtitle: Evidence\n  description: Summary\nauthors:\n  - Doe\n"


def _document(meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "pandoc-api-version": [1, 23, 1, 2],
        "meta": meta,
        "blocks": [{"t": "Para", "c": [{"t": "Str", "c": "Observations."}]}],
    }


def _bytes(document: dict[str, Any]) -> bytes:
    return json.dumps(document).encode()


def _case() -> tuple[dict[str, Any], dict[str, Any], MetadataInputs]:
    source = compile_html_config_metadata("config.yaml", CONFIG)
    command = (
        "pandoc",
        "report.md",
        "--to=json",
        *source["pandoc_args"],
        "--filter",
        "pandoc-crossref",
        "--bibliography=/held/refs.bib",
        "--citeproc",
        "--metadata=link-citations:true",
    )
    before = {
        "title": {"t": "MetaString", "c": "Two words"},
        "pagetitle": {"t": "MetaString", "c": "Two words"},
        "subtitle": {"t": "MetaString", "c": "Evidence"},
        "description": {"t": "MetaString", "c": "Summary"},
        "lang": {"t": "MetaString", "c": "en"},
        "author": {"t": "MetaString", "c": "Doe"},
        "link-citations": {"t": "MetaBool", "c": True},
        "linkReferences": {"t": "MetaBool", "c": True},
        "bibliography": {"t": "MetaList", "c": [{"t": "MetaString", "c": "/held/refs.bib"}]},
    }
    # Only the typed additions in the two identical observed JSON filter pairs.
    # Input sha256 7f2cc6dc841b863f76798113b07922ffcc42211d888ab71bcb8af47a74a5f781
    # Output sha256 341f46b1c5b98944605e1e06c96d30049b235bd3401bc32d835db2efeac23d35
    delta = json.loads(Path(__file__).with_name("native_html_crossref_defaults.json").read_bytes())
    after = _document({**before, **delta})
    return source, after, MetadataInputs(command, frozenset(), (_document(before), after))


def test_exact_profile_transfers_only_projected_placements() -> None:
    source, document, inputs = _case()
    raw = _bytes(document)
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    assert not metadata["blockers"]
    assigned = metadata["metadata_assignments"]
    assert len(assigned) == 77
    assert assigned["title"]["role"] == "config-page"
    assert assigned["linkReferences"]["role"] == "config-argv"
    assert assigned["eqnBlockTemplate"]["role"] == "pandoc-crossref-json-default"
    assert any(row["tag"] == "RawBlock" for row in metadata["native_metadata_occurrences"])
    projected = semantic_content_contract_from_ast("manuscript:html", SOURCES, raw)
    assert len(projected.blockers) == 75
    retained = ("original-source: " + projected.blockers[0], "independent image blocker")
    contract = replace(projected, blockers=(*projected.blockers, *retained))
    effective = bind_projected_metadata(contract, metadata)
    assert effective.blockers == retained
    assert effective.source_occurrences == contract.source_occurrences
    assert len(contract.blockers) == 77
    split = semantic_content_contract_from_ast("section:two.md:html", SOURCES, _bytes(_document({})))
    with pytest.raises(ValueError, match="another page"):
        bind_projected_metadata(split, metadata)


@pytest.mark.parametrize("kind", ("altered", "added", "passed-through", "removed", "wrong-api", "without-filter"))
def test_crossref_name_alone_never_qualifies(kind: str) -> None:
    source, document, inputs = _case()
    assert inputs.streams is not None
    if kind == "altered":
        document["meta"]["figureTitle"]["c"][0]["c"] = "Altered"
    elif kind == "added":
        document["meta"]["date"] = {"t": "MetaString", "c": "Tomorrow"}
    elif kind == "passed-through":
        inputs.streams[0]["meta"]["figureTitle"] = document["meta"]["figureTitle"]
    elif kind == "removed":
        del document["meta"]["figPrefix"]
    elif kind == "wrong-api":
        for stream in inputs.streams:
            stream["pandoc-api-version"] = [1, 23]
    else:
        command = tuple(value for value in inputs.command if value not in ("--filter", "pandoc-crossref"))
        inputs = replace(inputs, command=command, streams=None)
    raw = _bytes(document)
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    assert "figureTitle" not in metadata["metadata_assignments"]
    assert any("figureTitle" in reason for reason in metadata["blockers"])
    projected = semantic_content_contract_from_ast("manuscript:html", SOURCES, raw)
    assert any("figureTitle" in reason for reason in bind_projected_metadata(projected, metadata).blockers)


def test_source_collision_config_drift_and_boolean_type_remain_blocked() -> None:
    source, document, inputs = _case()
    assert inputs.streams is not None
    for stream in inputs.streams:
        stream["meta"]["author"] = {"t": "MetaString", "c": "Another author"}
        stream["meta"]["linkReferences"] = {"t": "MetaBool", "c": 1}
    raw = _bytes(document)
    inputs = replace(inputs, authored=frozenset({"title", "figureTitle"}))
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    for key in ("author", "title", "linkReferences", "figureTitle"):
        assert key not in metadata["metadata_assignments"]
        assert any(f"native metadata {key}:" in reason for reason in metadata["blockers"])


def test_divergent_independent_parse_argv_filter_and_projected_payload_refuse() -> None:
    source, document, inputs = _case()
    raw = _bytes(document)
    altered = raw.replace(b"Two words", b"Lost words")
    with pytest.raises(ValueError, match="parse metadata differ"):
        metadata_contract(source, raw, altered, BIBS, inputs=inputs)
    with pytest.raises(ValueError, match="command differs"):
        metadata_contract(source, raw, raw, BIBS, inputs=replace(inputs, command=inputs.command[:-1]))
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    projected = semantic_content_contract_from_ast("manuscript:html", SOURCES, altered)
    with pytest.raises(ValueError, match="differs from its independent witness"):
        bind_projected_metadata(projected, metadata)
    assert inputs.streams is not None
    inputs.streams[0]["meta"]["title"] = {"t": "MetaString", "c": "Not the output"}
    with pytest.raises(ValueError, match="changed existing metadata"):
        metadata_contract(source, raw, raw, BIBS, inputs=inputs)


@pytest.mark.parametrize("ordinal", (0, 1))
def test_split_pages_inherit_the_head_but_never_index_body_glyphs(ordinal: int) -> None:
    from infrastructure.rendering._web_source_context import source_context_tokens, split_canonical_html
    from infrastructure.reporting.native_format_html_glyph_contours import compile_source_character_runs
    from infrastructure.reporting.native_format_html_metadata import inspect_html_metadata, replay_html_metadata

    bodies = (b"Observations.", b"Results.")
    head = (
        '<html lang="en"><head><title>Two words</title><meta name="author" content="Doe">'
        '<meta name="description" content="Summary"></head><body>'
    )
    generated = (
        '<header id="title-block-header"><h1 class="title">Two words</h1>'
        '<p class="subtitle">Evidence</p><p class="author">Doe</p></header><nav id="TOC">Contents</nav>'
    )
    sections = "".join(
        f"<!--{start}--><p>{body.decode()}</p><!--{end}-->"
        for body, (start, end) in zip(bodies, source_context_tokens(bodies), strict=True)
    )
    index, pages = split_canonical_html(head + generated + sections + "</body></html>", bodies)
    assert generated in index
    assert pages[ordinal] == head + f"<p>{bodies[ordinal].decode()}</p></body></html>"
    fields: dict[str, Any] = {
        "lang": "en",
        "title": ["Two words"],
        "description": ["Summary"],
        "author_meta": ["Doe"],
        "index_nodes": [],
        "title_block": [],
        "subtitle": [],
        "author": [],
    }
    dom = {"config_metadata": fields, "text": [{"text": bodies[ordinal].decode()}]}
    artifact_id = f"section:{ordinal}.md:html"
    source = compile_html_config_metadata("config.yaml", CONFIG, artifact_id=artifact_id)
    literal = inspect_html_metadata(dom, source)
    assert replay_html_metadata(dom, "config.yaml", CONFIG, literal, artifact_id=artifact_id) == literal
    index_source, document, inputs = _case()
    assert source["records"] == index_source["records"]
    assert source["pandoc_args"] == index_source["pandoc_args"]
    raw = _bytes(document)
    combined = metadata_contract(index_source, raw, raw, BIBS, inputs=inputs)
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    assert metadata["native_metadata_occurrences"] == combined["native_metadata_occurrences"]
    assert metadata["metadata_assignments"]["author"]["role"] == "config-inherited-head"
    assert metadata["metadata_assignments"]["title"]["role"] == "config-index-body"
    # Only the first source owns document YAML in the projected body AST.
    projected = raw if ordinal == 0 else _bytes(_document({}))
    contract = semantic_content_contract_from_ast(artifact_id, SOURCES, projected)
    assert not bind_projected_metadata(contract, metadata).blockers
    observed = inspect_html_metadata(dom, metadata)
    assert not observed["findings"] and not observed["blockers"]
    assert observed["source_text_indices"] == []
    assert inspect_html_metadata(dom, combined)["findings"]
    assert [row["flow"] for row in compile_source_character_runs(raw, metadata)["runs"]] == ["body"]
    assert [row["flow"] for row in compile_source_character_runs(raw, combined)["runs"]] == [
        "body",
        "meta:title",
        "meta:subtitle",
        "meta:author:1",
    ]
    for key, bad in (
        ("lang", "fr"),
        ("author_meta", []),
        ("title", ["Changed"]),
        ("description", ["Lost"]),
        ("title_block", [{}]),
        ("subtitle", [{}]),
        ("author", [{}]),
        ("index_nodes", ["TOC"]),
        ("index_nodes", ["title-block-header"]),
    ):
        changed = {**dom, "config_metadata": {**fields, key: bad}}
        assert inspect_html_metadata(changed, metadata)["findings"]


def test_split_metadata_keeps_unsupported_fields_in_dom_and_glyph_obligations() -> None:
    from infrastructure.reporting.native_format_html_glyph_contours import compile_source_character_runs
    from infrastructure.reporting.native_format_html_metadata import inspect_html_metadata

    _, document, inputs = _case()
    assert inputs.streams is not None
    for stream in inputs.streams:
        stream["meta"]["date"] = {"t": "MetaString", "c": "Future"}
    raw = _bytes(document)
    source = compile_html_config_metadata("config.yaml", CONFIG, artifact_id="section:nested/one.md:html")
    metadata = metadata_contract(source, raw, raw, BIBS, inputs=inputs)
    assert any("native metadata date:" in item for item in metadata["blockers"])
    assert inspect_html_metadata({"config_metadata": {}}, metadata)["blockers"] == metadata["blockers"]
    glyphs = compile_source_character_runs(raw, metadata)
    assert all(item in glyphs["blockers"] for item in metadata["blockers"])
