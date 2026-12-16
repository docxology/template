"""Lossless storage of large Root case observations and branch measurements.

Only named data fields may use this representation. Every enclosing binding
and process record remains explicit. Readers authenticate the retained bytes
before expanding a field for the ordinary census, lane and coverage checks.
"""

from __future__ import annotations

import base64
import hashlib
import json
import zlib
from collections.abc import Iterator
from typing import Any

from infrastructure.project.public_root_census_encoding import MAX_BYTES, _inflate

_MARKER = "$root_observation"
_ENCODING = "canonical-json-zlib-base64-v1"
_MIN_BYTES = 64 * 1024
_Slot = tuple[dict[str, Any], str, str, type]


def _slots(name: str, document: dict[str, Any]) -> Iterator[_Slot]:
    """Copy only containers touched by a transform. Never replace artifact bindings."""
    if name == "receipt.json" and document.get("role") == "actual-root-lane-chunk":
        for field in ("cases", "nodeids", "reports"):
            yield document, field, "chunk." + field, dict if field == "reports" else list
    elif name == "coverage-data.json":
        yield document, "files", "coverage-data.files", list
    elif name == "coverage.json":
        yield document, "files", "coverage.files", dict
    elif name == "lane.json" and document.get("role") == "actual-root-lane":
        yield document, "selected_nodes", "lane.selected_nodes", list
        yield from _rows(document, "records", "nodes")
    elif name == "runtime-cell.json" and document.get("role") == "actual-root-runtime-cohort":
        yield from _rows(document, "required_cells", "nodeids")
        yield from _rows(document, "units", "nodeids")


def _rows(document: dict[str, Any], key: str, field: str) -> Iterator[_Slot]:
    rows = document.get(key)
    if isinstance(rows, list):
        document[key] = [dict(row) if isinstance(row, dict) else row for row in rows]
        for row in document[key]:
            if isinstance(row, dict):
                yield row, field, key + "." + field, list


def _canonical(value: object) -> bytes:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def _contains_reference(value: object) -> bool:
    """Keep all portable evidence links and codec markers outside packed data."""
    if isinstance(value, dict):
        if (
            _MARKER in value
            or value.keys()
            in (
                {"path", "sha256"},
                {"path", "sha256", "bytes"},
                {"path", "sha256", "width_px", "height_px", "variance"},
            )
            or "artifact" in value
            and "artifact_sha256" in value
        ):
            return True
        return any(_contains_reference(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_reference(item) for item in value)
    return False


def encode_observations(name: str, value: object) -> object:
    """Pack large leaves only when smaller. Small controls retain literal JSON."""
    if not isinstance(value, dict):
        return value
    document = dict(value)
    bounded = False
    for row, field, role, kind in _slots(name, document):
        item = row.get(field)
        if not isinstance(item, kind) and not (kind is list and isinstance(item, tuple)):
            continue
        raw = _canonical(item)
        if len(raw) < _MIN_BYTES:
            continue
        if not bounded:
            if len(_canonical(value)) > MAX_BYTES:
                raise ValueError("Root logical evidence exceeds the artifact byte ceiling")
            bounded = True
        if _contains_reference(item):
            continue
        encoded = {
            _MARKER: _ENCODING,
            "role": role,
            "decoded_size": len(raw),
            "decoded_sha256": hashlib.sha256(raw).hexdigest(),
            "data": base64.b64encode(zlib.compress(raw, level=9)).decode("ascii"),
        }
        if len(_canonical(encoded)) < len(raw):
            row[field] = encoded
    return document


def decode_observations(name: str, value: dict[str, Any]) -> dict[str, Any]:
    """Decode exact canonical JSON against one cumulative logical artifact budget.

    Historical literal observations follow the same semantic checks. The held
    artifact hash authenticates the physical DEFLATE stream, which may differ
    across supported systems even for identical canonical JSON bytes.
    """
    document = dict(value)
    available = None
    pending: list[tuple[dict[str, Any], str, type, dict[str, Any], int]] = []
    for row, field, role, kind in _slots(name, document):
        packet = row.get(field)
        if not isinstance(packet, dict) or _MARKER not in packet:
            continue
        if available is None:
            available = MAX_BYTES - len(_canonical(value))
        size = packet.get("decoded_size")
        width = len(_canonical(packet))
        if (
            set(packet) != {_MARKER, "role", "decoded_size", "decoded_sha256", "data"}
            or packet[_MARKER] != _ENCODING
            or packet["role"] != role
            or not isinstance(packet["data"], str)
            or type(size) is not int
            or size < _MIN_BYTES
            or width >= size
            or available < 0
            or size > available + width
        ):
            raise ValueError("invalid or excessive Root observation envelope")
        available -= size - width
        pending.append((row, field, kind, packet, size))

    # Finish the joint byte check before inflating even the first field.
    for row, field, kind, packet, size in pending:
        try:
            packed = base64.b64decode(packet["data"], validate=True)
            if base64.b64encode(packed).decode("ascii") != packet["data"]:
                raise ValueError("noncanonical Root observation base64")
            raw = _inflate(packed, size)
            if hashlib.sha256(raw).hexdigest() != packet["decoded_sha256"]:
                raise ValueError("Root observation differs from its decoded digest")
            item = json.loads(raw.decode("ascii"))
            if not isinstance(item, kind) or _canonical(item) != raw:
                raise ValueError("Root observation has noncanonical JSON or the wrong field type")
            if _contains_reference(item):
                raise ValueError("Root packed observations cannot contain artifact bindings or nested encodings")
        except RecursionError as error:
            raise ValueError("Root observation nesting exceeds the JSON reader limit") from error
        row[field] = item
    return document


def decode_graph_observations(name: str, value: dict[str, Any]) -> dict[str, Any]:
    """Leave other projects' coverage file maps to the ordinary binding walk."""
    if name in ("coverage.json", "coverage-data.json"):
        files = value.get("files")
        if not isinstance(files, dict) or _MARKER not in files:
            return value
        if files[_MARKER] != _ENCODING and files.get("role") not in ("coverage.files", "coverage-data.files"):
            return value
    return decode_observations(name, value)
