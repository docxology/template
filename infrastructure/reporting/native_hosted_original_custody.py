"""Live exact-run authenticated collection of Source-owned native artifact bytes.

Only the real authenticated collector can mint this capability. Retained API
JSON and producer indexes remain DATA and cannot reopen this custody boundary.
Native/Code/provider predicates independently admit their actual observations.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import types
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from infrastructure.project._hosted_api import fixed_hosted_api
from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined
from infrastructure.project.public_acceptance_evidence import evidence_directory, write_json
from infrastructure.project._hosted_protocol import (
    MAX_ARCHIVE,
    WORKFLOW,
    _context,
    collect_artifact_pages,
)
from infrastructure.project.public_reference_git import committed_blobs, remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES, public_cell_scope
from infrastructure.reporting.native_cell_selection import (
    cell_artifact_names,
    native_transport_scopes,
    native_union_members,
    validate_native_transport_receipt,
)
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes

from infrastructure.reporting.native_hosted_publication import committed_output
from infrastructure.reporting.native_hosted_transport_archive import (
    SCHEMA,
    MAX_SHARDS,
    MAX_MEMBERS,
    MAX_TOTAL,
    MAX_CHUNK,
    MAX_SHARD,
    _path,
    _hash,
    _archive,
    _file_identity,
    is_transport_output,
)

_COLLECTOR_KEY = object()


def _receive_native_original_file(
    root: Path,
    label: str,
    body: bytes,
    *,
    published_snapshot: bytes | None,
) -> None:
    """Write authenticated transport bytes only into declared mutable outputs.

    The live collector supplies an independently held pristine Source snapshot,
    when one exists. A differing earlier derived/evidence file is never replaced.
    This filesystem helper grants no Source or transport authentication itself.
    """
    label = _path(label)
    if not is_transport_output(label):
        raise ValueError("native hosted extraction refuses authored Source paths")
    target = root / label
    if target.exists() or target.is_symlink():
        current = read_bytes_confined(root, target, max_bytes=MAX_ARCHIVE)
        if current == body:
            return
        if published_snapshot is None or current != published_snapshot:
            raise ValueError("native hosted extraction refuses conflicting earlier derived/evidence bytes")
    atomic_write_bytes_confined(root, target, body, mode=0o600)
    if read_bytes_confined(root, target, max_bytes=MAX_ARCHIVE) != body:
        raise ValueError("native hosted extraction differs from its authenticated original bytes")


_MemberBindings = tuple[tuple[str, str, int], ...]
_Members = Mapping[str, Mapping[str, Any]]


def _read_member_data(reader: SnapshotReader, label: str, digest: str, member: Mapping[str, Any]) -> bytes:
    """Read one confined file with fresh physical checks. No collector authority is inferred."""
    observed = reader.read(label)
    if observed.sha256 != digest or len(observed.content) != member["bytes"]:
        raise ValueError("native hosted retrieved original file changed")
    if _file_identity(observed.path) != member["identity"] or not reader.unchanged():
        raise ValueError("native hosted retrieved original file lost its collected physical identity")
    return observed.content


def _verify_member_data(
    root: Path, scope: str, scopes: tuple[str, ...], members: _Members, bindings: _MemberBindings, deadline: float
) -> None:
    """Re-read fixed immutable DATA one file at a time, never holding the entire cell in memory."""
    remaining(deadline)
    if scope not in native_transport_scopes(scopes):
        raise ValueError("native hosted member visit differs from the collected scope")
    if type(bindings) is not tuple or not 0 < len(bindings) <= MAX_MEMBERS:
        raise ValueError("native hosted member visit requires a bounded fixed census")
    seen: set[str] = set()
    total = 0
    for row in bindings:
        remaining(deadline)
        if type(row) is not tuple or len(row) != 3 or type(row[0]) is not str or type(row[1]) is not str:
            raise ValueError("native hosted member visit requires fixed path, digest and size")
        label, digest, size = _path(row[0]), _hash(row[1]), row[2]
        if label in seen or type(size) is not int or not 0 <= size <= MAX_ARCHIVE:
            raise ValueError("native hosted member visit has a repeated path or invalid file size")
        total += size
        if total > MAX_TOTAL:
            raise ValueError("native hosted member visit exceeds its whole-target census")
        seen.add(label)
        member = members.get(label)
        if member is None or member["sha256"] != digest or member["bytes"] != size:
            raise ValueError("native hosted original file is absent from authenticated archive membership")
        _read_member_data(SnapshotReader(root), label, digest, member)
    remaining(deadline)


def _close_member_data(root: Path, members: _Members, bindings: _MemberBindings, deadline: float) -> None:
    """Recheck every physical name after closing Git and SDK calls, including ignored outputs."""
    for label, digest, size in bindings:
        remaining(deadline)
        observed = SnapshotReader(root).read(label)
        if (
            observed.sha256 != digest
            or len(observed.content) != size
            or _file_identity(observed.path) != members[label]["identity"]
        ):
            raise ValueError("native hosted retrieved original file changed during Source closure")
        del observed
    remaining(deadline)


def _scope_record(index: Mapping[str, Any], scope: str) -> bytes:
    """Freeze only this scope's authenticated metadata, never the entire transport."""
    return json.dumps(
        {
            "launch": index["originals"][scope],
            "wheel": index["pdfium_wheels"][scope],
            "receipt": index["native_receipt"],
        },
        allow_nan=False,
    ).encode()


@dataclass(frozen=True)
class _OriginalScopeData:
    """DATA only. The enclosing collector owns the opening and closing checks."""

    scope: str
    source_commit: str
    source_identity: str
    deadline: float
    launch: dict[str, Any]
    wheel: dict[str, Any]
    receipt: dict[str, str]
    members: _Members
    reader: SnapshotReader

    def read(self, binding: object) -> bytes:
        remaining(self.deadline)
        if type(binding) is not dict or set(binding) not in ({"path", "sha256"}, {"path", "sha256", "bytes"}):
            raise ValueError("native hosted original requires an exact retained artifact binding")
        label, digest = _path(binding["path"]), _hash(binding["sha256"])
        member = self.members.get(label)
        if (
            member is None
            or member["sha256"] != digest
            or "bytes" in binding
            and (type(binding["bytes"]) is not int or binding["bytes"] != member["bytes"])
        ):
            raise ValueError("native hosted original file is absent from authenticated archive membership")
        return _read_member_data(self.reader, label, digest, member)

    def source_binding(self) -> tuple[str, str, str]:
        value = self.launch["source_binding"]
        expected = [self.source_commit, self.source_identity]
        if not isinstance(value, list) or len(value) != 3 or value[1:] != expected:
            raise ValueError("native hosted scope Source binding differs from authenticated exact Source")
        return value[0], value[1], value[2]

    def pdfium_inputs(self) -> dict[str, Any]:
        original = self.launch
        raw = self.read({"path": original["specification_relative"], "sha256": original["specification_sha256"]})
        specification = json_object_from_bytes(raw)
        if specification["scope"] != self.scope or specification["run_id"] != original["run_id"]:
            raise ValueError("native hosted exact spec scope/run differs")
        return dict(specification["source_inputs"]["pdfium"])

    def pdfium_wheel(self, inputs: dict[str, Any]) -> tuple[str, bytes]:
        name = self.wheel["filename"]
        if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*\.whl", name) is None:
            raise ValueError("native hosted original PDFium wheel filename differs")
        content = self.read(self.wheel["artifact"])
        if (
            inputs["wheel"]["sha256"] != hashlib.sha256(content).hexdigest()
            or type(inputs["wheel"]["bytes"]) is not int
            or inputs["wheel"]["bytes"] != len(content)
        ):
            raise ValueError("native hosted original PDFium wheel differs from actual Source-owned inputs")
        return name, content


class NativeHostedArtifactCustodian:
    """Genuinely collected original bytes under externally nominated Source/run.

    File membership comes from actual API-digest-authenticated archive bytes.
    This capability persists only in the real collector process and its same
    reader operation deadline. Exporting its DATA never exports the capability.
    """

    def __init__(
        self,
        source: NativeSourceContext,
        index: dict[str, Any],
        members: dict[str, dict[str, Any]],
        observations: tuple[dict[str, str], ...],
        *,
        run_attempt: int,
        deadline: float,
        key: object,
    ) -> None:
        if key is not _COLLECTOR_KEY or not isinstance(source, NativeSourceContext):
            raise ValueError("native hosted custody requires its actual authenticated collector")
        self._source = source
        self._index = index
        self._scope_records = types.MappingProxyType({scope: _scope_record(index, scope) for scope in index["scopes"]})
        self._members = types.MappingProxyType(
            {name: types.MappingProxyType(dict(row)) for name, row in members.items()}
        )
        self._observations = tuple(types.MappingProxyType(dict(row)) for row in observations)
        self._owner_pid = os.getpid()
        self._deadline = deadline
        self._root = source.bindings.current_root
        identities: dict[str, tuple[int, ...]] = {}
        for binding in self._observations:
            reader = SnapshotReader(self._root)
            snapshot = reader.read(binding["path"])
            if snapshot.sha256 != binding["sha256"] or not reader.unchanged():
                raise ValueError("native hosted authenticated collection observation changed")
            identities[binding["path"]] = _file_identity(snapshot.path)
        self._observation_identities = types.MappingProxyType(identities)
        self.repository = index["repository"]
        self.run_id = index["hosted_run_id"]
        self.run_attempt = run_attempt
        self.head_sha = index["source_commit"]
        self.verify_source(source, scope=index["scopes"][0])

    @property
    def deadline(self) -> float:
        remaining(self._deadline)
        if os.getpid() != self._owner_pid:
            raise ValueError("native hosted custody belongs to its actual collector process")
        return self._deadline

    def _verify_collector_data(self, source: NativeSourceContext, *, scope: str) -> None:
        remaining(self._deadline)
        if os.getpid() != self._owner_pid or source is not self._source or scope not in self._index["scopes"]:
            raise ValueError("native hosted bytes lost their actual collector/current Source owner")
        if (
            self._root != source.bindings.current_root
            or (self.repository, self.run_id, self.head_sha)
            != (self._index["repository"], self._index["hosted_run_id"], self._index["source_commit"])
            or source.reference.commit != self.head_sha
            or source.reference.source_identity != self._index["source_identity"]
        ):
            raise ValueError("native hosted original differs from independently admitted current Source")
        for binding in self._observations:
            path = SnapshotReader(self._root).public_path(binding["path"])
            if _file_identity(path) != self._observation_identities[binding["path"]]:
                raise ValueError("native hosted retained genuine API/process observation changed")
        remaining(self._deadline)

    def verify_source(self, source: NativeSourceContext, *, scope: str) -> None:
        self._verify_collector_data(source, scope=scope)
        source.verify_correspondence(
            source.reference, source.bindings.current_root, source.current_source_reader, self._deadline
        )
        self._verify_collector_data(source, scope=scope)

    def _verify_original_files(self, source: NativeSourceContext, scope: str, bindings: _MemberBindings) -> None:
        """One closed synchronous Source visit. No callback, child, token or reusable verification."""
        if (
            type(self) is not NativeHostedArtifactCustodian
            or type(source) is not NativeSourceContext
            or type(scope) is not str
        ):
            raise ValueError("native hosted member visit requires the actual collector and Source")
        self._verify_collector_data(source, scope=scope)
        root, deadline, owner = self._root, self.deadline, self._owner_pid
        index, members = self._index, self._members
        observations, identities = self._observations, self._observation_identities
        scopes = tuple(index["scopes"])
        origin = self.repository, self.run_id, self.head_sha, index["source_identity"]
        reader = source.current_source_reader
        with source._correspondence_guard(source.reference, root, reader, deadline):
            self._verify_collector_data(source, scope=scope)
            _verify_member_data(root, scope, scopes, members, bindings, deadline)
        _close_member_data(root, members, bindings, deadline)
        # The closing readback can itself be long. Reclose Source after it,
        # including Git and SDK identity, before exposing the collected census.
        self.verify_source(source, scope=scope)
        if (
            self._owner_pid != owner
            or self.deadline != deadline
            or self._root != root
            or self._index is not index
            or self._members is not members
            or self._observations is not observations
            or self._observation_identities is not identities
            or tuple(index["scopes"]) != scopes
            or (self.repository, self.run_id, self.head_sha, index["source_identity"]) != origin
            or source.current_source_reader is not reader
        ):
            raise ValueError("native hosted member visit lost its original collector bindings")
        remaining(deadline)

    @contextmanager
    def _scope_data(self, source: NativeSourceContext, scope: str) -> Iterator[_OriginalScopeData]:
        """Bracket a fixed, synchronous read of one collector's records and files.

        Only the selected cell supplies membership. The yielded view is DATA,
        never authority for another read, an external callback or a child.
        """
        if type(source) is not NativeSourceContext or type(scope) is not str:
            raise ValueError("native hosted scope read needs the actual Source and one fixed scope")
        deadline = self.deadline
        cells: Mapping[str, NativeHostedArtifactCustodian] | None = None
        if type(self) is NativeHostedCellUnion:
            cells = self._cells
            self._verify_union_data(source, cells, deadline)
            if scope not in cells:
                raise ValueError("native union lost its actual collector/current Source scope")
            cell = cells[scope]
        elif type(self) is NativeHostedArtifactCustodian:
            cell = self
        else:
            raise ValueError("native hosted scope read requires the actual collector")
        cell._verify_collector_data(source, scope=scope)
        root, index, members = cell._root, cell._index, cell._members
        observations, identities = cell._observations, cell._observation_identities
        records = cell._scope_records
        scopes = tuple(index["scopes"])
        origin = cell.repository, cell.run_id, cell.head_sha, index["source_identity"]
        owner = cell._owner_pid
        current = source.current_source_reader
        reader = SnapshotReader(root)
        record = json_object_from_bytes(records[scope])
        if any(type(row) is not dict for row in record.values()):
            raise ValueError("native hosted scope requires exact launch, wheel and receipt objects")

        def check_owner() -> None:
            if cells is not None:
                if type(self) is not NativeHostedCellUnion:
                    raise ValueError("native hosted scope lost its actual union")
                self._verify_union_data(source, cells, deadline)
            if (
                cell._owner_pid != owner
                or cell.deadline != deadline
                or cell._root != root
                or cell._index is not index
                or cell._members is not members
                or cell._observations is not observations
                or cell._observation_identities is not identities
                or cell._scope_records is not records
                or tuple(index["scopes"]) != scopes
                or (cell.repository, cell.run_id, cell.head_sha, index["source_identity"]) != origin
                or _scope_record(index, scope) != records[scope]
                or source.current_source_reader is not current
            ):
                raise ValueError("native hosted scope read lost its authenticated collector bindings")
            cell._verify_collector_data(source, scope=scope)

        with source._correspondence_guard(source.reference, root, reader, deadline):
            check_owner()
            yield _OriginalScopeData(
                scope,
                cell.head_sha,
                index["source_identity"],
                deadline,
                record["launch"],
                record["wheel"],
                record["receipt"],
                members,
                reader,
            )
            check_owner()
        # Closing Source checks include the reader's fresh identity and digest
        # pass. Retain the collector's wider device, mode and link-count check.
        check_owner()
        for held in reader.snapshots.values():
            remaining(deadline)
            if _file_identity(held.path) != members[held.relative]["identity"]:
                raise ValueError("native hosted retrieved original file changed during Source closure")
        remaining(deadline)

    def read_original_file(self, scope: str, binding: object) -> bytes:
        if type(binding) is not dict or any(
            type(k) is not str or type(v) not in (str, int) for k, v in binding.items()
        ):
            raise ValueError("native hosted original requires an exact retained artifact binding")
        selected = dict(binding)
        with self._scope_data(self._source, scope) as data:
            return data.read(selected)

    def original_source_binding(self, scope: str) -> tuple[str, str, str]:
        with self._scope_data(self._source, scope) as data:
            return data.source_binding()

    def original_pdfium_inputs(self, scope: str) -> dict[str, Any]:
        with self._scope_data(self._source, scope) as data:
            return data.pdfium_inputs()

    def read_original_pdfium_wheel(self, scope: str) -> tuple[str, bytes]:
        with self._scope_data(self._source, scope) as data:
            return data.pdfium_wheel(data.pdfium_inputs())

    def original_launch_data(self, scope: str) -> dict[str, Any]:
        """Authenticated Source producer DATA; genuine launcher factory owns admission."""
        with self._scope_data(self._source, scope) as data:
            return data.launch

    def native_receipt_binding(self) -> dict[str, str]:
        """Exact authenticated original aggregate DATA; no gate status inferred."""
        with self._scope_data(self._source, self._index["scopes"][0]) as data:
            data.read(data.receipt)
            return data.receipt

    def native_receipt_bindings(self) -> tuple[dict[str, str], ...]:
        """Keep the legacy original as one binding; unions retain every distinct original."""
        return (self.native_receipt_binding(),)

    def retained_file_bindings(self) -> tuple[dict[str, Any], ...]:
        """Expose the complete authenticated byte census, without exporting authority."""
        deadline, members = self.deadline, self._members
        bindings = tuple((label, row["sha256"], row["bytes"]) for label, row in sorted(members.items()))
        self._verify_original_files(self._source, self._index["scopes"][0], bindings)
        rows = tuple({"path": label, "sha256": digest, "bytes": size} for label, digest, size in bindings)
        if members is not self._members or self.deadline != deadline:
            raise ValueError("native hosted retained census changed during collection")
        return rows


def _api_utc(value: object) -> datetime:
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError("native hosted API timestamp is absent or excessive")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("native hosted API timestamp must be UTC")
    return parsed


def _validate_native_producer(
    run: dict[str, Any], jobs: list[dict[str, Any]], selected: dict[str, dict[str, Any]], *, cell: str | None
) -> None:
    """Check the live attempt for every native index and shard before downloading."""
    name = "native-original" if cell is None else f"native-original-cell ({cell})"
    matches = [job for job in jobs if job.get("name") == name]
    if len(matches) != 1:
        raise ValueError("native hosted exact original producer is absent or ambiguous")
    job = matches[0]
    if (
        type(run.get("run_attempt")) is not int
        or run["run_attempt"] <= 0
        or type(job.get("run_attempt")) is not int
        or job["run_attempt"] != run["run_attempt"]
        or type(job.get("run_id")) is not int
        or job["run_id"] != run["id"]
        or job.get("head_sha") != run["head_sha"]
        or job.get("status") != "completed"
        or job.get("conclusion") != "success"
    ):
        raise ValueError("native hosted exact original producer did not succeed in the current attempt")
    steps = job.get("steps")
    if not isinstance(steps, list) or any(not isinstance(step, dict) for step in steps):
        raise ValueError("native hosted producer step census is invalid")
    suffix = "" if cell is None else " (one project)"
    for label in (
        "Original authenticated installed native format inventory",
        "Retain exact independently admitted native shards",
    ):
        required = [step for step in steps if step.get("name") == label + suffix]
        if len(required) != 1 or required[0].get("status") != "completed" or required[0].get("conclusion") != "success":
            raise ValueError(f"native hosted producer step did not pass: {label}{suffix}")
    # Artifact listings span attempts. The digest alone cannot distinguish an
    # older successful upload from the current producer's bytes.
    started, completed = _api_utc(job.get("started_at")), _api_utc(job.get("completed_at"))
    for artifact in selected.values():
        if not started <= _api_utc(artifact.get("created_at")) <= completed:
            raise ValueError("native hosted artifact was created outside its producer attempt")


def collect_native_hosted_originals(
    source: NativeSourceContext,
    directory: Path,
    *,
    repository: str,
    run_id: int,
    head_sha: str,
    deadline: float,
    cell: str | None = None,
) -> NativeHostedArtifactCustodian:
    """Actually authenticate exact Source/job/API digests and retrieve all shards.

    The caller supplies the already-live reader Source and clock. Collection
    never accepts retained API JSON as authentication and never changes auth.
    Native semantics are still independently checked by the original/readback
    validators; this factory authenticates the exact producer's byte custody.
    """
    remaining(deadline)
    _context(repository, run_id, head_sha)
    if not isinstance(source, NativeSourceContext) or source.reference.commit != head_sha:
        raise ValueError("native hosted collector requires independently admitted exact-commit Source")
    root = source.bindings.current_root
    source.verify_correspondence(source.reference, root, source.current_source_reader, deadline)
    directory = evidence_directory(root, directory, fresh=True)
    directory.mkdir(parents=True, mode=0o700)
    observations: list[dict[str, str]] = []

    api_transport = fixed_hosted_api(
        root,
        directory,
        repository=repository,
        run_id=run_id,
        head_sha=head_sha,
        deadline=deadline,
        environment=os.environ.copy(),
    )

    def api_response(method: str, number: int | None = None) -> dict[str, Any]:
        if method == "run":
            response, observed = api_transport.run_metadata()
            label = "run"
        elif method == "workflow":
            response, observed = api_transport.workflow_metadata()
            label = "workflow"
        elif method == "primary-metadata":
            assert number is not None
            response, observed = api_transport.artifact_metadata(number)
            label = "primary-metadata"
        elif method == "jobs":
            assert number is not None
            response, observed = api_transport.job_page(number)
            label = f"jobs-{number}"
        else:
            assert method == "listing" and number is not None
            response, observed = api_transport.artifact_page(number)
            label = f"listing-{number}"
        observations.append(observed)
        observations.append(write_json(root, directory / (label + "-response.json"), response))
        return response

    run = api_response("run")
    repo = run.get("repository", {})
    head = run.get("head_repository", {})
    if (
        type(run.get("id")) is not int
        or run["id"] != run_id
        or run.get("head_sha") != head_sha
        or run.get("path") != WORKFLOW
        or repo.get("full_name") != repository
        or head.get("full_name") != repository
        or repo.get("id") != head.get("id")
        or type(repo.get("id")) is not int
    ):
        raise ValueError("native hosted producer is foreign or not the exact Source workflow")
    workflow = api_response("workflow")
    if (
        workflow.get("path") != WORKFLOW
        or base64.b64decode(workflow["content"]) != source.current_source_reader.read(WORKFLOW).content
    ):
        raise ValueError("native hosted Source workflow bytes differ")
    jobs: list[dict[str, Any]] = []
    job_count: int | None = None
    for page in range(1, 6):
        response = api_response("jobs", page)
        count, rows = response.get("total_count"), response.get("jobs")
        if (
            type(count) is not int
            or not 0 < count <= 500
            or not isinstance(rows, list)
            or len(rows) > 100
            or any(not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0 for row in rows)
            or (job_count is not None and count != job_count)
        ):
            raise ValueError("native hosted producer job census is invalid or exceeds its Source bound")
        job_count = count
        jobs.extend(rows)
        if len(jobs) == count:
            break
        if len(rows) != 100 or len(jobs) > count:
            raise ValueError("native hosted producer job pagination is incomplete")
    if len(jobs) != job_count or len({job["id"] for job in jobs}) != job_count:
        raise ValueError("native hosted producer job listing is incomplete or ambiguous")
    listing, _ = collect_artifact_pages(lambda page: api_response("listing", page))
    artifacts = listing["artifacts"]
    index_name, shard_prefix = cell_artifact_names(cell)
    selected = {
        row["name"]: row
        for row in artifacts
        if row.get("name") == index_name or str(row.get("name", "")).startswith(shard_prefix)
    }
    if (
        len(selected)
        != sum(row.get("name") == index_name or str(row.get("name", "")).startswith(shard_prefix) for row in artifacts)
        or index_name not in selected
        or len(selected) > MAX_SHARDS + 1
    ):
        raise ValueError("native hosted artifact owner roster is duplicated or missing")
    _validate_native_producer(run, jobs, selected, cell=cell)

    def download(name: str) -> dict[str, bytes]:
        row = selected[name]
        origin = row.get("workflow_run", {})
        if (
            row.get("expired") is not False
            or type(row.get("id")) is not int
            or row["id"] <= 0
            or type(row.get("size_in_bytes")) is not int
            or not 0 < row["size_in_bytes"] <= MAX_ARCHIVE
            or origin.get("id") != run_id
            or origin.get("head_sha") != head_sha
            or origin.get("repository_id") != repo["id"]
            or origin.get("head_repository_id") != repo["id"]
        ):
            raise ValueError("native hosted artifact is foreign, expired or unbound")
        target = directory / (name + ".zip")
        content, process_binding = api_transport.download_artifact(row["id"], target)
        raw = SnapshotReader(root).read(process_binding["path"]).json_object()
        observations.append(process_binding)
        digest = hashlib.sha256(content).hexdigest()
        if (
            row.get("digest") != "sha256:" + digest
            or row["size_in_bytes"] != len(content)
            or json_object_from_bytes(raw["stdout"].encode())
            != {
                "original_exit_code": 0,
                "archive_sha256": digest,
            }
        ):
            raise ValueError("native hosted actual retrieved bytes differ from authenticated API digest")
        observations.append({"path": target.relative_to(root).as_posix(), "sha256": digest})
        return _archive(content, maximum=MAX_ARCHIVE, count=1)

    original_index = download(index_name)
    if set(original_index) != {"native-index.json"}:
        raise ValueError("native hosted index archive membership differs")
    index = json_object_from_bytes(original_index["native-index.json"])
    expected_scopes = list(PUBLIC_PROJECT_NAMES) if cell is None else [public_cell_scope(cell)]
    if (
        set(index)
        != {
            "schema_version",
            "repository",
            "hosted_run_id",
            "source_commit",
            "source_identity",
            "scopes",
            "originals",
            "pdfium_wheels",
            "shards",
            "files",
            "native_receipt",
        }
        or index.get("schema_version") != SCHEMA
        or index.get("repository") != repository
        or index.get("hosted_run_id") != run_id
        or index.get("source_commit") != head_sha
        or index.get("source_identity") != source.reference.source_identity
        or index.get("scopes") != expected_scopes
        or set(index.get("originals", {})) != set(expected_scopes)
        or set(index.get("pdfium_wheels", {})) != set(expected_scopes)
    ):
        raise ValueError(
            "native hosted index differs from complete externally admitted Source/public roster"
            if cell is None
            else "native hosted cell index differs from its declared single Source scope"
        )
    shards = index.get("shards")
    files = index.get("files")
    if (
        not isinstance(shards, list)
        or not 0 < len(shards) <= MAX_SHARDS
        or not isinstance(files, list)
        or len(files) > MAX_MEMBERS
        or set(selected) != {index_name, *(shard_prefix + f"{i:04d}" for i in range(len(shards)))}
    ):
        raise ValueError("native hosted bounded shard/file census differs")
    chunk_paths: dict[str, Path] = {}
    total_chunks = 0
    for ordinal, shard in enumerate(shards):
        remaining(deadline)
        archive_members = download(shard_prefix + f"{ordinal:04d}")
        filename = f"native-shard-{ordinal:04d}.zip"
        if (
            set(archive_members) != {filename}
            or shard.get("filename") != filename
            or hashlib.sha256(archive_members[filename]).hexdigest() != shard.get("sha256")
        ):
            raise ValueError("native hosted retrieved shard differs from exact producer bytes")
        chunks = _archive(archive_members[filename], maximum=MAX_SHARD, count=MAX_MEMBERS)
        declared = shard.get("members")
        actual = [
            {"path": name, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
            for name, body in sorted(chunks.items())
        ]
        if declared != actual:
            raise ValueError("native hosted shard chunk census differs")
        for label, body in chunks.items():
            digest = _hash(label.removeprefix("chunks/"))
            if (
                label != "chunks/" + digest
                or digest in chunk_paths
                or len(body) > MAX_CHUNK
                or hashlib.sha256(body).hexdigest() != digest
            ):
                raise ValueError("native hosted chunk hash/type/count differs")
            total_chunks += len(body)
            if total_chunks > MAX_TOTAL:
                raise ValueError("native hosted whole target exceeds its separately declared8GiB census")
            path = directory / label
            atomic_write_bytes_confined(root, path, body, mode=0o600)
            chunk_paths[digest] = path
    members: dict[str, dict[str, Any]] = {}
    total = 0
    used_chunks: set[str] = set()
    committed = committed_blobs(source.reference.git)
    for row in files:
        remaining(deadline)
        if not isinstance(row, dict) or set(row) != {"path", "sha256", "bytes", "chunks"}:
            raise ValueError("native hosted logical file fields differ")
        label, digest = _path(row["path"]), _hash(row["sha256"])
        source.current_source_reader.public_path(label)
        if (
            label in members
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= MAX_ARCHIVE
            or not isinstance(row["chunks"], list)
            or len(row["chunks"]) > 8
        ):
            raise ValueError("native hosted logical file census/type/bytes differs")
        blocks = []
        for chunk in row["chunks"]:
            selected_digest = _hash(chunk)
            if selected_digest not in chunk_paths:
                raise ValueError("native hosted logical file references an unauthenticated chunk")
            used_chunks.add(selected_digest)
            blocks.append(read_bytes_confined(root, chunk_paths[selected_digest], max_bytes=MAX_CHUNK))
        body = b"".join(blocks)
        total += len(body)
        if len(body) != row["bytes"] or hashlib.sha256(body).hexdigest() != digest or total > MAX_TOTAL:
            raise ValueError("native hosted original whole-file hash/length/census differs")
        published: bytes | None = None
        if source.reference.root / label in source.reference.reader.snapshots:
            published = source.reference.read(label)
        elif (root / label).exists():
            published = committed_output(source.reference.root, label, committed.get(label))
        _receive_native_original_file(root, label, body, published_snapshot=published)
        target = root / label
        members[label] = {"sha256": digest, "bytes": len(body), "identity": _file_identity(target)}
    if used_chunks != set(chunk_paths):
        raise ValueError("native hosted shard census contains unowned unused chunk bytes")
    observations.append(write_json(root, directory / "native-index.json", index))
    source.verify_correspondence(source.reference, root, source.current_source_reader, deadline)
    return NativeHostedArtifactCustodian(
        source,
        index,
        members,
        tuple(observations),
        run_attempt=run["run_attempt"],
        deadline=deadline,
        key=_COLLECTOR_KEY,
    )


class NativeHostedCellUnion(NativeHostedArtifactCustodian):
    """Delegate to every real cell custodian under one live Source and original clock.

    No combined Original or passing receipt is minted. The full reader consumes
    each independently authenticated cell receipt and every retained byte.
    """

    def __init__(
        self,
        source: NativeSourceContext,
        cells: Mapping[str, NativeHostedArtifactCustodian],
        *,
        deadline: float,
        key: object,
    ) -> None:
        if (
            key is not _COLLECTOR_KEY
            or not isinstance(source, NativeSourceContext)
            or tuple(cells) != PUBLIC_PROJECT_NAMES
        ):
            raise ValueError("native union requires its actual complete ordered cell collector")
        self._source = source
        self._owner_pid = os.getpid()
        self._deadline = deadline
        self._cells = types.MappingProxyType(dict(cells))
        first = next(iter(cells.values()))
        self.repository = first.repository
        self.run_id = first.run_id
        self.run_attempt = first.run_attempt
        self.head_sha = source.reference.commit
        self._verify_union_data(source, self._cells, deadline)
        for scope in self._cells:
            with self._scope_data(source, scope) as data:
                validate_native_transport_receipt((scope,), json_object_from_bytes(data.read(data.receipt)))
        self.retained_file_bindings()

    def _verify_union_data(
        self, source: NativeSourceContext, cells: Mapping[str, NativeHostedArtifactCustodian], deadline: float
    ) -> None:
        if (
            self._source is not source
            or self._cells is not cells
            or self.deadline != deadline
            or tuple(cells) != PUBLIC_PROJECT_NAMES
        ):
            raise ValueError("native union member visit lost the original Source or cell selection")
        for scope, held in cells.items():
            if (
                type(held) is not NativeHostedArtifactCustodian
                or held._source is not source
                or held._index["scopes"] != [scope]
                or held.deadline != deadline
                or held.run_attempt != self.run_attempt
                or (held.repository, held.run_id, held.head_sha) != (self.repository, self.run_id, self.head_sha)
            ):
                raise ValueError("native cell union lost exact cell, Source, run or clock ownership")

    def verify_source(self, source: NativeSourceContext, *, scope: str) -> None:
        remaining(self.deadline)
        if source is not self._source or scope not in self._cells:
            raise ValueError("native union lost its actual collector/current Source scope")
        self._cells[scope].verify_source(source, scope=scope)

    def _verify_original_files(self, source: NativeSourceContext, scope: str, bindings: _MemberBindings) -> None:
        """Route the installed reader to exactly its original collector, never a merged membership map."""
        if type(self) is not NativeHostedCellUnion or type(source) is not NativeSourceContext or type(scope) is not str:
            raise ValueError("native union member visit requires the actual collector and Source")
        cells, deadline = self._cells, self.deadline
        self._verify_union_data(source, cells, deadline)
        if scope not in cells:
            raise ValueError("native union member visit lacks the requested scope")
        cells[scope]._verify_original_files(source, scope, bindings)
        self._verify_union_data(source, cells, deadline)

    def native_receipt_binding(self) -> dict[str, str]:
        raise ValueError("native cell union has distinct original receipts; consume every binding")

    def native_receipt_bindings(self) -> tuple[dict[str, str], ...]:
        source, cells, deadline = self._source, self._cells, self.deadline
        self._verify_union_data(source, cells, deadline)
        result = tuple(cell.native_receipt_binding() for cell in cells.values())
        self._verify_union_data(source, cells, deadline)
        return result

    def retained_file_bindings(self) -> tuple[dict[str, Any], ...]:
        source, cells, deadline = self._source, self._cells, self.deadline
        self._verify_union_data(source, cells, deadline)
        result = native_union_members(tuple((scope, cell.retained_file_bindings()) for scope, cell in cells.items()))
        self._verify_union_data(source, cells, deadline)
        return result


def collect_native_hosted_cell_union(
    source: NativeSourceContext,
    directory: Path,
    *,
    repository: str,
    run_id: int,
    head_sha: str,
    deadline: float,
) -> NativeHostedArtifactCustodian:
    """Authenticate all Source cells now; no partial union or retained-JSON entry exists."""
    remaining(deadline)
    if not isinstance(source, NativeSourceContext) or source.reference.commit != head_sha:
        raise ValueError("native union collector requires independently admitted exact-commit Source")
    cells = {}
    for scope in PUBLIC_PROJECT_NAMES:
        cell = scope.removeprefix("templates/")
        cells[scope] = collect_native_hosted_originals(
            source,
            directory / "cells" / cell,
            repository=repository,
            run_id=run_id,
            head_sha=head_sha,
            deadline=deadline,
            cell=cell,
        )
    return NativeHostedCellUnion(source, cells, deadline=deadline, key=_COLLECTOR_KEY)
