"""Share two global Pandoc parses across one ordered manuscript and its split pages.

The observer loop owns this object. It never travels through JSON. Producer,
fresh Current and portable reader each pay for their own native executions.
Only global parser inputs and outputs are shared, never a page projection.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_html_crossref import HTMLFilterReplay

_BODY = ("source", "ast", "tool", "filters", "bibliographies", "crossref_filter")


def _global_records(semantic: dict[str, Any]) -> bytes:
    """Exclude only genuinely page-local fields from an already validated witness."""
    body = semantic["body"]
    metadata = semantic["source_metadata"]
    if not isinstance(metadata, dict):
        raise ValueError("shared HTML parsers require separate metadata custody")
    return json.dumps(
        {
            "schema": body["schema_version"],
            "body": {name: body[name] for name in _BODY},
            "metadata": {name: value for name, value in metadata.items() if name != "contract"},
        },
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()


@dataclass
class HTMLParsePage:
    """One open artifact slot. The first slot holds the global parse directory."""

    directory: Path
    index: int
    replay: HTMLFilterReplay | None
    _records: bytes | None
    _current: bytes | None

    @property
    def shared(self) -> bool:
        return self.index > 0

    def _record(self, name: str) -> dict[str, Any]:
        if self._records is None:
            raise ValueError("HTML global parser roles are not complete")
        result: dict[str, Any] = json.loads(self._records)[name]
        return result

    @property
    def body(self) -> dict[str, Any]:
        return self._record("body")

    @property
    def metadata(self) -> dict[str, Any]:
        return self._record("metadata")

    def retain_current_body(self, content: bytes) -> None:
        if self.replay is None or self.shared or self._current is not None or type(content) is not bytes or not content:
            raise ValueError("only the first independent HTML reader may retain its fresh parse")
        self._current = content

    @property
    def current_body(self) -> bytes:
        if self._current is None:
            raise ValueError("HTML replay has no independently parsed body")
        return self._current


def _selected(artifact: NativeArtifact) -> bool:
    return artifact.format == "html" and (
        artifact.id == "manuscript:html" or (artifact.id.startswith("section:") and artifact.id.endswith(":html"))
    )


class HTMLParseCohort:
    """A failed, incomplete, reordered or mixed-owner observation cannot supply a later page."""

    def __init__(self, contract: tuple[NativeArtifact, ...], directory: Path):
        self._slots = tuple(
            (item, directory / f"observer-{ordinal:04d}")
            for ordinal, item in enumerate(contract)
            if _selected(item)
        )
        if self._slots and (
            self._slots[0][0].id != "manuscript:html" or len({a.id for a, _ in self._slots}) != len(self._slots)
        ):
            raise ValueError("HTML global parse requires one manuscript followed by distinct sections")
        self._index = 0
        self._active: HTMLParsePage | None = None
        self._reader: SnapshotReader | None = None
        self._owner: object | None = None
        self._identity: tuple[int, Path, str, str, float, str] | None = None
        self._records: bytes | None = None
        self._current: bytes | None = None
        self._replay: HTMLFilterReplay | None = None
        self._closed = False

    def begin(
        self,
        root: Path,
        directory: Path,
        scope: str,
        artifact: NativeArtifact,
        reader: SnapshotReader,
        *,
        run_id: str,
        deadline: float,
        env: dict[str, str],
        custody: dict[str, str] | None = None,
    ) -> HTMLParsePage | None:
        remaining(deadline)
        if not _selected(artifact):
            return None
        if (
            self._closed
            or self._active is not None
            or self._index >= len(self._slots)
            or self._slots[self._index] != (artifact, directory)
            or root != reader.root
        ):
            raise ValueError("HTML parser page differs from its ordered artifact slot")
        identity = (os.getpid(), root, scope, run_id, deadline, canonical_digest([env, custody]))
        owner = reader.native_operation if custody is not None else reader.native_producer_operation
        if self._index == 0:
            self._identity, self._reader, self._owner = identity, reader, owner
            if custody is not None:
                from infrastructure.reporting.native_html_crossref import HTMLFilterReplay

                self._replay = HTMLFilterReplay(reader, scope=scope, run_id=run_id, deadline=deadline)
        elif identity != self._identity or reader is not self._reader or owner is not self._owner:
            raise ValueError("HTML shared parse differs from its reader, operation, arguments or clock")
        self._active = HTMLParsePage(self._slots[0][1], self._index, self._replay, self._records, self._current)
        return self._active

    def complete(self, page: HTMLParsePage, semantic: dict[str, Any]) -> None:
        if self._active is not page or self._identity is None or self._reader is None:
            raise ValueError("HTML parser has no matching open page")
        records = _global_records(semantic)
        if page.shared and records != self._records:
            raise ValueError("HTML page substituted a global parser or its inputs")
        reader = self._reader
        owner = reader.native_operation if self._replay is not None else reader.native_producer_operation
        if self._identity[0] != os.getpid() or owner is not self._owner or not reader.unchanged():
            raise ValueError("HTML parser owner or held inputs changed during page observation")
        remaining(self._identity[4])
        self._records = records
        self._current = page.current_body if self._replay is not None else None
        self._index += 1
        self._active = None

    def finish(self) -> None:
        if self._closed or self._active is not None or self._index != len(self._slots):
            raise ValueError("HTML parser did not complete its exact page roster")
        if self._identity is not None and self._reader is not None:
            if not self._reader.unchanged():
                raise ValueError("HTML retained parser evidence changed before closure")
            remaining(self._identity[4])
        self._records = self._current = self._replay = None
        self._closed = True
