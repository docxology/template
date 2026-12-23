"""Transfer supervised originals across the serial Current operation exactly once.

The live producer seals its own launches, never a decoded receipt. Only after
the producer closes can the same parent pack those launches on its still-live
outer clock. Current and portable readers keep their independent checks.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.project.public_acceptance_evidence import evidence_directory
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_cell_selection import native_transport_scopes
from infrastructure.reporting.native_format_joint_source import NativeOriginalLaunch
from infrastructure.reporting.native_full_worker_pdfium import NativePDFiumProvider
from infrastructure.reporting.native_original_supervisor import NativeOriginalSupervisor
from infrastructure.reporting.native_preflight_budget import WORKER_RETENTION_RESERVE_SECONDS
from infrastructure.reporting.native_source_external_admission import NativeSourceContext, _anchored_directory_identity
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_hosted_original_producer import NativeHostedTransportRequest


def _require_launch_clocks(outer: float, worker: float, provider: float, completion: float) -> None:
    """A worker cannot borrow the retention tail or renew the parent provider."""
    remaining(outer)
    if worker != outer - WORKER_RETENTION_RESERVE_SECONDS or provider != outer or not completion < worker:
        raise ValueError("native transport requires the exact supervised worker, provider and outer clocks")


class _ReceiptDirectory:
    """Bind the physical Original evidence directory before any Current work."""

    def __init__(self, root: Path, directory: Path, deadline: float) -> None:
        self.path = evidence_directory(root, directory)
        self.identity = _anchored_directory_identity(self.path, deadline)
        self.relative = (self.path / "receipt.json").relative_to(root).as_posix()

    def verify(self, deadline: float) -> None:
        if _anchored_directory_identity(self.path, deadline) != self.identity:
            raise ValueError("native transport Original evidence directory changed physical identity")

    def read(self, reader: SnapshotReader, binding: Mapping[str, str], deadline: float) -> ArtifactSnapshot:
        self.verify(deadline)
        receipt = reader.read(self.relative)
        if receipt.path.parent != self.path or binding != {"path": self.relative, "sha256": receipt.sha256}:
            raise ValueError("native transport requires the exact just-written Original receipt")
        return receipt


class NativeHostedHandoff:
    """One process-local grant from the actual Original owner for one successful receipt."""

    def __init__(
        self,
        source: NativeSourceContext,
        selected: Sequence[str],
        admitted: Sequence[Mapping[str, Any]],
        request: NativeHostedTransportRequest,
        *,
        directory: Path,
        deadline: float,
    ) -> None:
        owner = current_native_producer_operation()
        if owner is None or owner.source is not source or owner.deadline != deadline:
            raise ValueError("native transport requires the genuine live Source producer and its original clock")
        self._owner = owner
        self._thread = threading.current_thread()
        self._source = source
        self._deadline = deadline
        self._request = request
        root = source.bindings.current_root
        self._directory = _ReceiptDirectory(root, directory, deadline)
        self._selected = native_transport_scopes(selected)
        if tuple(row["scope"] for row in admitted) != self._selected:
            raise ValueError("native transport requires its complete supervised selection")
        launches = []
        for row in admitted:
            supervisor = row["supervisor"]
            if not isinstance(supervisor, NativeOriginalSupervisor):
                raise ValueError("native transport requires the actual Original supervisor")
            launch = supervisor.take_hosted_launch()
            provider = launch.pdfium_provider
            if (
                launch is not row["original_launch"]
                or launch.scope != row["scope"]
                or launch.run_id != owner.run_id
                or root / launch.specification_relative != directory / launch.scope / "spec.json"
                or not isinstance(provider, NativePDFiumProvider)
                or provider is not row["pdfium_provider"]
                or provider.source is not source
                or provider.scope != launch.scope
            ):
                raise ValueError("native transport refuses unrelated launch, scope or provider")
            _require_launch_clocks(deadline, launch.original_deadline, provider.deadline, launch.observed_completion)
            launches.append(launch)
        owner.verify(SnapshotReader(root), run_id=source.bindings.run_id, deadline=deadline)
        # Copies of the handle share this single consumption point.
        self._pending = iter((tuple(launches),))

    def claim(
        self,
        source: NativeSourceContext,
        originals: Mapping[str, NativeOriginalLaunch],
        request: NativeHostedTransportRequest,
        deadline: float,
        reader: SnapshotReader,
        binding: Mapping[str, str],
    ) -> ArtifactSnapshot:
        """Consume before I/O. A failed or interrupted pack cannot reuse the grant."""
        launches = next(self._pending, ())
        if (
            not launches
            or source is not self._source
            or request is not self._request
            or deadline != self._deadline
            or tuple(originals) != self._selected
            or any(originals[launch.scope] is not launch for launch in launches)
        ):
            raise ValueError("native transport requires the exact unused supervised Original handoff")
        self.verify_closed(reader)
        return self._directory.read(reader, binding, deadline)

    def verify_closed(self, reader: SnapshotReader) -> None:
        """Check serial ownership and fresh Source correspondence at both pack boundaries."""
        source, owner, deadline = self._source, self._owner, self._deadline
        remaining(deadline)
        if (
            owner._closed is not True
            or current_native_producer_operation() is not None
            or owner.owner_pid != os.getpid()
            or self._thread is not threading.current_thread()
            or owner.source is not source
            or owner.run_id != source.bindings.run_id
            or owner.deadline != deadline
        ):
            raise ValueError("native transport requires the same parent after Original and Current owners close")
        source.verify_correspondence(source.reference, source.bindings.current_root, reader, deadline)
        self._directory.verify(deadline)
