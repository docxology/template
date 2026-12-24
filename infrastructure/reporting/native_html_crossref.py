"""Bind HTML Crossref evidence to each genuine parser and its independent current execution.

Only the live Source producer and the externally authenticated Original reader
can supply the parser roles. The records below describe their completed calls.
"""

from __future__ import annotations

import json
import platform
from typing import TYPE_CHECKING, Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_crossref_filter import BLOCKERS, SCHEMA
from infrastructure.reporting.native_crossref_pair import LEG_SCHEMA, PARENT_SCHEMA, parent_observation
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_format_html_source_metadata import METADATA_PURPOSE, portable_metadata_document
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_current_pandoc import CurrentPandocReader
    from infrastructure.reporting.native_html_parse_cohort import HTMLParsePage

_Bibliographies = tuple[tuple[str, bytes], ...]


def _parser_child(
    reader: SnapshotReader,
    binding: dict[str, str],
    parser: dict[str, str],
    *,
    purpose: str,
    scope: str,
    run_id: str,
    source_binding: list[str],
) -> dict[str, Any]:
    """Check DATA relationships only, after the actual parent and child have closed."""
    from infrastructure.reporting.native_loader_qualification import SCHEMA as LOADER_SCHEMA

    envelope = _file(binding, reader).json_object()
    parent = parent_observation(binding, reader)
    tool = _file(parser, reader).json_object()
    spec = _file(parent["specification"], reader).json_object()
    child = _file(parent["observation"], reader).json_object()
    if (
        parent["parent_tool"] != parser
        or tool["tool"] != "pandoc"
        or tool["purpose"] != purpose
        or tool["run_id"] != run_id
        or tool["command"].count("--filter") != 1
        or spec["scope"] != scope
        or spec["run_id"] != run_id
        or spec["output_format"] != "json"
        or child["schema_version"] != SCHEMA
        or child["run_id"] != run_id
        or child["specification_sha256"] != parent["specification"]["sha256"]
        or child["output_format"] != "json"
        or child["provider_archive"] != spec["provider_archive"]
        or child["blockers"] != parent["blockers"]
    ):
        raise ValueError("HTML Crossref child differs from its actual parser, scope or output format")
    if envelope["schema_version"] == SCHEMA:
        if (
            child["blockers"] != list(BLOCKERS)
            or child["provider_archive"] is not None
            or child["loader_qualifications"] is not None
        ):
            raise ValueError("unpaired HTML Crossref cannot claim loader or provider custody")
        return child
    if (
        envelope["schema_version"] != PARENT_SCHEMA
        or envelope["scope"] != scope
        or envelope["run_id"] != run_id
        or parent["schema_version"] != LEG_SCHEMA
        or type(parent["pair_invocation"]["slot"]) is not int
        or parent["pair_invocation"]["slot"] != 1
        or child["blockers"] != []
    ):
        raise ValueError("HTML Crossref requires the observed leg of its qualified Pandoc parent")
    qualification = _file(envelope["parent_loader_qualification"], reader).json_object()
    legs = qualification["crossref_filters"]
    if (
        qualification["schema_version"] != LOADER_SCHEMA
        or qualification["run_id"] != run_id
        or qualification["source_binding"] != source_binding
        or qualification["tool"] != "pandoc"
        or qualification["purpose"] != purpose
        or qualification["observed_tool"] != parser
        or not isinstance(legs, list)
        or len(legs) != 2
        or legs[0] == legs[1]
        or legs[1] != envelope["filter"]
    ):
        raise ValueError("HTML Crossref parent qualification substituted a parser or filter leg")
    baseline = _file(legs[0], reader).json_object()
    first = baseline["pair_invocation"]
    second = parent["pair_invocation"]
    if (
        baseline["schema_version"] != LEG_SCHEMA
        or baseline["parent_tool"] != qualification["baseline_tool"]
        or baseline["parent_tool"] == parser
        or type(first["slot"]) is not int
        or first["slot"] != 0
        or first["declaration"] != second["declaration"]
        or first["launcher"] != second["launcher"]
        or first["claim"] == second["claim"]
        or baseline["blockers"] != []
    ):
        raise ValueError("HTML Crossref baseline and observed filter legs differ")
    archive = _file(child["provider_archive"], reader).json_object()
    pairs = child["loader_qualifications"]
    tools = child["tool_artifacts"]
    if (
        archive["host"]["system"] != "Linux"
        or archive["run_id"] != run_id
        or archive["source_binding"] != qualification["source_binding"]
        or archive["executable_observation"]["sha256"] != spec["crossref"]["sha256"]
        or not isinstance(pairs, list)
        or len(pairs) != 2
        or not isinstance(tools, list)
        or len(tools) != 6
    ):
        raise ValueError("HTML Crossref requires the actual Linux provider and both nested loader pairs")
    for index, role in enumerate(("crossref-filter-version", "crossref-filter-json")):
        pair = _file(pairs[index], reader).json_object()
        tool = _file(tools[3 + 2 * index], reader).json_object()
        if (
            pair["schema_version"] != LOADER_SCHEMA
            or pair["run_id"] != run_id
            or pair["source_binding"] != qualification["source_binding"]
            or pair["tool"] != "pandoc-crossref"
            or pair["purpose"] != role
            or pair["baseline_tool"] != tools[2 + 2 * index]
            or pair["observed_tool"] != tools[3 + 2 * index]
            or tool["tool"] != "pandoc-crossref"
            or tool["purpose"] != role
            or tool["run_id"] != run_id
            or tool["executable"] != spec["crossref"]["path"]
            or tool["executable_sha256"] != spec["crossref"]["sha256"]
            or tool["command"][1:] != (["--version"] if index == 0 else ["json"])
        ):
            raise ValueError("HTML Crossref nested loader pair differs from the actual child invocation")
        if index == 1:
            raw = tool["raw_stdout"]
            if (
                _file(child["input"], reader).content
                != _file(tool["consumed_input_artifacts"][0]["artifact"], reader).content
                or _file(child["output"], reader).content
                != _file({"path": raw["path"], "sha256": raw["sha256"]}, reader).content
            ):
                raise ValueError("HTML Crossref filter JSON differs from the actual nested streams")
    return child


def _document(raw: bytes, bibliographies: _Bibliographies) -> str:
    """Compare the entire filter document, allowing only authenticated CLI bibliography relocation."""
    from infrastructure.reporting.native_crossref_worker import filter_json

    filter_json(raw)
    document = portable_metadata_document(raw, bibliographies)
    return json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":"))


class HTMLFilterReplay:
    """One live comparison sequence, private to one admitted HTML witness."""

    def __init__(self, reader: SnapshotReader, *, scope: str, run_id: str, deadline: float):
        self.reader = reader
        self.operation = reader.native_operation
        self.scope = scope
        self.run_id = run_id
        self.deadline = deadline
        self._pending: dict[str, tuple[str, dict[str, Any]]] = {}
        self._completed: dict[str, str] = {}
        self._next_page = 0

    def authenticate(self, purpose: str, role: dict[str, Any]) -> None:
        from infrastructure.reporting.native_crossref_replay import CrossrefFilterReaderOperation
        from infrastructure.reporting.native_format_joint_source import require_native_operation

        owner = require_native_operation(self.reader)
        if owner is not self.operation or owner.deadline != self.deadline:
            raise ValueError("HTML Crossref lost its authenticated Original reader")
        if purpose in self._pending or purpose in self._completed:
            raise ValueError("HTML Crossref repeated a parser role")
        parent = role["tool"]["artifact"]
        binding = role["crossref_filter"]
        original = CrossrefFilterReaderOperation(
            owner.source, binding, self.reader, scope=self.scope, run_id=self.run_id, deadline=self.deadline
        ).replay()
        if parent_observation(binding, self.reader)["parent_tool"] != parent:
            raise ValueError("HTML Crossref belongs to a different original parser")
        self._pending[purpose] = (canonical_digest([parent, binding, original]), original)

    def compare(
        self,
        purpose: str,
        current: CurrentPandocReader,
        binding: dict[str, str],
        observed: dict[str, Any],
        *,
        original_bibs: _Bibliographies,
        current_bibs: _Bibliographies,
    ) -> None:
        purposes = {"semantic-pandoc": "current-html-projected-ast", METADATA_PURPOSE: "current-html-metadata-ast"}
        if purpose not in self._pending or purpose not in purposes:
            raise ValueError("HTML Crossref has no authenticated parser role")
        claim, original = self._pending.pop(purpose)
        _compare_current_html_filter(
            current,
            binding,
            observed,
            original,
            self.reader,
            scope=self.scope,
            purpose=purposes[purpose],
            original_bibs=original_bibs,
            current_bibs=current_bibs,
        )
        remaining(self.deadline)
        self._completed[purpose] = claim

    def require(
        self,
        reader: SnapshotReader,
        *,
        scope: str,
        run_id: str,
        deadline: float,
        claims: dict[str, str],
        page: HTMLParsePage | None = None,
    ) -> None:
        remaining(deadline)
        if (
            reader is not self.reader
            or reader.native_operation is not self.operation
            or (scope, run_id, deadline) != (self.scope, self.run_id, self.deadline)
            or not claims
            or self._pending
            or self._completed != claims
            or (page is not None and (page.replay is not self or page.index != self._next_page))
            or (page is None and self._next_page != 0)
        ):
            raise ValueError("HTML Crossref lacks the completed comparisons for these parser roles")
        if page is None:
            self._completed.clear()
        else:
            # The same live reader parsed exactly these two global inputs.
            # Re-derive and match both original children on each ordered page.
            self._next_page += 1


def _compare_current_html_filter(
    current: CurrentPandocReader,
    binding: dict[str, str],
    observed: dict[str, Any],
    original: dict[str, Any],
    original_reader: SnapshotReader,
    *,
    scope: str,
    purpose: str,
    original_bibs: _Bibliographies,
    current_bibs: _Bibliographies,
) -> None:
    """Compare the real nested streams while the independently selected parser owner lives."""
    from infrastructure.reporting.native_format_current_pandoc import CurrentPandocReader, CROSSREF_CUSTODY_BLOCKER
    from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported

    if (
        type(current) is not CurrentPandocReader
        or original_reader.native_operation is not current.reader.native_operation
    ):
        raise ValueError("HTML Crossref comparison lost its independent parser owner")
    current.verify()
    runtime = current.runtime
    parser = runtime.tools[-1]
    producer = current.reader.native_producer_operation
    producer.validate_tool(parser, observed, current.reader, run_id=runtime.run_id)
    reference = producer.source.reference
    child = _parser_child(
        current.reader,
        binding,
        parser,
        purpose=purpose,
        scope=scope,
        run_id=runtime.run_id,
        source_binding=[reference.commit, reference.source_identity],
    )
    if (platform.system() == "Linux") != (child["blockers"] == []):
        raise ValueError("current HTML Crossref evidence differs from its actual host")
    if child["blockers"] and not original["blockers"]:
        raise ProjectionSourceUnsupported(CROSSREF_CUSTODY_BLOCKER)
    for name in ("input", "output"):
        remaining(runtime.deadline)
        before = _file(original[name], original_reader)
        after = _file(child[name], current.reader)
        if _document(before.content, original_bibs) != _document(after.content, current_bibs):
            raise ValueError(f"HTML Crossref {name} differs from the independent current parser")
    current.verify()


def _html_crossref_records(
    semantic: dict[str, Any],
    reader: SnapshotReader,
    *,
    scope: str,
    run_id: str,
    deadline: float,
    replay: HTMLFilterReplay | None,
    page: HTMLParsePage | None = None,
) -> list[dict[str, Any]]:
    """Bind the original parser roles immediately after live observation or independent replay.

    Each replay has already authenticated its original parent, both loader legs,
    archive and child execution, then compared its actual fresh filter streams.
    Current paths and nonces are private to the independent reader operation.
    """
    from infrastructure.reporting.native_format_joint_source import require_native_operation
    from infrastructure.reporting.native_tool_producer import current_native_producer_operation

    remaining(deadline)
    producer = reader.native_producer_operation
    if producer is None:
        operation = require_native_operation(reader)
        if operation.deadline != deadline or type(replay) is not HTMLFilterReplay:
            raise ValueError("HTML Crossref lost its original reader clock")
        reference = operation.source.reference
    else:
        active = current_native_producer_operation()
        if active is None or replay is not None or producer is not active or active.deadline != deadline:
            raise ValueError("HTML Crossref lost its actual Source producer or clock")
        reference = active.source.reference
    roles = [("semantic-pandoc", semantic["body"])]
    if semantic["source_metadata"] is not None:
        roles.append((METADATA_PURPOSE, semantic["source_metadata"]))
    if producer is not None:
        from infrastructure.reporting.native_tool_producer import validate_live_native_tools

        parents = tuple(role["tool"]["artifact"] for _, role in roles)
        validate_live_native_tools(tuple((p, _file(p, reader).json_object()) for p in parents), reader, run_id=run_id)
    evidence = []
    claims = {}
    for purpose, role in roles:
        remaining(deadline)
        parser = role["tool"]["artifact"]
        binding = role["crossref_filter"]
        child = _parser_child(
            reader,
            binding,
            parser,
            purpose=purpose,
            scope=scope,
            run_id=run_id,
            source_binding=[reference.commit, reference.source_identity],
        )
        claims[purpose] = canonical_digest([parser, binding, child])
        if producer is not None and (platform.system() == "Linux") != (child["blockers"] == []):
            raise ValueError("original HTML Crossref evidence differs from its actual host")
        if not child["blockers"]:
            evidence.append(
                {
                    "purpose": purpose,
                    "parent": parser,
                    "filter": binding,
                    "input": child["input"],
                    "output": child["output"],
                }
            )
    if replay is not None:
        replay.require(reader, scope=scope, run_id=run_id, deadline=deadline, claims=claims, page=page)
    if evidence and len(evidence) != len(roles):
        raise ValueError("HTML body and metadata Crossref custody disagree")
    remaining(deadline)
    return evidence
