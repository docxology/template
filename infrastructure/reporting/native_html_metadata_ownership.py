"""Account for HTML metadata after genuine body and independent config parses.

This module consumes DATA. The enclosing adapter still owns command, filter
custody, live replay and config admission. A typed assignment transfers a
projected requirement to that witness. It never qualifies an original AST.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Sequence

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_content_contracts import NativeContentContract, SemanticContentContract
from infrastructure.reporting.native_format_html_metadata import is_split_html_page
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

# Complete JSON writer configuration inserted by the reviewed pandoc-crossref
# profile. Include every typed template node, even its OpenXML alignment cell.
# A new profile, additional field or changed template requires separate review.
_CROSSREF_DEFAULTS = "bc9b148c74dee0de31eabb6566567eec37cec2419434386f3438f0a0125aa6b8"


@dataclass(frozen=True)
class MetadataInputs:
    """Exact command and source-side filter observations from the same attempt."""

    command: tuple[str, ...]
    authored: frozenset[str]
    streams: tuple[dict[str, Any], dict[str, Any]] | None


def retained_inputs(
    reader: SnapshotReader, body: dict[str, Any], separate: dict[str, str] | None, command: list[str]
) -> MetadataInputs:
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    original = _file(body["original_source"]["ast"], reader).json_object()
    if not isinstance(original.get("meta"), dict):
        raise ValueError("original HTML parse omitted its native metadata")
    inputs = MetadataInputs(tuple(command), frozenset(original["meta"]), None)
    first = body["crossref_filter"]
    if first is None and separate is None and "--filter" not in command:
        return inputs
    if first is None or separate is None or first == separate or command.count("--filter") != 1:
        raise ValueError("HTML metadata needs separate body and config filter children")
    from infrastructure.reporting.native_crossref_pair import parent_observation
    from infrastructure.reporting.native_crossref_worker import filter_json

    def read(binding: dict[str, str]) -> tuple[bytes, bytes]:
        parent = parent_observation(binding, reader)
        child = _file(parent["observation"], reader).json_object()
        if child["output_format"] != "json":
            raise ValueError("HTML metadata requires the JSON filter writer")
        return _file(child["input"], reader).content, _file(child["output"], reader).content

    before, after = read(first)
    if (before, after) != read(separate):
        raise ValueError("HTML body and metadata filter streams differ")
    return replace(inputs, streams=(filter_json(before), filter_json(after)))


def metadata_assignments(
    bound: dict[str, Any],
    body: dict[str, Any],
    bibliographies: tuple[tuple[str, bytes], ...],
    inputs: MetadataInputs,
) -> dict[str, dict[str, str]]:
    """Bind literal config, exact writer options, and a closed filter delta."""
    expected = [*bound["pandoc_args"]]
    if bibliographies:
        expected.append("--metadata=link-citations:true")
    if (
        [item for item in inputs.command if item.startswith("--metadata=")] != expected
        or [item for item in inputs.command if item.startswith("--bibliography=")]
        != [f"--bibliography={name}" for name, _ in bibliographies]
        or inputs.command.count("--to=json") != 1
        or inputs.command.count("--filter") != int(inputs.streams is not None)
    ):
        raise ValueError("HTML metadata command differs from the consumed config and bibliography")

    metadata = body["meta"]
    roles: dict[str, dict[str, str]] = {}

    def assign(key: str, role: str, value: Any) -> None:
        digest = canonical_digest(value)
        if key in metadata and key not in inputs.authored and canonical_digest(metadata[key]) == digest:
            roles[key] = {"role": role, "payload_sha256": digest}

    supplied = metadata
    if inputs.streams is not None:
        before, after = inputs.streams
        supplied = before["meta"]
        if (
            before["pandoc-api-version"] != after["pandoc-api-version"]
            or after["pandoc-api-version"] != body["pandoc-api-version"]
            or canonical_digest(after["meta"]) != canonical_digest(metadata)
            or any(
                key not in metadata or canonical_digest(metadata[key]) != canonical_digest(value)
                for key, value in supplied.items()
            )
        ):
            raise ValueError("HTML filter changed existing metadata or its final native projection")
        added = {key: value for key, value in metadata.items() if key not in supplied}
        if body["pandoc-api-version"] == [1, 23, 1, 2] and canonical_digest(added) == _CROSSREF_DEFAULTS:
            for key, value in added.items():
                assign(key, "pandoc-crossref-json-default", value)

    by_key: dict[str, list[dict[str, str]]] = {}
    for record in bound["records"]:
        by_key.setdefault(record["key"], []).append(record)
    split = is_split_html_page(bound.get("artifact_id"))
    for key, records in by_key.items():
        if key in supplied and all(row.get("native_text") == row["value"] for row in records):
            values = [{"t": "MetaString", "c": row["value"]} for row in records]
            role = "config-page"
            if split:
                role = "config-index-body" if key in {"title", "subtitle"} else "config-inherited-head"
            assign(key, role, values[0] if len(values) == 1 else {"t": "MetaList", "c": values})
    if "linkReferences" not in supplied or (bibliographies and "link-citations" not in supplied):
        raise ValueError("HTML parser lost an explicit metadata flag")
    if "--metadata=linkReferences:true" in expected:
        assign("linkReferences", "config-argv", {"t": "MetaBool", "c": True})
    if bibliographies and "--citeproc" in inputs.command:
        assign("link-citations", "citeproc-argv", {"t": "MetaBool", "c": True})
        if "bibliography" in supplied:
            paths = [{"t": "MetaString", "c": name} for name, _ in bibliographies]
            assign("bibliography", "bibliography-argv", {"t": "MetaList", "c": paths})
    return roles


def remaining_blockers(
    blockers: Sequence[str], placements: Sequence[tuple[int, str, str]], metadata: dict[str, Any] | None
) -> tuple[str, ...]:
    """Resolve only the exact projected slots assigned by this page's witness."""
    if metadata is None or "metadata_assignments" not in metadata:
        return tuple(blockers)
    if canonical_digest({k: v for k, v in metadata.items() if k != "digest"}) != metadata["digest"]:
        raise ValueError("HTML metadata assignments changed")
    assigned = metadata["metadata_assignments"]
    resolved: set[int] = set()
    for index, key, digest in placements:
        if key not in assigned:
            continue
        if (
            assigned[key]["payload_sha256"] != digest
            or blockers[index] != f"ast:meta/{key}: independent metadata page placement unsupported"
        ):
            raise ValueError("HTML projected metadata differs from its independent witness")
        resolved.add(index)
    return tuple(value for index, value in enumerate(blockers) if index not in resolved)


def bind_projected_metadata(contract: NativeContentContract, metadata: dict[str, Any]) -> SemanticContentContract:
    """Keep raw body blockers intact in the observation before page binding."""
    if not isinstance(contract, SemanticContentContract):
        raise ValueError("HTML page metadata requires the semantic source contract")
    if metadata.get("artifact_id") != contract.artifact_id:
        raise ValueError("HTML metadata belongs to another page")
    remaining = remaining_blockers(contract.blockers, contract.metadata_placements, metadata)
    return replace(contract, blockers=remaining, metadata_placements=())
