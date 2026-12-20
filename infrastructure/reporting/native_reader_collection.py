"""Live same-attempt custody of the complete installed native reader matrix."""

from __future__ import annotations

import base64
import hashlib
import io
import os
import stat
import sys
import uuid
import zipfile
import zlib
from collections.abc import Mapping
from dataclasses import InitVar, dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from infrastructure.project._hosted_api import fixed_hosted_api
from infrastructure.project._hosted_protocol import MAX_ARCHIVE, WORKFLOW, _context, collect_artifact_pages
from infrastructure.project.auxiliary_matrix_hosted import _jobs
from infrastructure.project.public_acceptance_evidence import evidence_directory
from infrastructure.project.public_reference_git import remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_format_pdf_source_decode_bounds import (
    MAX_SOURCE_DECODED_PIXELS,
    MAX_SOURCE_IMAGE_OCCURRENCES,
    MAX_SOURCE_IMAGE_PIXELS,
)
from infrastructure.reporting.native_hosted_original_custody import (
    NativeHostedArtifactCustodian,
    NativeHostedCellUnion,
    _api_utc,
    _native_artifact,
    _NativeArtifact,
    _receive_native_original_file,
)
from infrastructure.reporting.native_hosted_transport_archive import _file_identity
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation
    from infrastructure.reporting.release_readiness_profile import Requirement

_KEY = object()
_MAX_PROOF = 8 * 1024 * 1024
_JOB = "native-reader-cell"
_ARTIFACT = "required-source-reader-cell-"
_READ = "Read one authenticated native Original with the installed SDK"
_UPLOAD = "Upload verified reader proof"


def _reader_archive(raw: bytes) -> bytes:
    """Read one bounded regular file in memory, rejecting even normalized ZIP aliases."""
    if len(raw) > MAX_ARCHIVE:
        raise ValueError("native reader archive exceeds its transport bound")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            rows = archive.infolist()
            if len(rows) != 1:
                raise ValueError("native reader archive requires exactly one member")
            row = rows[0]
            if (
                row.filename != "reader.json"
                or row.orig_filename != row.filename
                or row.header_offset != 0
                or row.flag_bits & 1
                or row.external_attr & 0x10
                or stat.S_IFMT(row.external_attr >> 16) not in (0, stat.S_IFREG)
                or row.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or not 0 < row.file_size <= _MAX_PROOF
            ):
                raise ValueError("native reader archive requires a bounded regular reader.json")
            body = archive.read(row)
            if len(body) != row.file_size:
                raise ValueError("native reader archive decoded size differs")
            return body
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        raise ValueError("invalid native reader archive") from exc


def _successful_step(steps: list[dict[str, Any]], name: str) -> dict[str, Any]:
    found = [step for step in steps if step.get("name") == name]
    if len(found) != 1 or found[0].get("status") != "completed" or found[0].get("conclusion") != "success":
        raise ValueError(f"native reader requires one successful step: {name}")
    return found[0]


def _reader_targets(
    run: dict[str, Any], jobs: list[dict[str, Any]], artifacts: list[dict[str, Any]]
) -> dict[str, _NativeArtifact]:
    """Select every expected producer and upload from one complete live census."""
    producers = [job for job in jobs if str(job.get("name", "")).startswith(_JOB)]
    uploads = [row for row in artifacts if str(row.get("name", "")).startswith(_ARTIFACT)]
    cells = {scope: scope.removeprefix("templates/") for scope in PUBLIC_PROJECT_NAMES}
    if (
        len(producers) != len(cells)
        or len(uploads) != len(cells)
        or {job["name"] for job in producers} != {f"{_JOB} ({cell})" for cell in cells.values()}
        or {row["name"] for row in uploads} != {_ARTIFACT + cell for cell in cells.values()}
    ):
        raise ValueError("native reader producer or artifact roster is missing, repeated or unexpected")
    selected: dict[str, _NativeArtifact] = {}
    for scope, cell in cells.items():
        job = next(job for job in producers if job["name"] == f"{_JOB} ({cell})")
        row = next(row for row in uploads if row["name"] == _ARTIFACT + cell)
        artifact = _native_artifact(row, run["repository"]["id"], run["id"], run["head_sha"])
        steps = job.get("steps")
        if (
            type(job.get("run_id")) is not int
            or job["run_id"] != run["id"]
            or type(job.get("run_attempt")) is not int
            or job["run_attempt"] != run["run_attempt"]
            or job.get("head_sha") != run["head_sha"]
            or job.get("status") != "completed"
            or job.get("conclusion") != "success"
            or not isinstance(steps, list)
            or any(not isinstance(step, dict) for step in steps)
        ):
            raise ValueError("native reader producer did not pass in the exact current attempt")
        read, upload = _successful_step(steps, _READ), _successful_step(steps, _UPLOAD)
        if not (
            steps.index(read) < steps.index(upload)
            and _api_utc(job.get("started_at"))
            <= _api_utc(read.get("started_at"))
            <= _api_utc(read.get("completed_at"))
            <= _api_utc(upload.get("started_at"))
            <= artifact.created_at
            <= _api_utc(upload.get("completed_at"))
            <= _api_utc(job.get("completed_at"))
        ):
            raise ValueError("native reader proof was not produced during the successful upload step")
        selected[scope] = artifact
    return selected


def _check_budget(
    packets: Mapping[str, dict[str, Any]],
    *,
    repository: str,
    run_id: int,
    run_attempt: int,
    revision: str,
    source_identity: str,
) -> None:
    """Charge exactly one independently uploaded replay for each public scope."""
    if set(packets) != set(PUBLIC_PROJECT_NAMES):
        raise ValueError("native reader requires the complete public scope roster")
    occurrences = pixels = 0
    for scope, packet in packets.items():
        replay = packet.get("replay")
        if (
            not isinstance(replay, dict)
            or replay.get("scope") != scope
            or replay.get("repository") != repository
            or type(replay.get("run_id")) is not int
            or replay["run_id"] != run_id
            or type(replay.get("run_attempt")) is not int
            or replay["run_attempt"] != run_attempt
            or replay.get("revision") != revision
            or replay.get("source_identity") != source_identity
        ):
            raise ValueError("native reader replay differs from its exact scope, Source or run attempt")
        count, decoded = replay.get("admitted_occurrences"), replay.get("decoded_pixels")
        if (
            type(count) is not int
            or type(decoded) is not int
            or not 0 <= count <= decoded <= count * MAX_SOURCE_IMAGE_PIXELS
        ):
            raise ValueError("native reader replay has invalid decoded-image accounting")
        occurrences += count
        pixels += decoded
    if occurrences > MAX_SOURCE_IMAGE_OCCURRENCES or pixels > MAX_SOURCE_DECODED_PIXELS:
        raise ValueError("native reader matrix exceeds the shared Source image decoding budget")


@dataclass(frozen=True, slots=True, eq=False)
class NativeReaderMatrix:
    """A live collector, with no reconstruction path from retained proof bytes."""

    source: NativeSourceContext
    custodian: NativeHostedCellUnion
    deadline: float
    _pid: int
    _cells: Mapping[str, NativeHostedArtifactCustodian]
    _origin: tuple[str, int, int, str, str]
    _proofs: Mapping[str, tuple[str, str]]
    _observations: Mapping[str, tuple[int, ...]]
    _key: InitVar[object]

    def __post_init__(self, _key: object) -> None:
        # The immediate caller is the generated dataclass constructor.
        if _key is not _KEY or sys._getframe(2).f_code is not collect_reader_matrix.__code__:
            raise ValueError("native reader matrix requires the live fixed API collector")
        self._verify(PUBLIC_PROJECT_NAMES[0])

    def _verify(self, scope: str) -> None:
        remaining(self.deadline)
        owner = self.custodian
        identity = self.source.reference.source_identity
        if (
            os.getpid() != self._pid
            or scope not in self._proofs
            or tuple(self._proofs) != PUBLIC_PROJECT_NAMES
            or (owner.repository, owner.run_id, owner.run_attempt, owner.head_sha, identity) != self._origin
        ):
            raise ValueError("native reader matrix lost its live owner or complete scope membership")
        owner._verify_union_data(self.source, self._cells, self.deadline)
        self._cells[scope]._verify_collector_data(self.source, scope=scope)
        reader = SnapshotReader(self.source.bindings.current_root, operation_deadline=self.deadline)
        for label, identity in self._observations.items():
            if _file_identity(reader.public_path(label)) != identity:
                raise ValueError("native reader API, archive or proof observation changed")
        remaining(self.deadline)

    def bindings(self) -> dict[str, dict[str, str]]:
        """Return only portable proof bindings. The live observations stay here."""
        self._verify(PUBLIC_PROJECT_NAMES[0])
        return {scope: {"path": label, "sha256": digest} for scope, (label, digest) in self._proofs.items()}

    def require_candidate_files(
        self, custodian: NativeHostedArtifactCustodian, paths: dict[str, str]
    ) -> None:
        """A prior live download must never conceal a missing or extra candidate member."""
        if self.custodian is not custodian:
            raise ValueError("candidate and reader matrix have different Original owners")
        expected = {row["path"]: row["sha256"] for row in self.bindings().values()}
        observed = {path: digest for path, digest in paths.items() if path.startswith("output/readiness/reader-cells/")}
        if observed != expected:
            raise ValueError("candidate transport differs from the live reader proof census")

    def check_scope(
        self,
        operation: NativeReaderOperation,
        requirement: Requirement,
        details: dict[str, Any],
        reader: SnapshotReader,
    ) -> None:
        """Read the exact proof into the caller's snapshot and validate its semantics afresh."""
        from infrastructure.reporting.native_format_joint_source import NativeReaderOperation
        from infrastructure.reporting.native_hosted_publication import NativeHostedPublication
        from infrastructure.reporting.native_reader_matrix import validate_reader_packet

        scope = requirement.scope

        def verify_owner() -> None:
            if (
                type(operation) is not NativeReaderOperation
                or operation.reader_matrix is not self
                or operation.reader_capture is not None
                or operation.source is not self.source
                or operation.deadline != self.deadline
                or type(operation.publication) is not NativeHostedPublication
                or operation.publication.custodian is not self.custodian
                or set(operation.originals) != set(PUBLIC_PROJECT_NAMES)
                or reader.native_operation is not operation
                or reader.root != self.source.bindings.current_root
                or reader.operation_deadline not in (None, self.deadline)
            ):
                raise ValueError("native reader proof lacks its live operation, Source or Original collector")
            self._verify(scope)

        verify_owner()
        label, digest = self._proofs[scope]
        proof = reader.read(label, max_bytes=_MAX_PROOF)
        if proof.sha256 != digest:
            raise ValueError("native reader proof differs from its authenticated upload")
        validate_reader_packet(proof.json_object(), operation, requirement, details, reader)
        verify_owner()


def collect_reader_matrix(
    source: NativeSourceContext,
    custodian: NativeHostedArtifactCustodian,
    *,
    repository: str,
    run_id: int,
    revision: str,
    deadline: float,
) -> NativeReaderMatrix:
    """Authenticate all reader jobs and their actual uploads in this Source operation."""
    remaining(deadline)
    _context(repository, run_id, revision)
    if (
        type(source) is not NativeSourceContext
        or type(custodian) is not NativeHostedCellUnion
        or custodian.deadline != deadline
        or (custodian.repository, custodian.run_id, custodian.head_sha) != (repository, run_id, revision)
    ):
        raise ValueError("native reader matrix needs the complete same-run Original union and Source clock")
    custodian.verify_source(source, scope=PUBLIC_PROJECT_NAMES[0])
    cells, attempt, identity = custodian._cells, custodian.run_attempt, source.reference.source_identity
    root = source.bindings.current_root
    directory = evidence_directory(root, root / ("output/readiness/reader-matrix-live-" + uuid.uuid4().hex), fresh=True)
    directory.mkdir(parents=True, mode=0o700)
    api = fixed_hosted_api(
        root,
        directory,
        repository=repository,
        run_id=run_id,
        head_sha=revision,
        deadline=deadline,
        environment=os.environ.copy(),
    )
    observations: dict[str, tuple[int, ...]] = {}

    def retain(label: str, digest: str) -> bytes:
        remaining(deadline)
        reader = SnapshotReader(root, operation_deadline=deadline)
        item = reader.read(label)
        if label in observations or item.sha256 != digest:
            raise ValueError("native reader evidence is repeated or differs from its live bytes")
        observations[label] = _file_identity(item.path)
        if not reader.unchanged():
            raise ValueError("native reader evidence changed during collection")
        return item.content

    def process(binding: dict[str, str]) -> dict[str, Any]:
        raw = json_object_from_bytes(retain(binding["path"], binding["sha256"]))
        return json_object_from_bytes(raw["stdout"].encode())

    def observe(result: tuple[dict[str, Any], dict[str, str]]) -> dict[str, Any]:
        response, binding = result
        if process(binding) != response:
            raise ValueError("native reader observation differs from its original API response")
        return response

    run = observe(api.run_metadata())
    repo, head = run.get("repository"), run.get("head_repository")
    if (
        type(run.get("id")) is not int
        or run["id"] != run_id
        or type(run.get("run_attempt")) is not int
        or run["run_attempt"] != attempt
        or attempt <= 0
        or run.get("head_sha") != revision
        or run.get("path") != WORKFLOW
        or not isinstance(repo, dict)
        or not isinstance(head, dict)
        or repo.get("full_name") != repository
        or head.get("full_name") != repository
        or type(repo.get("id")) is not int
        or type(head.get("id")) is not int
        or not repo["id"] == head["id"] > 0
    ):
        raise ValueError("native reader matrix has a foreign repository, workflow, commit or attempt")
    workflow = observe(api.workflow_metadata())
    if (
        workflow.get("path") != WORKFLOW
        or not isinstance(workflow.get("content"), str)
        or base64.b64decode(workflow["content"]) != source.current_source_reader.read(WORKFLOW).content
    ):
        raise ValueError("native reader workflow differs from its admitted Source")
    pages: list[dict[str, Any]] = []
    for page in range(1, 6):
        response = observe(api.job_page(page))
        count = response.get("total_count")
        if type(count) is not int or not 0 < count <= 500:
            raise ValueError("native reader job census exceeds the Source bound")
        pages.append(response)
        if page * 100 >= count:
            break
    jobs = _jobs(pages)
    if any(job["id"] <= 0 for job in jobs):
        raise ValueError("native reader job census contains an invalid identifier")
    listing, _ = collect_artifact_pages(lambda page: observe(api.artifact_page(page)))
    targets = _reader_targets(run, jobs, listing["artifacts"])
    packets: dict[str, dict[str, Any]] = {}
    proofs: dict[str, tuple[str, str]] = {}
    for scope, artifact in targets.items():
        metadata = observe(api.artifact_metadata(artifact.artifact_id))
        if _native_artifact(metadata, repo["id"], run_id, revision) != artifact:
            raise ValueError("native reader artifact changed after live selection")
        archive = directory / (artifact.name + ".zip")
        content, binding = api.download_artifact(artifact.artifact_id, archive)
        digest = hashlib.sha256(content).hexdigest()
        if (
            artifact.size != len(content)
            or artifact.digest != "sha256:" + digest
            or process(binding) != {"original_exit_code": 0, "archive_sha256": digest}
        ):
            raise ValueError("native reader ZIP differs from its authenticated download")
        retain(archive.relative_to(root).as_posix(), digest)
        body = _reader_archive(content)
        label = f"output/readiness/reader-cells/{scope.removeprefix('templates/')}/reader.json"
        _receive_native_original_file(root, label, body, published_snapshot=None)
        digest = hashlib.sha256(body).hexdigest()
        packets[scope] = json_object_from_bytes(retain(label, digest))
        proofs[scope] = label, digest
    _check_budget(
        packets, repository=repository, run_id=run_id, run_attempt=attempt, revision=revision, source_identity=identity
    )
    custodian.verify_source(source, scope=PUBLIC_PROJECT_NAMES[-1])
    return NativeReaderMatrix(
        source,
        custodian,
        deadline,
        os.getpid(),
        cells,
        (repository, run_id, attempt, revision, identity),
        MappingProxyType(proofs),
        MappingProxyType(observations),
        _KEY,
    )
