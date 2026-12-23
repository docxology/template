"""Bounded Debian LibreOffice program, filter and configuration observations.

Only Office directories are enumerated. A link to a system library selects
that file, never its siblings. The real ToolAPI owns execution evidence.
Replay checks the retained inventory without reopening producer paths.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.project.native_reader_runtime_custody import (
    MAX_BYTES,
    MAX_FILE,
    MAX_FILES,
    _digest,
    _directory,
    _metadata,
)
from infrastructure.project.public_reference_git import remaining

if TYPE_CHECKING:
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SCHEMA = "template-native-linux-office-runtime-v1"
POLICY = "debian-libreoffice-program-registry-v1"
_INSTALL = Path("/usr/lib/libreoffice")
_PROGRAM = _INSTALL / "program"
_SHARE = _INSTALL / "share"
_REGISTRY = _SHARE / ".registry"
_CONFIG = Path("/etc/libreoffice")
_NOMINATION = Path("/usr/bin/soffice")
LAUNCHER = _PROGRAM / "soffice"
_ROOTS = (
    _NOMINATION,
    _PROGRAM,
    _SHARE,
    _CONFIG / "registry",
    _CONFIG / "soffice.sh",
    _CONFIG / "sofficerc",
)
_ROLES = {
    "launcher": LAUNCHER,
    "program": _PROGRAM / "soffice.bin",
    "bootstrap": _PROGRAM / "oosplash",
    "services": _PROGRAM / "services/services.rdb",
    "core": _PROGRAM / "libmergedlo.so",
    "writer": _PROGRAM / "libswlo.so",
    "impress": _PROGRAM / "libslideshowlo.so",
    "registry": _REGISTRY / "main.xcd",
    "writer_pdf_Export": _REGISTRY / "writer.xcd",
    "impress_pdf_Export": _REGISTRY / "impress.xcd",
    "settings": _CONFIG / "soffice.sh",
    "configuration": _CONFIG / "sofficerc",
}


class LinuxOfficeUnavailable(ValueError):
    """The selected launcher or a required component is missing from this installation."""


def _office_tree(path: Path) -> bool:
    return any(path.is_relative_to(root) for root in (_INSTALL, _CONFIG, Path("/usr/share/libreoffice")))


def _target(path: Path, label: object) -> Path:
    """Admit canonical direct links. Only initial parent steps may move upwards."""
    if not isinstance(label, str) or not label or "\0" in label:
        raise ValueError("LibreOffice alias label malformed")
    target = Path(label)
    parts = list(target.parts)
    if not target.is_absolute():
        base = path.parent
        while parts and parts[0] == "..":
            if base == Path("/"):
                raise ValueError("LibreOffice alias outside filesystem")
            base = base.parent
            parts.pop(0)
        target = base.joinpath(*parts)
    if ".." in target.parts:
        raise ValueError("LibreOffice alias has an ambiguous parent step")
    if not (
        _office_tree(target)
        # Ubuntu ships exactly these two registry samples as links to its
        # package documentation. Hold and hash each file, never the doc tree.
        or (
            path.parent == _CONFIG / "registry"
            and path.name in {"oo-ad-ldap.xcd.sample", "oo-ldap.xcd.sample"}
            and target == Path("/usr/share/doc/libreoffice-common/examples") / path.name
        )
        or target in {_NOMINATION, Path("/usr/bin/libreoffice")}
        or (target.is_relative_to("/usr/lib") and re.fullmatch(r"lib[^/]+\.so(?:\.[\w.-]+)?", target.name))
        or (target.is_relative_to("/usr/share/java") and target.suffix == ".jar")
    ):
        raise ValueError(f"LibreOffice alias outside admitted targets: {path} -> {target}")
    return target


def _names(path: Path, fd: int, deadline: float) -> list[str]:
    names: list[str] = []
    with os.scandir(fd) as entries:
        for entry in entries:
            remaining(deadline)
            if len(names) >= MAX_FILES:
                raise ValueError("LibreOffice directory exceeds the reader count bound")
            names.append(entry.name)
    # Debian keeps the packaged registry under .registry. Some installations
    # additionally link share/registry to their active configuration.
    if path == _SHARE:
        return sorted({".registry", "registry"}.intersection(names))
    return sorted(names)


def _file_hash(fd: int, size: int, deadline: float) -> str:
    digest = hashlib.sha256()
    count = 0
    while block := os.read(fd, 1024 * 1024):
        remaining(deadline)
        count += len(block)
        if count > size:
            raise ValueError("LibreOffice file grew during held read")
        digest.update(block)
    if count != size:
        raise ValueError("LibreOffice file shortened during held read")
    return digest.hexdigest()


def _observe_installation(root: Path, *, deadline: float) -> dict[str, Any]:
    """Census the fixed installation in a filesystem image under held descriptors."""
    remaining(deadline)
    records: dict[Path, dict[str, Any]] = {}
    total = 0

    def visit(path: Path, depth: int, directory: int | None = None) -> None:
        nonlocal total
        remaining(deadline)
        if path in records:
            return
        if len(records) >= MAX_FILES or depth > 64:
            raise ValueError("LibreOffice installation exceeds the reader traversal bound")
        parent = _directory((root / path.relative_to("/")).parent) if directory is None else directory
        try:
            facts = _metadata(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
            row: dict[str, Any] = {"path": str(path), "metadata": facts}
            records[path] = row
            mode = facts["mode"]
            if stat.S_ISLNK(mode):
                label = os.readlink(path.name, dir_fd=parent)
                target = _target(path, label)
                row.update(kind="alias", label=label, target=str(target))
                visit(target, depth + 1)
            elif stat.S_ISREG(mode) or (stat.S_ISDIR(mode) and _office_tree(path)):
                flags = os.O_RDONLY | os.O_NOFOLLOW | (os.O_DIRECTORY if stat.S_ISDIR(mode) else os.O_NONBLOCK)
                fd = os.open(path.name, flags, dir_fd=parent)
                try:
                    if facts != _metadata(os.fstat(fd)):
                        raise ValueError("LibreOffice member changed before held read")
                    if stat.S_ISDIR(mode):
                        names = _names(path, fd, deadline)
                        row.update(kind="directory", children=names)
                        for name in names:
                            visit(path / name, depth + 1, fd)
                        if names != _names(path, fd, deadline):
                            raise ValueError("LibreOffice directory changed during observation")
                    else:
                        total += facts["size"]
                        if total > MAX_BYTES or facts["size"] > MAX_FILE:
                            raise ValueError("LibreOffice installation exceeds the reader byte bound")
                        row.update(kind="file", sha256=_file_hash(fd, facts["size"], deadline))
                    if facts != _metadata(os.fstat(fd)):
                        raise ValueError("LibreOffice member changed during held read")
                finally:
                    os.close(fd)
            else:
                raise ValueError("LibreOffice installation contains an unsupported node")
            if facts != _metadata(os.stat(path.name, dir_fd=parent, follow_symlinks=False)):
                raise ValueError("LibreOffice member changed during observation")
        finally:
            if directory is None:
                os.close(parent)

    for selection in _ROOTS:
        visit(selection, 0)
    raw: dict[str, Any] = {
        "schema_version": SCHEMA,
        "policy": POLICY,
        "executable": str(LAUNCHER),
        "roles": {role: str(path) for role, path in _ROLES.items()},
        "files": [records[path] for path in sorted(records, key=str)],
        "bytes": total,
    }
    raw["digest"] = _digest(raw)
    validate_linux_office_runtime(raw, raw, executable_sha256=records.get(LAUNCHER, {}).get("sha256", ""))
    remaining(deadline)
    return raw


def observe_linux_office_runtime(executable: Path, *, deadline: float) -> dict[str, Any]:
    """Require the actual Debian launcher before observing the installed runtime."""
    remaining(deadline)
    if executable.resolve(strict=True) != LAUNCHER:
        raise LinuxOfficeUnavailable(f"Linux LibreOffice requires the installed launcher {LAUNCHER}")
    return _observe_installation(Path("/"), deadline=deadline)


def _resolve(index: dict[Path, dict[str, Any]], path: Path) -> Path:
    for _ in range(40):
        row = index.get(path)
        if row is None:
            raise LinuxOfficeUnavailable(f"LibreOffice installation omitted {path}")
        if row["kind"] != "alias":
            return path
        path = Path(row["target"])
    raise ValueError("LibreOffice alias cycle or excessive indirection")


def validate_linux_office_runtime(before: dict[str, Any], after: dict[str, Any], *, executable_sha256: str) -> None:
    """Verify complete directory membership and exact sparse links from retained DATA."""
    if before != after:
        raise ValueError("LibreOffice installation changed between observations")
    if (
        set(before) != {"schema_version", "policy", "executable", "roles", "files", "bytes", "digest"}
        or before["schema_version"] != SCHEMA
        or before["policy"] != POLICY
        or before["executable"] != str(LAUNCHER)
        or before["roles"] != {role: str(path) for role, path in _ROLES.items()}
        or before["digest"] != _digest({k: v for k, v in before.items() if k != "digest"})
    ):
        raise ValueError("LibreOffice runtime schema, roles or digest differ")
    rows = before["files"]
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_FILES:
        raise ValueError("LibreOffice inventory absent or unbounded")
    index: dict[Path, dict[str, Any]] = {}
    total = 0
    children = 0
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str):
            raise ValueError("LibreOffice member label malformed")
        path = Path(row["path"])
        facts = row.get("metadata")
        if (
            not isinstance(facts, dict)
            or set(facts) != {"dev", "ino", "mode", "size", "mtime_ns", "ctime_ns"}
            or any(type(v) is not int or v < 0 for v in facts.values())
        ):
            raise ValueError("LibreOffice member metadata malformed")
        fields = {"path", "kind", "metadata"}
        mode = facts["mode"]
        if row.get("kind") == "file" and stat.S_ISREG(mode):
            fields.add("sha256")
            sha = row.get("sha256")
            if facts["size"] > MAX_FILE or not isinstance(sha, str) or re.fullmatch(r"[0-9a-f]{64}", sha) is None:
                raise ValueError("LibreOffice member lacks bounded regular file bytes")
            total += facts["size"]
        elif row.get("kind") == "directory" and stat.S_ISDIR(mode) and _office_tree(path):
            fields.add("children")
            names = row.get("children")
            if (
                not isinstance(names, list)
                or len(names) > MAX_FILES
                or any(not isinstance(n, str) or n in {"", ".", ".."} or "/" in n or "\0" in n for n in names)
                or names != sorted(set(names))
                or (path == _SHARE and names not in ([".registry"], [".registry", "registry"]))
            ):
                raise ValueError("LibreOffice directory roster differs")
            children += len(names)
            if children > len(rows):
                raise ValueError("LibreOffice directory membership exceeds the retained roster")
        elif row.get("kind") == "alias" and stat.S_ISLNK(mode):
            fields.update({"label", "target"})
            if row.get("target") != str(_target(path, row.get("label"))):
                raise ValueError("LibreOffice alias label and target differ")
        else:
            raise ValueError("LibreOffice member kind or selection differs")
        if set(row) != fields:
            raise ValueError("LibreOffice member fieldset differs")
        index[path] = row
    if [r["path"] for r in rows] != sorted(map(str, index)) or type(before["bytes"]) is not int:
        raise ValueError("LibreOffice member order, uniqueness or byte count malformed")
    if total > MAX_BYTES or total != before["bytes"]:
        raise ValueError("LibreOffice inventory byte count differs")
    pending = list(_ROOTS)
    seen: set[Path] = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        member = index.get(path)
        if member is None:
            raise ValueError(f"LibreOffice inventory omitted {path}")
        if member["kind"] == "alias":
            _resolve(index, path)
            pending.append(Path(member["target"]))
        elif member["kind"] == "directory":
            pending.extend(path / name for name in member["children"])
    if seen != index.keys():
        raise ValueError("LibreOffice inventory includes unrelated members")
    for path in (_PROGRAM, _SHARE, _REGISTRY, _CONFIG / "registry"):
        if index[_resolve(index, path)]["kind"] != "directory":
            raise ValueError(f"LibreOffice installation lacks the directory {path}")
    for role, path in _ROLES.items():
        member = index[_resolve(index, path)]
        if member["kind"] != "file" or (role != "settings" and not member["metadata"]["size"]):
            raise ValueError(f"LibreOffice {role} lacks actual regular bytes")
        if role in {"launcher", "program", "bootstrap"} and not member["metadata"]["mode"] & 0o111:
            raise ValueError(f"LibreOffice {role} is not executable")
    if _resolve(index, _NOMINATION) != LAUNCHER or index[LAUNCHER].get("sha256") != executable_sha256:
        raise ValueError("LibreOffice launcher differs from the original executable")


def replay_linux_office_runtime(
    before: dict[str, str],
    after: dict[str, str],
    *,
    reader: SnapshotReader,
    run_id: str,
    executable: str,
    executable_sha256: str,
) -> None:
    """Bind the retained Linux observations to the original run and both tool receipts."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    if re.fullmatch(r"[0-9a-f]{32}", run_id) is None or executable != str(LAUNCHER):
        raise ValueError("LibreOffice original run or launcher differs")
    observations = []
    for binding in (before, after):
        raw = _file(binding, reader).json_object()
        if binding["path"] != f"output/readiness/native-reader-runtimes/{run_id}/{raw.get('digest')}.json":
            raise ValueError("LibreOffice manifest belongs to another run or digest")
        observations.append(raw)
    validate_linux_office_runtime(observations[0], observations[1], executable_sha256=executable_sha256)
