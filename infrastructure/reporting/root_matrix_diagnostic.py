"""Report the four Root results without producing any qualification receipt."""

from __future__ import annotations

import os
import time
from pathlib import Path

from infrastructure.project._hosted_protocol import ArtifactListingGrew
from infrastructure.project.public_hosted_origin import ARTIFACTS, HostedReadbackContext, collect_hosted_origin
from infrastructure.reporting.readiness_receipts import GateEvidence, source_fingerprint
from infrastructure.reporting.release_readiness_profile import _gate, required_profile
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.reporting.required_acceptance_aggregate import hosted_root_projection, merge_receipts


def read_root_matrix(root: Path, context: HostedReadbackContext) -> tuple[GateEvidence, ...]:
    """Recheck all owned cases, policy and coverage against the current checkout."""
    reader = SnapshotReader(root, hosted_origin=context)
    fingerprint = source_fingerprint(root)
    requirements, faults = required_profile(root, reader, fingerprint)
    selected = [
        item for item in requirements if item.kind == "root-case" or item.id in {"root:case-policy", "root:coverage"}
    ]
    if not any(item.kind == "root-case" for item in selected) or any(fault.id.startswith("root:") for fault in faults):
        raise ValueError("Cannot verify the declared Root inventory")
    originals = {
        (host, minor): reader.read(f"output/readiness/root-{host}-{minor}/receipt.json").json_object()
        for host, minor in ARTIFACTS.values()
    }
    entries = merge_receipts(
        hosted_root_projection(originals, selected),
        revision=context.head_sha,
        fingerprint=fingerprint,
        version=selected[0].platform_version,
        required={item.id for item in selected},
    )["gates"]
    results = tuple(_gate(item, entries, reader, fingerprint) for item in selected)
    if not reader.unchanged() or source_fingerprint(root) != fingerprint:
        raise ValueError("Source or original Root evidence changed during verification")
    return results


def _collect(root: Path, repository: str, run_id: int, revision: str) -> dict[str, str]:
    """Give concurrent native uploads up to two whole-list restarts on one clock."""
    deadline = time.monotonic() + 180
    for attempt in range(1, 4):
        directory = root / "output/readiness" / f"root-diagnostic-{attempt}"
        try:
            return collect_hosted_origin(
                root,
                directory,
                repository=repository,
                run_id=run_id,
                head_sha=revision,
                operation_deadline=deadline,
            )
        except ArtifactListingGrew as error:
            # No archive has been selected yet. Keep the prior API responses
            # intact and start at page one, never combining two observations.
            if attempt == 3:
                raise
            print(f"Retaining {directory.name} ({error}). Rechecking the complete listing.", flush=True)
    raise AssertionError("unreachable")


def main() -> int:
    root = Path.cwd().resolve()
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    revision = os.environ["GITHUB_SHA"]
    binding = _collect(root, repository, run_id, revision)
    results = read_root_matrix(root, HostedReadbackContext(binding, repository, run_id, revision))
    print(f"### Root results for `{revision}`\n")
    for result in results:
        print(f"- `{result.id}` **{result.state}** {result.diagnostic}")
    return 0 if results and all(result.state == "pass" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
