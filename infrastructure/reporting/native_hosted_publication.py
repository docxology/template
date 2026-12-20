"""Keep published deliverables separate from authenticated regenerated Originals.

The pristine, Git-bound reference supplies every common and runtime obligation.
Only the disposable native mirror receives Original output. Every dirty entry
there must be explained by an exact file delivered by this run's collector.
"""

from __future__ import annotations

import os
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

from infrastructure.project.public_reference_git import GitFile, blob_identity, committed_blobs, inventory, remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_cell_selection import native_transport_scopes
from infrastructure.reporting.native_hosted_transport_archive import _file_identity
from infrastructure.reporting.readiness_receipts import source_fingerprint
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

if TYPE_CHECKING:
    from collections.abc import Mapping

    from infrastructure.project.public_reference import PublicReference
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation
    from infrastructure.reporting.native_hosted_original_custody import NativeHostedArtifactCustodian
    from infrastructure.reporting.native_source_external_admission import NativeSourceContext


def _status(root: Path) -> bytes:
    observed = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
            "-c",
            "core.hooksPath=/dev/null",
            "-C",
            str(root),
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
        ],
        capture_output=True,
        timeout=10,
        check=False,
        env={
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_NO_LAZY_FETCH": "1",
            "GIT_TERMINAL_PROMPT": "0",
        },
    )
    if observed.returncode:
        raise ValueError("native checkout status is unavailable")
    return observed.stdout


def exact_source(root: Path, revision: str) -> bool:
    """Require a clean checkout, including all untracked files."""
    from infrastructure.publishing.release_acceptance import _checkout_revision

    try:
        return not _status(root) and _checkout_revision(root) == revision
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _output(label: str) -> bool:
    path = Path(label)
    return (
        path.as_posix() == label
        and ".." not in path.parts
        and len(path.parts) >= 5
        and path.parts[0] == "projects"
        and "/".join(path.parts[1:3]) in PUBLIC_PROJECT_NAMES
        and path.parts[3] == "output"
    )


def committed_output(root: Path, label: str, binding: tuple[GitFile, str] | None) -> bytes | None:
    """Recover tracked volatile reports omitted by the stable deliverable inventory."""
    if binding is None or not _output(label):
        return None
    entry, algorithm = binding
    reader = SnapshotReader(root)
    original = reader.read(label)
    if (
        entry.path != label
        or entry.mode != "100644"
        or blob_identity(original.content, algorithm) != entry.oid
        or not reader.unchanged()
    ):
        raise ValueError("native output replacement lacks its exact committed publication bytes")
    return original.content


def require_pristine_mirror(source: NativeSourceContext, deadline: float) -> None:
    """Before accepting any downloads, both checkouts must represent the same publication."""
    reference, root = source.reference, source.bindings.current_root
    if (
        root == reference.root
        or not exact_source(reference.root, reference.commit)
        or not exact_source(root, reference.commit)
        or inventory(root, reference.commit, deadline) != reference.git
        or source_fingerprint(root) != reference.source_identity
    ):
        raise ValueError("hosted readback requires a clean mirror of the exact published Source")
    remaining(deadline)


def _observed_outputs(
    root: Path,
    published: Mapping[str, tuple[GitFile, str]],
    retained: Mapping[str, tuple[str, int]],
    deadline: float,
) -> dict[str, tuple[int, ...]]:
    """Admit only unstaged regular output additions or replacements, by bytes."""
    status = _status(root)
    observed: dict[str, tuple[int, ...]] = {}
    if status and not status.endswith(b"\0"):
        raise ValueError("incomplete native mirror status")
    for row in status.split(b"\0")[:-1]:
        remaining(deadline)
        kind, label = row[:3], row[3:].decode("utf-8", "strict")
        if (
            kind not in (b" M ", b"?? ")
            or (kind == b" M ") != (label in published)
            or not _output(label)
            or label in observed
            or label not in retained
        ):
            raise ValueError("native mirror contains an unauthenticated change")
        reader = SnapshotReader(root)
        artifact = reader.read(label)
        mode = artifact.path.lstat().st_mode
        if (
            not stat.S_ISREG(mode)
            or mode & 0o111
            or (label in published and published[label][0].mode != "100644")
            or (artifact.sha256, len(artifact.content)) != retained[label]
        ):
            raise ValueError("native mirror output differs from the authenticated Original")
        observed[label] = _file_identity(artifact.path)
        if not reader.unchanged():
            raise ValueError("native mirror output changed while checking its bytes")
    return observed


def hosted_original_scopes(custodian: NativeHostedArtifactCustodian) -> tuple[str, ...]:
    """Read the exact selection from the original collector, never from a reader's request."""
    from infrastructure.reporting.native_hosted_original_custody import (
        NativeHostedArtifactCustodian,
        NativeHostedCellUnion,
    )

    if type(custodian) is NativeHostedCellUnion:
        if tuple(custodian._cells) == PUBLIC_PROJECT_NAMES:
            return PUBLIC_PROJECT_NAMES
    elif type(custodian) is NativeHostedArtifactCustodian:
        scopes = native_transport_scopes(custodian._index["scopes"])
        if scopes == tuple(custodian._scope_records):
            return scopes
    raise ValueError("native publication needs the exact authenticated Original selection")


@dataclass(frozen=True, slots=True, eq=False)
class NativeHostedPublication:
    """Live comparison of an unchanged publication with one specific collector's mirror."""

    source: NativeSourceContext
    custodian: NativeHostedArtifactCustodian
    deadline: float
    scopes: tuple[str, ...] = field(init=False)
    _owner: int = field(default_factory=os.getpid, init=False)
    _retained: Mapping[str, tuple[str, int]] = field(init=False)
    _observed: Mapping[str, tuple[int, ...]] = field(init=False)
    _regenerated: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "scopes", hosted_original_scopes(self.custodian))
        if self.custodian.deadline != self.deadline:
            raise ValueError("native publication requires the original live hosted collector")
        self.custodian.verify_source(self.source, scope=self.scopes[0])
        root = self.source.bindings.current_root
        bindings = self.custodian.retained_file_bindings()
        retained = {r["path"]: (r["sha256"], r["bytes"]) for r in bindings if _output(r["path"])}
        observed = _observed_outputs(root, committed_blobs(self.source.reference.git), retained, self.deadline)
        object.__setattr__(self, "_retained", MappingProxyType(retained))
        object.__setattr__(self, "_observed", MappingProxyType(observed))
        object.__setattr__(self, "_regenerated", source_fingerprint(root))
        remaining(self.deadline)

    def reference(self, root: Path, operation: NativeReaderOperation) -> PublicReference:
        """Resolve the live immutable Source, without accepting a caller-supplied path."""
        remaining(self.deadline)
        if (
            os.getpid() != self._owner
            or operation.source is not self.source
            or operation.deadline != self.deadline
            or self.custodian.deadline != self.deadline
            or operation.publication is not self
            or tuple(operation.originals) != self.scopes
            or hosted_original_scopes(self.custodian) != self.scopes
            or root != self.source.bindings.current_root
        ):
            raise ValueError("native publication belongs to another owner, Source or deadline")
        return self.source.reference

    def verify(self, root: Path, operation: NativeReaderOperation, revision: str) -> None:
        """Verify the clean reference and every admitted difference on the mirror."""
        original = self.reference(root, operation)
        self.custodian.verify_source(self.source, scope=self.scopes[0])
        if (
            original.commit != revision
            or not exact_source(original.root, revision)
            or inventory(root, revision, self.deadline) != original.git
            or _observed_outputs(root, committed_blobs(original.git), self._retained, self.deadline) != self._observed
            or source_fingerprint(root) != self._regenerated
        ):
            raise ValueError("native publication or Original evidence changed during readback")
        remaining(self.deadline)


def publication_root(reader: SnapshotReader) -> Path:
    """Select immutable inputs for runtime obligations and the shared receipt fingerprint."""
    operation = reader.native_operation
    if operation is None:
        return reader.root
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation

    if not isinstance(operation, NativeReaderOperation) or operation.publication is None:
        return reader.root
    return operation.publication.reference(reader.root, operation).root


def exact_aggregate_source(root: Path, revision: str, operation: NativeReaderOperation | None) -> bool:
    """Only a genuinely collected mirror can contain derived modifications."""
    from infrastructure.reporting.native_format_joint_source import NativeReaderOperation

    if operation is not None and not isinstance(operation, NativeReaderOperation):
        raise ValueError("aggregate publication needs the actual native reader")
    if operation is None or operation.publication is None:
        return exact_source(root, revision)
    if operation.publication.scopes != PUBLIC_PROJECT_NAMES:
        raise ValueError("aggregate requires the complete hosted Original roster")
    operation.publication.verify(root, operation, revision)
    return True
