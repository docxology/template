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
from collections.abc import Mapping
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


def _read_member_data(root: Path, label: str, digest: str, member: Mapping[str, Any]) -> bytes:
    """Read one confined file with fresh physical checks. No collector authority is inferred."""
    reader = SnapshotReader(root)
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
        _read_member_data(root, label, digest, member)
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
        deadline: float,
        key: object,
    ) -> None:
        if key is not _COLLECTOR_KEY or not isinstance(source, NativeSourceContext):
            raise ValueError("native hosted custody requires its actual authenticated collector")
        self._source = source
        self._index = index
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

    def read_original_file(self, scope: str, binding: object) -> bytes:
        self.verify_source(self._source, scope=scope)
        if not isinstance(binding, dict) or set(binding) not in ({"path", "sha256"}, {"path", "sha256", "bytes"}):
            raise ValueError("native hosted original requires an exact retained artifact binding")
        label, digest = _path(binding["path"]), _hash(binding["sha256"])
        member = self._members.get(label)
        if member is None or member["sha256"] != digest or ("bytes" in binding and binding["bytes"] != member["bytes"]):
            raise ValueError("native hosted original file is absent from authenticated archive membership")
        content = _read_member_data(self._root, label, digest, member)
        self.verify_source(self._source, scope=scope)
        return content

    def original_source_binding(self, scope: str) -> tuple[str, str, str]:
        self.verify_source(self._source, scope=scope)
        value = self._index["originals"][scope]["source_binding"]
        if (
            not isinstance(value, list)
            or len(value) != 3
            or value[1:] != [self.head_sha, self._index["source_identity"]]
        ):
            raise ValueError("native hosted scope Source binding differs from authenticated exact Source")
        return value[0], value[1], value[2]

    def original_pdfium_inputs(self, scope: str) -> dict[str, Any]:
        original = self._index["originals"][scope]
        raw = self.read_original_file(
            scope, {"path": original["specification_relative"], "sha256": original["specification_sha256"]}
        )
        specification = json_object_from_bytes(raw)
        if specification["scope"] != scope or specification["run_id"] != original["run_id"]:
            raise ValueError("native hosted exact spec scope/run differs")
        return dict(specification["source_inputs"]["pdfium"])

    def read_original_pdfium_wheel(self, scope: str) -> tuple[str, bytes]:
        row = self._index["pdfium_wheels"][scope]
        name = row["filename"]
        if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]*\.whl", name) is None:
            raise ValueError("native hosted original PDFium wheel filename differs")
        content = self.read_original_file(scope, row["artifact"])
        inputs = self.original_pdfium_inputs(scope)
        if inputs["wheel"]["sha256"] != hashlib.sha256(content).hexdigest() or inputs["wheel"]["bytes"] != len(content):
            raise ValueError("native hosted original PDFium wheel differs from actual Source-owned inputs")
        return name, content

    def original_launch_data(self, scope: str) -> dict[str, Any]:
        """Authenticated Source producer DATA; genuine launcher factory owns admission."""
        self.verify_source(self._source, scope=scope)
        return json_object_from_bytes(json.dumps(self._index["originals"][scope], allow_nan=False).encode())

    def native_receipt_binding(self) -> dict[str, str]:
        """Exact authenticated original aggregate DATA; no gate status inferred."""
        value = dict(self._index["native_receipt"])
        self.read_original_file(self._index["scopes"][0], value)
        return value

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
        run.get("id") != run_id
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
            or (job_count is not None and count != job_count)
        ):
            raise ValueError("native hosted producer job census is invalid or exceeds its Source bound")
        job_count = count
        jobs.extend(rows)
        if len(jobs) == count:
            break
        if len(rows) != 100 or len(jobs) > count:
            raise ValueError("native hosted producer job pagination is incomplete")
    if len(jobs) != job_count:
        raise ValueError("native hosted producer job listing is incomplete")
    selected_jobs = [
        job
        for job in jobs
        if job.get("name") == ("native-original" if cell is None else f"native-original-cell ({cell})")
    ]
    if (
        len(selected_jobs) != 1
        or selected_jobs[0].get("status") != "completed"
        or selected_jobs[0].get("conclusion") != "success"
        or selected_jobs[0].get("head_sha") != head_sha
    ):
        raise ValueError("native hosted exact original producer did not genuinely complete successfully")
    producer_step = "Original authenticated installed native format inventory"
    if cell is not None:
        producer_step += " (one project)"
    steps = [step for step in selected_jobs[0].get("steps", []) if step.get("name") == producer_step]
    if len(steps) != 1 or steps[0].get("status") != "completed" or steps[0].get("conclusion") != "success":
        raise ValueError("native hosted source-declared installed producer step did not pass")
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
        source, index, members, tuple(observations), deadline=deadline, key=_COLLECTOR_KEY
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
        self.repository = next(iter(cells.values())).repository
        self.run_id = next(iter(cells.values())).run_id
        self.head_sha = source.reference.commit
        self._verify_union_data(source, self._cells, deadline)
        for scope, held in self._cells.items():
            held.verify_source(source, scope=scope)
            binding = held.native_receipt_binding()
            validate_native_transport_receipt((scope,), json_object_from_bytes(held.read_original_file(scope, binding)))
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

    def read_original_file(self, scope: str, binding: object) -> bytes:
        self.verify_source(self._source, scope=scope)
        return self._cells[scope].read_original_file(scope, binding)

    def original_source_binding(self, scope: str) -> tuple[str, str, str]:
        self.verify_source(self._source, scope=scope)
        return self._cells[scope].original_source_binding(scope)

    def original_pdfium_inputs(self, scope: str) -> dict[str, Any]:
        self.verify_source(self._source, scope=scope)
        return self._cells[scope].original_pdfium_inputs(scope)

    def read_original_pdfium_wheel(self, scope: str) -> tuple[str, bytes]:
        self.verify_source(self._source, scope=scope)
        return self._cells[scope].read_original_pdfium_wheel(scope)

    def original_launch_data(self, scope: str) -> dict[str, Any]:
        self.verify_source(self._source, scope=scope)
        return self._cells[scope].original_launch_data(scope)

    def native_receipt_binding(self) -> dict[str, str]:
        raise ValueError("native cell union has distinct original receipts; consume every binding")

    def native_receipt_bindings(self) -> tuple[dict[str, str], ...]:
        return tuple(cell.native_receipt_binding() for cell in self._cells.values())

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
