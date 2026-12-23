"""HTML Crossref record relationships and actual confined files. No fixture creates a live parser role."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.reporting.native_crossref_filter import BLOCKERS, SCHEMA
from infrastructure.reporting.native_crossref_pair import LEG_SCHEMA, PARENT_SCHEMA
from infrastructure.reporting.native_html_crossref import _document, _html_crossref_records, _parser_child
from infrastructure.reporting.native_loader_qualification import SCHEMA as LOADER_SCHEMA
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _ast(filename: str, text: str = "retained") -> bytes:
    return json.dumps(
        {
            "pandoc-api-version": [1, 23],
            "meta": {"bibliography": {"t": "MetaString", "c": filename}},
            "blocks": [{"t": "Plain", "c": [{"t": "Str", "c": text}]}],
        }
    ).encode()


def test_html_crossref_compares_full_filter_documents_with_only_exact_bibliography_relocation() -> None:
    original = "/original/semantic-bibliography-0.bib"
    current = "/current/bibliography-0.bib"
    expected = _document(_ast(original), ((original, b"refs"),))
    assert _document(_ast(current), ((current, b"refs"),)) == expected
    assert _document(_ast(current), ((current, b"different"),)) != expected
    assert _document(_ast(current, "changed"), ((current, b"refs"),)) != expected
    with pytest.raises(ValueError, match="one exact"):
        _document(_ast("/other/bibliography-0.bib"), ((current, b"refs"),))
    with pytest.raises(ValueError, match="repeats"):
        _document(b'{"blocks":[],"blocks":[]}', ())


def test_html_crossref_refuses_data_without_a_live_owner_or_clock(tmp_path: Path) -> None:
    for delta, error in ((30, ProjectionSourceUnsupported), (-1, TimeoutError)):
        with pytest.raises(error):
            _html_crossref_records(
                {},
                SnapshotReader(tmp_path),
                scope="scope",
                run_id="run",
                deadline=time.monotonic() + delta,
                replay=None,
            )


@pytest.mark.parametrize(
    "case",
    [
        "paired",
        "unsupported",
        "wrong-parent",
        "wrong-purpose",
        "wrong-leg",
        "wrong-slot",
        "missing-filter",
        "bare-leg",
        "missing-archive",
        "wrong-host",
        "missing-loaders",
        "wrong-tool",
        "wrong-input",
        "wrong-output",
        "different-source",
        "unqualified-pass",
    ],
)
def test_html_crossref_exact_parser_and_nested_stream_data(tmp_path: Path, case: str) -> None:
    directory = tmp_path / "output/readiness/filters"
    directory.mkdir(parents=True)

    def retain(label: str, value: object) -> dict[str, str]:
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        path = directory / label
        path.write_bytes(raw)
        return {"path": path.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(raw).hexdigest()}

    parser = retain(
        "parser.json",
        {"tool": "pandoc", "purpose": "semantic-pandoc", "run_id": "run", "command": ["pandoc", "--filter", "wrapper"]},
    )
    baseline_parser = retain("baseline.json", {"purpose": "baseline-semantic-pandoc"})
    source = ["commit", "identity"]
    selected = {"path": "/tools/pandoc-crossref", "sha256": "a" * 64}
    unpaired = case in {"unsupported", "unqualified-pass"}
    archive = None
    if not unpaired and case != "missing-archive":
        archive = retain(
            "archive.json",
            {
                "host": {"system": "Darwin" if case == "wrong-host" else "Linux"},
                "source_binding": source,
                "run_id": "run",
                "executable_observation": selected,
            },
        )
    specification = retain(
        "specification.json",
        {
            "run_id": "run",
            "scope": "scope",
            "output_format": "json",
            "provider_archive": archive,
            "crossref": selected,
        },
    )
    stdin = retain("input.json", _ast("refs.bib", "input"))
    stdout = retain("output.json", _ast("refs.bib", "output"))
    tools = [retain("headers.json", {}), retain("compiler.json", {})]
    pairs = []
    for index, purpose in enumerate(("crossref-filter-version", "crossref-filter-json")):
        tools.append(retain("baseline-" + purpose, {"purpose": "baseline-" + purpose}))
        tools.append(
            retain(
                purpose,
                {
                    "tool": "pandoc-crossref",
                    "purpose": purpose,
                    "run_id": "run",
                    "executable": selected["path"],
                    "executable_sha256": selected["sha256"],
                    "command": [selected["path"], "--version" if index == 0 else "json"],
                    "consumed_input_artifacts": [{"artifact": stdin}],
                    "raw_stdout": stdout,
                },
            )
        )
        pairs.append(
            retain(
                "pair-" + purpose,
                {
                    "schema_version": LOADER_SCHEMA,
                    "purpose": purpose,
                    "tool": "pandoc-crossref",
                    "source_binding": source,
                    "run_id": "run",
                    "baseline_tool": tools[-2],
                    "observed_tool": tools[-2] if case == "wrong-tool" else tools[-1],
                },
            )
        )
    blockers = list(BLOCKERS) if case == "unsupported" else []
    payload = {
        "schema_version": SCHEMA,
        "run_id": "run",
        "specification_sha256": specification["sha256"],
        "output_format": "json",
        "provider_archive": archive,
        "blockers": blockers,
        "loader_qualifications": None if unpaired or case == "missing-loaders" else pairs,
        "tool_artifacts": tools,
        "input": stdout if case == "wrong-input" else stdin,
        "output": stdin if case == "wrong-output" else stdout,
    }
    leg = {
        "schema_version": SCHEMA if unpaired else LEG_SCHEMA,
        "specification": specification,
        "observation": retain("observed.json", payload),
        "parent_tool": baseline_parser if case == "wrong-parent" else parser,
        "blockers": blockers,
    }
    if not unpaired:
        leg["pair_invocation"] = {
            "slot": 0 if case == "wrong-slot" else 1,
            "claim": "observed",
            "declaration": "pair",
            "launcher": "wrapper",
        }
    observed = retain("leg.json", leg)
    baseline = retain(
        "baseline-leg.json",
        {
            "schema_version": LEG_SCHEMA,
            "parent_tool": baseline_parser,
            "pair_invocation": {"slot": 0, "claim": "baseline", "declaration": "pair", "launcher": "wrapper"},
            "blockers": [],
        },
    )
    qualification = retain(
        "qualification.json",
        {
            "schema_version": LOADER_SCHEMA,
            "tool": "pandoc",
            "run_id": "run",
            "source_binding": source,
            "purpose": "semantic-pandoc",
            "baseline_tool": baseline_parser,
            "observed_tool": parser,
            "crossref_filters": [observed, baseline] if case == "wrong-leg" else [baseline, observed],
        },
    )
    envelope = retain(
        "envelope.json",
        {
            "schema_version": PARENT_SCHEMA,
            "scope": "scope",
            "run_id": "run",
            "filter": observed,
            "parent_loader_qualification": qualification,
        },
    )
    reader = SnapshotReader(tmp_path)

    def read_child() -> dict[str, Any]:
        return _parser_child(
            reader,
            {} if case == "missing-filter" else observed if unpaired or case == "bare-leg" else envelope,
            parser,
            purpose="semantic-config-metadata-pandoc" if case == "wrong-purpose" else "semantic-pandoc",
            scope="scope",
            run_id="run",
            source_binding=["other", "identity"] if case == "different-source" else source,
        )

    if case in {"paired", "unsupported"}:
        assert read_child() == payload
        assert blockers == ([] if case == "paired" else list(BLOCKERS))
        assert reader.unchanged()
    else:
        with pytest.raises(ValueError):
            read_child()


def test_html_crossref_requires_completed_matching_roles(tmp_path: Path) -> None:
    from infrastructure.reporting.native_html_crossref import HTMLFilterReplay

    reader = SnapshotReader(tmp_path)
    deadline = time.monotonic() + 30
    replay = HTMLFilterReplay(reader, scope="scope", run_id="run", deadline=deadline)
    with pytest.raises(ValueError, match="completed comparisons"):
        replay.require(reader, scope="scope", run_id="run", deadline=deadline, claims={"semantic-pandoc": "a" * 64})
    with pytest.raises(ProjectionSourceUnsupported):
        replay.authenticate("semantic-pandoc", {})


def test_html_split_pages_bind_one_immutable_parse_per_reader_and_require_every_page(tmp_path: Path) -> None:
    """Exercise the in-memory data boundary. No parser claim is admitted by this fixture."""
    from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
    from infrastructure.reporting.native_format_semantic_source import _parser_snapshot
    from infrastructure.reporting.native_html_parse_cohort import HTMLParseCohort

    index = NativeArtifact("manuscript:html", "html", "web/index.html")
    section = NativeArtifact("section:intro.md:html", "html", "web/intro.html")
    reveal = NativeArtifact("section:intro.md:reveal", "html", "slides/intro.html")
    roster = (index, section, reveal)
    with pytest.raises(ValueError, match="one manuscript"):
        HTMLParseCohort((section, index), tmp_path)
    with pytest.raises(ValueError, match="distinct sections"):
        HTMLParseCohort((index, section, section), tmp_path)
    reader = SnapshotReader(tmp_path)
    deadline = time.monotonic() + 60
    attempt = tmp_path / "output/readiness/attempt"
    first_directory = attempt / "observer-0000"
    first_directory.mkdir(parents=True)
    source = first_directory / "semantic-source.md"
    snapshot = _parser_snapshot(reader, source, b"# Intro\n\n-2", shared=False)
    binding = {"path": snapshot.relative, "sha256": snapshot.sha256}
    semantic: dict[str, Any] = {
        "body": {
            "schema_version": "data",
            "source": binding,
            "ast": {"sha256": "a" * 64},
            "tool": {"purpose": "semantic-pandoc"},
            "filters": [],
            "bibliographies": [],
            "crossref_filter": None,
            "contract": {"id": index.id},
        },
        "source_metadata": {"config_custody": binding, "contract": {"id": index.id}},
    }

    def begin(group: HTMLParseCohort, ordinal: int, **overrides: Any) -> Any:
        args: dict[str, Any] = dict(run_id="run", deadline=deadline, env={"PATH": "/bin"}, custody={"root": "original"})
        return group.begin(
            tmp_path,
            attempt / f"observer-{ordinal:04d}",
            "templates/template_code",
            roster[ordinal],
            reader,
            **{**args, **overrides},
        )

    group = HTMLParseCohort(roster, attempt)
    with pytest.raises(ValueError, match="ordered"):
        begin(group, 1)
    with pytest.raises(TimeoutError):
        begin(group, 0, deadline=time.monotonic() - 1)
    first = begin(group, 0)
    assert not first.shared and first.directory == first_directory
    with pytest.raises(ValueError, match="independently"):
        _ = first.current_body
    with pytest.raises(ValueError, match="ordered"):
        begin(group, 1)
    data = _ast("references.bib", "reader value -2")
    first.retain_current_body(data)
    with pytest.raises(ValueError, match="only the first"):
        first.retain_current_body(_ast("references.bib", "+2"))
    group.complete(first, semantic)
    with pytest.raises(ValueError, match="roster"):
        group.finish()
    for override in (
        {"run_id": "other"},
        {"env": {"PATH": "/other"}},
        {"deadline": deadline + 1},
        {"custody": None},
        {"custody": {"root": "substituted"}},
    ):
        with pytest.raises(ValueError, match="operation"):
            begin(group, 1, **override)
    later = begin(group, 1)
    assert later.shared and later.directory == first.directory
    assert later.current_body == data and later.replay is first.replay
    later.body["source"]["sha256"] = "b" * 64
    assert later.body["source"] == binding and later.metadata["config_custody"] == binding
    assert _parser_snapshot(reader, source, snapshot.content, shared=True).sha256 == snapshot.sha256
    with pytest.raises(ValueError, match="parser bytes"):
        _parser_snapshot(reader, source, b"# Intro\n\n+2", shared=True)
    group.complete(
        later,
        {
            "body": {**semantic["body"], "contract": {"id": section.id}},
            "source_metadata": {**semantic["source_metadata"], "contract": {"id": section.id}},
        },
    )
    assert begin(group, 2) is None
    group.finish()
    with pytest.raises(ValueError, match="ordered"):
        begin(group, 0)
    for role, field in (("body", "ast"), ("body", "tool"), ("body", "filters"), ("source_metadata", "config_custody")):
        other = HTMLParseCohort(roster, attempt)
        start = begin(other, 0)
        assert start.replay is not first.replay
        start.retain_current_body(data)
        other.complete(start, semantic)
        next_page = begin(other, 1)
        with pytest.raises(ValueError, match="substituted"):
            other.complete(next_page, {**semantic, role: {**semantic[role], field: {"changed": True}}})
        with pytest.raises(ValueError, match="roster"):
            other.finish()
    source.write_bytes(b"# Intro\n\n+2")
    with pytest.raises(ValueError, match="changed"):
        other.complete(next_page, semantic)


def test_native_worker_can_resolve_observer_paths_at_runtime(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_acceptance_worker_artifacts import observe_native_deliverables

    paths = observe_native_deliverables.__globals__["original_observer_paths"]
    assert paths(tmp_path, {"observer_tools": {"frozen_epub_engine": "engine"}}) == {
        "epubcheck_jar": None,
        "java_executable": None,
        "frozen_epub_engine": tmp_path / "engine",
    }
