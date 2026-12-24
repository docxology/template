"""Validate bounded transport DATA for the Source-declared upload steps.

This utility checks exact frozen bytes and membership. It does not construct
native process, Source, runtime, hosted-origin or publication capabilities.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import read_bytes_confined
from infrastructure.project.public_hosted_origin import MAX_ARCHIVE, _context
from infrastructure.project.public_reference_git import committed_blobs, inventory, remaining
from infrastructure.project.public_scope import public_cell_scope
from infrastructure.reporting.native_cell_selection import cell_artifact_names
from infrastructure.reporting.native_hosted_publication import _observed_outputs, exact_source
from infrastructure.reporting.native_hosted_transport_archive import (
    MAX_CHUNK,
    MAX_FAILED_CHUNKS,
    MAX_FAILED_MEMBER,
    MAX_MEMBERS,
    MAX_NATIVE_CHUNKS,
    MAX_NATIVE_MEMBER,
    MAX_SHARD,
    MAX_SHARDS,
    MAX_TOTAL,
    SCHEMA as NATIVE_SCHEMA,
    _archive,
    _file_identity,
    _hash,
    _path,
    is_transport_output,
)
from infrastructure.reporting.readiness_receipts import _public_source_trees, source_fingerprint
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.reporting.required_candidate_transport import (
    INDEX_PATH as CANDIDATE_INDEX,
    SCHEMA as CANDIDATE_SCHEMA,
    SHARD_PREFIX as CANDIDATE_PREFIX,
)
from infrastructure.reporting.native_failed_transport import SCHEMA as FAILED_SCHEMA

LARGE_FAILED_SNAPSHOT_THRESHOLD = MAX_ARCHIVE


def transport_artifact_names(kind: str, cell: str | None = None) -> tuple[str, str, str]:
    """Return the (index filename, primary artifact, shard prefix) names for one target.

    A sharded cell renames only the artifacts: the producer's index filename and
    shard member names stay the same, so the reader's per-artifact discovery and
    the published candidate schema are unchanged.

    Every kind is cell-named, not only ``native``. A matrix lane runs sibling
    cells concurrently and ``actions/upload-artifact`` collides on a duplicate
    name within one run, so a kind that ignored ``cell`` would merge every cell
    into one artifact and lose which cell produced which bytes. ``cell=None``
    keeps the unsharded names byte-identical.
    """
    if kind == "native":
        filename = "native-index.json"
        primary, prefix = cell_artifact_names(cell)
    elif kind == "candidate":
        filename, primary, prefix = CANDIDATE_INDEX, "platform-required-acceptance", CANDIDATE_PREFIX
    elif kind in {"failed-native", "failed-reader", "failed-handoff"}:
        label = kind.removeprefix("failed-")
        filename = kind + "-index.json"
        primary = "required-source-" + label + "-failure-index"
        prefix = "required-source-" + label + "-failure-shard-"
    else:
        raise ValueError("transport upload requires one Source-owned confined target")
    if cell is not None and kind != "native":
        # Refuse an undeclared or path-bearing cell exactly as the native form does.
        public_cell_scope(cell)
        primary = primary + "-cell-" + cell
        prefix = primary + "-shard-"
    return filename, primary, prefix


def _verify_publication(
    root: Path,
    published: Path,
    revision: str,
    identity: str,
    verified: dict[str, tuple[str, int]],
    cell: str | None,
) -> None:
    """Check the pristine checkout and every difference in the disposable mirror."""
    published = published.absolute()
    if root.is_relative_to(published) or published.is_relative_to(root) or published != published.resolve(strict=True):
        raise ValueError("transport needs an independent pristine checkout")
    # One finite upload-side Git inspection. No producer clock or authority is reopened.
    deadline = time.monotonic() + 300
    reference = inventory(published, revision, deadline)
    if not exact_source(published, revision) or inventory(root, revision, deadline) != reference:
        raise ValueError("transport checkouts differ from the exact published revision")
    if source_fingerprint(published) != identity:
        raise ValueError("transport index differs from the pristine publication identity")
    # Compare the same pure Source trees as the fingerprint, separately from
    # deliverables that Original legitimately regenerated after checkout.
    if tuple(_public_source_trees(published)) != tuple(_public_source_trees(root)):
        raise ValueError("transport mirror differs from the public Source trees")
    changes = _observed_outputs(root, committed_blobs(reference), verified, deadline)
    if cell is not None:
        prefix = f"projects/{public_cell_scope(cell)}/output/"
        if any(not label.startswith(prefix) for label in changes):
            raise ValueError("transport changes outputs outside its declared native cell")
    if not exact_source(published, revision):
        raise ValueError("transport publication changed while checking the mirror")
    remaining(deadline)


def prepare_transport_upload(
    root: Path,
    directory: Path,
    *,
    kind: str,
    repository: str,
    run_id: int,
    revision: str,
    cell: str | None = None,
    published_root: Path | None = None,
    large_failed_snapshot_threshold: int = LARGE_FAILED_SNAPSHOT_THRESHOLD,
) -> dict[str, Any]:
    """Return a checked upload plan; no gate acceptance is inferred from DATA."""
    _context(repository, run_id, revision)
    failed = kind in {"failed-native", "failed-reader", "failed-handoff"}
    publication = None if failed else published_root
    if publication is not None and root.absolute() != root.resolve(strict=True):
        raise ValueError("transport refuses an aliased mirror")
    root = root.resolve(strict=True)
    directory = directory.absolute()
    if kind not in {
        "native",
        "candidate",
        "failed-native",
        "failed-reader",
        "failed-handoff",
    } or not directory.is_relative_to(root):
        raise ValueError("transport upload requires one Source-owned confined target")
    reader = SnapshotReader(root)
    relative = directory.relative_to(root).as_posix()
    reader.public_path(relative)
    filename, primary, prefix = transport_artifact_names(kind, cell)
    schema = FAILED_SCHEMA if failed else (NATIVE_SCHEMA if kind == "native" else CANDIDATE_SCHEMA)
    index = reader.read(f"{relative}/index/{filename}", max_bytes=MAX_ARCHIVE)
    data = index.json_object()
    if (
        data.get("schema_version") != schema
        or data.get("repository") != repository
        or data.get("hosted_run_id") != run_id
        or data.get("source_commit") != revision
        or (publication is None and data.get("source_identity") != source_fingerprint(root))
    ):
        raise ValueError("transport index differs from the selected Source/run/repository target")
    shards, files = data.get("shards"), data.get("files")
    if (
        not isinstance(shards, list)
        or not 0 < len(shards) <= MAX_SHARDS
        or not isinstance(files, list)
        or not 0 < len(files) <= MAX_MEMBERS
    ):
        raise ValueError("transport index exceeds the declared shard/logical-file census")
    chunks: dict[str, int] = {}
    retained: dict[Path, tuple[int, ...]] = {index.path: _file_identity(index.path)}
    chunk_total = logical_total = 0
    for ordinal, row in enumerate(shards):
        expected = f"{kind}-shard-{ordinal:04d}.zip"
        if not isinstance(row, dict) or set(row) != {"filename", "sha256", "members"} or row["filename"] != expected:
            raise ValueError("transport shard identity/ordinal fields differ")
        shard_reader = SnapshotReader(root)
        held = shard_reader.read(f"{relative}/shard-{ordinal:04d}/{expected}", max_bytes=MAX_ARCHIVE)
        retained[held.path] = _file_identity(held.path)
        if held.sha256 != _hash(row["sha256"]):
            raise ValueError("transport retained shard body differs from the frozen producer index")
        members = _archive(held.content, maximum=MAX_SHARD, count=MAX_MEMBERS)
        if row["members"] != [
            {"path": key, "sha256": hashlib.sha256(value).hexdigest(), "bytes": len(value)}
            for key, value in sorted(members.items())
        ]:
            raise ValueError("transport shard member bytes/hash/count differ")
        for label, content in members.items():
            digest = _hash(label.removeprefix("chunks/"))
            if (
                label != "chunks/" + digest
                or digest in chunks
                or len(content) > MAX_CHUNK
                or hashlib.sha256(content).hexdigest() != digest
            ):
                raise ValueError("transport chunks are repeated, foreign or changed")
            chunks[digest] = len(content)
            chunk_total += len(content)
            if chunk_total > MAX_TOTAL:
                raise ValueError("transport whole chunk target exceeds its declared8GiB bound")
        if not shard_reader.unchanged():
            raise ValueError("transport shard changed during upload planning")
    verified: dict[str, tuple[str, int]] = {}
    used: set[str] = set()
    member_bound = MAX_FAILED_MEMBER if failed else MAX_NATIVE_MEMBER
    chunk_bound = MAX_FAILED_CHUNKS if failed else MAX_NATIVE_CHUNKS
    for row in files:
        if not isinstance(row, dict) or set(row) != {"path", "sha256", "bytes", "chunks"}:
            raise ValueError("transport logical member fields differ")
        label, digest = _path(row["path"]), _hash(row["sha256"])
        if (
            label in verified
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= member_bound
            or not isinstance(row["chunks"], list)
            or len(row["chunks"]) > chunk_bound
        ):
            if failed:
                raise ValueError("transport logical file census exceeds bounded failed-diagnostic member limits")
            raise ValueError("transport logical file census exceeds bounded native member limits")
        label_path = reader.public_path(label)
        if publication is not None and not is_transport_output(label):
            raise ValueError("transport cannot replace published Source")
        sizes = []
        for block in row["chunks"]:
            key = _hash(block)
            if key not in chunks:
                raise ValueError("transport logical member references an unowned chunk")
            used.add(key)
            sizes.append(chunks[key])
        if sum(sizes) != row["bytes"]:
            raise ValueError("transport logical member decoded size differs")
        # Source producer already froze its logical bytes; uploader checks them
        # again without interpreting any native/publication acceptance status.
        if failed and row["bytes"] > large_failed_snapshot_threshold:
            before = _file_identity(label_path)
            content = read_bytes_confined(root, label_path, max_bytes=member_bound)
            if _file_identity(label_path) != before:
                raise ValueError("transport logical body changed during upload planning")
            collected_digest = hashlib.sha256(content).hexdigest()
            if collected_digest != digest or len(content) != row["bytes"]:
                raise ValueError("transport logical body changed before upload")
            if row["chunks"] != [
                hashlib.sha256(content[offset : offset + MAX_CHUNK]).hexdigest()
                for offset in range(0, len(content), MAX_CHUNK)
            ]:
                raise ValueError("transport ordered chunks differ from the exact logical bytes")
            retained[label_path] = before
            verified[label] = collected_digest, len(content)
            logical_total += row["bytes"]
            if logical_total > MAX_TOTAL:
                raise ValueError("transport whole logical target exceeds its declared8GiB bound")
            continue
        file_reader = SnapshotReader(root)
        held = file_reader.read(label, max_bytes=member_bound)
        if held.sha256 != digest or len(held.content) != row["bytes"]:
            raise ValueError("transport logical body changed before upload")
        if row["chunks"] != [
            hashlib.sha256(held.content[offset : offset + MAX_CHUNK]).hexdigest()
            for offset in range(0, len(held.content), MAX_CHUNK)
        ]:
            raise ValueError("transport ordered chunks differ from the exact logical bytes")
        if not file_reader.unchanged():
            raise ValueError("transport logical body changed during upload planning")
        retained[held.path] = _file_identity(held.path)
        verified[label] = held.sha256, len(held.content)
        logical_total += row["bytes"]
        if logical_total > MAX_TOTAL:
            raise ValueError("transport whole logical target exceeds its declared8GiB bound")
    if publication is not None:
        _verify_publication(
            root,
            publication,
            revision,
            _hash(data.get("source_identity")),
            verified,
            cell if kind == "native" else None,
        )
    if (
        used != set(chunks)
        or not reader.unchanged()
        or any(_file_identity(path) != identity for path, identity in retained.items())
    ):
        raise ValueError("transport frozen membership/identity changed before upload")
    return {
        "primary_name": primary,
        "index_filename": filename,
        "shard_prefix": prefix,
        "member_prefix": kind,
        "cell": cell or "",
        "shard_count": len(shards),
        "index_sha256": index.sha256,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--published-root", type=Path, help="Independent pristine checkout for hosted uploads")
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument(
        "--kind", required=True, choices=("native", "candidate", "failed-native", "failed-reader", "failed-handoff")
    )
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--cell", default="", help="name the native artifact for one sharded matrix cell")
    args = parser.parse_args(argv)
    try:
        plan = prepare_transport_upload(
            args.repo_root,
            args.directory,
            kind=args.kind,
            repository=args.repository,
            run_id=args.run_id,
            revision=args.revision,
            cell=args.cell or None,
            published_root=args.published_root,
        )
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        # stdout is a GitHub Actions output file. Only a complete, validated
        # plan may write to it, even if a path in the diagnostic spans lines.
        sys.stderr.write("transport upload refused: " + str(error) + "\n")
        return 2
    for key, value in plan.items():
        sys.stdout.write(f"{key}={value}" + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
