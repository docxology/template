"""Lock-integrity-authenticated offline responses for exact reviewed CDN URLs."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import tarfile
from io import BytesIO
from functools import lru_cache
from pathlib import Path
from typing import Any

from infrastructure.core.files.secure_write import atomic_write_bytes_confined, hold_confined_directory
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

CDN_DIRECTORY = Path("output/readiness/native-dependencies/native-cdn")
PACKAGES = {
    "mathjax": ("mathjax-4.0.0.tgz", "https://cdn.jsdelivr.net/npm/mathjax@4.0.0/"),
    "@mathjax/mathjax-newcm-font": (
        "mathjax-mathjax-newcm-font-4.0.0.tgz",
        "https://cdn.jsdelivr.net/npm/@mathjax/mathjax-newcm-font@4.0.0/",
    ),
}


def compile_cdn_assets(reader: SnapshotReader) -> list[dict[str, Any]]:
    """Verify official npm archive integrity before deriving every response byte."""
    declarations = reader.read("package.json").json_object()
    lock = reader.read("package-lock.json").json_object()
    results: list[dict[str, Any]] = []
    total = 0
    for name, (filename, prefix) in PACKAGES.items():
        if (
            declarations.get("dependencies", {}).get(name) or declarations.get("devDependencies", {}).get(name)
        ) != "4.0.0":
            raise ValueError("offline CDN dependency is not exact source-declared version")
        entry = lock.get("packages", {}).get(f"node_modules/{name}", {})
        if entry.get("version") != "4.0.0" or not str(entry.get("resolved", "")).startswith(
            "https://registry.npmjs.org/"
        ):
            raise ValueError("offline CDN archive lacks official exact source lock identity")
        archive = reader.read(f"output/readiness/native-dependencies/{filename}")
        integrity = "sha512-" + base64.b64encode(hashlib.sha512(archive.content).digest()).decode()
        if entry.get("integrity") != integrity:
            raise ValueError("offline CDN archive bytes differ from official npm lock integrity")
        with tarfile.open(fileobj=BytesIO(archive.content), mode="r:gz") as package:
            seen = set()
            for member in package.getmembers():
                path = Path(member.name)
                if not path.parts or path.parts[0] != "package" or ".." in path.parts or path.is_absolute():
                    raise ValueError("offline dependency archive member escapes package")
                if member.isdir():
                    continue
                if not member.isfile() or member.name in seen or member.size > 8 * 1024 * 1024:
                    raise ValueError("offline dependency archive member is not a bounded unique regular file")
                seen.add(member.name)
                relative = path.relative_to("package").as_posix()
                if name != "mathjax" and not (
                    relative.startswith("chtml/") or relative in {"chtml.js", "package.json"}
                ):
                    continue
                handle = package.extractfile(member)
                if handle is None:
                    raise ValueError("offline archive omitted declared member bytes")
                content = handle.read(8 * 1024 * 1024 + 1)
                total += len(content)
                if total > 96 * 1024 * 1024 or len(results) >= 3000:
                    raise ValueError("offline CDN dependency closure exceeds finite budget")
                results.append(
                    {
                        "url": prefix + relative,
                        "archive": {"path": archive.relative, "sha256": archive.sha256},
                        "member": member.name,
                        "sha256": hashlib.sha256(content).hexdigest(),
                    }
                )
    if not results or len({row["url"] for row in results}) != len(results):
        raise ValueError("offline CDN response URLs are absent or repeated")
    return sorted(results, key=lambda row: row["url"])


def cdn_member_bytes(row: dict[str, Any], reader: SnapshotReader) -> bytes:
    archive = reader.read(row["archive"]["path"])
    if archive.sha256 != row["archive"]["sha256"]:
        raise ValueError("offline CDN archive changed after admission")
    content = _archive_members(archive.content)[row["member"]]
    if hashlib.sha256(content).hexdigest() != row["sha256"]:
        raise ValueError("offline CDN response differs from independently authenticated member")
    return content


def stage_cdn_responses(
    directory: Path, rows: list[dict[str, Any]], source: SnapshotReader, reader: SnapshotReader
) -> tuple[ArtifactSnapshot, list[dict[str, Any]]]:
    """Share only the physical responses. Each observation holds every byte anew."""
    root = reader.root
    if root != source.root or not 0 < len(rows) <= 3000:
        raise ValueError("offline CDN responses need one bounded original root")
    identity = root.stat()
    mapping: dict[str, dict[str, str]] = {}
    members = []
    with hold_confined_directory(
        root, CDN_DIRECTORY, expected_root_identity=(identity.st_dev, identity.st_ino), create=True
    ) as shared:
        for ordinal, row in enumerate(rows):
            content = cdn_member_bytes(row, source)
            name = f"{ordinal:04d}"
            # Never replace a held slot, even with identical bytes. A stale
            # response must fail admission and remain available for inspection.
            try:
                fd = os.open(
                    name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=shared.descriptor
                )
            except FileExistsError:
                pass
            else:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(content)
            member = reader.read((CDN_DIRECTORY / name).as_posix(), max_bytes=8 * 1024 * 1024)
            if member.content != content or member.sha256 != row["sha256"]:
                raise ValueError("shared CDN response differs from the lock-authenticated member")
            members.append(member)
            mapping[row["url"]] = {"path": member.relative, "sha256": member.sha256}
        if not shared.matches_path() or len(mapping) != len(rows) or list(mapping) != sorted(mapping):
            raise ValueError("shared CDN directory or sorted URL roster changed")
        reader.hold_exact_directory(members[0], *members[1:])
    path = directory / "cdn-map.json"
    encoded = json.dumps(mapping, sort_keys=True).encode()
    atomic_write_bytes_confined(root, path, encoded, mode=0o600)
    held = reader.read(path.relative_to(root).as_posix())
    if held.content != encoded:
        raise ValueError("offline CDN URL mapping changed during staging")
    return held, [{"url": url, "consumed": binding} for url, binding in mapping.items()]


def validate_cdn_requests(result: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """Compare every intercepted CDN request, including repeats, with its actual response."""
    if not rows:
        if "fulfilled_cdn" in result:
            raise ValueError("browser has no admitted CDN responses")
        return
    expected = {row["url"]: row["sha256"] for row in rows}
    events = result.get("events")
    if not isinstance(events, list) or len(events) > 20000:
        raise ValueError("browser omitted its bounded request events")
    requested = []
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("browser request event is malformed")
        if event.get("method") != "Fetch.requestPaused":
            continue
        params = event.get("params")
        request = params.get("request") if isinstance(params, dict) else None
        if not isinstance(request, dict) or not isinstance(request.get("url"), str):
            raise ValueError("browser intercepted an unidentified request")
        url = request["url"]
        if url.startswith("https://cdn.jsdelivr.net/"):
            if url not in expected or request.get("method") != "GET":
                raise ValueError("browser requested an unadmitted CDN URL or method")
            requested.append({"url": url, "sha256": expected[url]})
    if not requested or result.get("fulfilled_cdn") != requested:
        raise ValueError("actual browser CDN fulfilment differs from authenticated mapped bytes")


@lru_cache(maxsize=2)
def _archive_members(content: bytes) -> dict[str, bytes]:
    """Decode each admitted immutable archive once, with a bounded memory cache."""
    members: dict[str, bytes] = {}
    total = 0
    with tarfile.open(fileobj=BytesIO(content), mode="r:gz") as archive:
        for member in archive.getmembers():
            if member.isdir():
                continue
            if not member.isfile() or member.size > 8 * 1024 * 1024 or member.name in members:
                raise ValueError("CDN archive has an unsupported member")
            handle = archive.extractfile(member)
            if handle is None:
                raise ValueError("CDN archive omitted a member")
            data = handle.read(8 * 1024 * 1024 + 1)
            total += len(data)
            if total > 96 * 1024 * 1024 or len(members) >= 3000:
                raise ValueError("CDN decoded cache exceeds finite bounds")
            members[member.name] = data
    return members
