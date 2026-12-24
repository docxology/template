"""Bounded complete installed browser application byte inventory, standard library only."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import time
from pathlib import Path
from typing import Any

RUNTIME_SCHEMA = "template-native-browser-application-runtime-v1"
MAX_FILES = 10000
MAX_BYTES = 2 * 1024 * 1024 * 1024
# Universal macOS Chrome framework binaries already exceed 512 MiB.
# Inventory one streamed member at a time under the same total bundle cap.
MAX_MEMBER_BYTES = 768 * 1024 * 1024


def validate_capture_layout(raw: Any, width: int, height: int) -> None:
    """Require layout and full-page paint to share the same CSS pixel grid."""
    if not isinstance(raw, dict) or set(raw) != {"before", "after"}:
        raise ValueError("browser capture has no complete layout measurements")
    for metrics in raw.values():
        if not isinstance(metrics, dict):
            raise ValueError("browser capture layout measurement is malformed")
        viewport, size = metrics.get("cssLayoutViewport"), metrics.get("cssContentSize")
        expected = {"pageX": 0, "pageY": 0, "clientWidth": width, "clientHeight": 900}
        if (
            not isinstance(viewport, dict)
            or any(
                type(viewport.get(key)) not in (int, float) or viewport[key] != value for key, value in expected.items()
            )
            or not isinstance(size, dict)
            or type(size.get("height")) not in (int, float)
            or not abs(size["height"] - height) <= 1
        ):
            raise ValueError("browser layout does not cover the fixed CSS capture viewport")
    for key in ("cssLayoutViewport", "cssContentSize"):
        if raw["before"][key] != raw["after"][key]:
            raise ValueError("browser layout changed during full-page capture")


def _identity(value: Any) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def _image_digest(path: Path, deadline: float) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if time.monotonic() >= deadline:
                raise TimeoutError("browser code inventory exhausted the paint deadline")
            digest.update(chunk)
    return digest.hexdigest()


def _loaded_images(
    browser_pid: int, processes: list[dict[str, Any]], runtime: dict[str, Any], deadline: float
) -> dict[str, Any]:
    """Inventory file-backed executable code for this CDP session's paint processes."""
    application = Path(runtime["root"])
    browser = Path(runtime["executable"])
    if len(processes) > 128 or [p["id"] for p in processes if p["type"] == "browser"] != [browser_pid]:
        raise ValueError("CDP process roster differs from the owned browser")
    modules: dict[str, dict[str, Any]] = {}
    roles: dict[str, set[str]] = {}
    total = 0
    for process in processes:
        role, pid = process["type"], process["id"]
        if role not in {"browser", "renderer", "GPU"}:
            continue
        if type(pid) is not int or pid <= 1:
            raise ValueError("invalid CDP process identity")
        if time.monotonic() >= deadline:
            raise TimeoutError("browser image inventory exceeded the capture deadline")
        proc = Path("/proc") / str(pid)
        if (proc / "exe").resolve(strict=True) != browser:
            raise ValueError("paint process executable differs from the admitted browser")
        with (proc / "maps").open("rb") as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError("paint process map exceeds its finite bound")
        seen = set()
        for line in raw.decode().splitlines():
            fields = line.split(None, 5)
            if len(fields) != 6 or "x" not in fields[1] or not fields[5].startswith("/"):
                continue
            name = fields[5]
            path = Path(name)
            if not any(path.is_relative_to(root) for root in (application, Path("/usr/lib"), Path("/usr/lib64"))):
                raise ValueError("paint code is outside the admitted application and system libraries")
            device, inode = fields[3], int(fields[4])
            before = path.stat()
            major, minor = (int(part, 16) for part in device.split(":"))
            if (
                before.st_dev != os.makedev(major, minor)
                or before.st_ino != inode
                or not stat.S_ISREG(before.st_mode)
                or path.resolve(strict=True) != path
            ):
                raise ValueError("paint image changed from the actual mapped file")
            if name not in modules:
                total += before.st_size
                if total > MAX_BYTES or len(modules) >= 1024:
                    raise ValueError("paint code inventory exceeds the existing runtime budget")
                digest = _image_digest(path, deadline)
                if _identity(path.stat()) != _identity(before):
                    raise ValueError("paint image changed while reading its bytes")
                modules[name] = {"sha256": digest, "bytes": before.st_size}
            seen.add(name)
        if str(browser) not in seen:
            raise ValueError("paint process lacks the selected executable image")
        roles.setdefault(role, set()).update(seen)
    if not {"browser", "renderer"} <= roles.keys():
        raise ValueError("browser and renderer image inventories are both required")
    return {
        "schema_version": "template-linux-browser-images-v1",
        "application": runtime["digest"],
        "executable": str(browser),
        "modules": modules,
        "roles": {role: sorted(paths) for role, paths in roles.items()},
    }


def observe_paint_images(
    browser_pid: int, processes: list[dict[str, Any]], runtime: dict[str, Any], deadline: float
) -> dict[str, Any]:
    """Preserve unavailable host observations without changing the Chrome sandbox."""
    if sys.platform != "linux":
        return {"unavailable": "loaded image proof needs a supported host"}
    try:
        return _loaded_images(browser_pid, processes, runtime, deadline)
    except TimeoutError:
        raise
    except (OSError, UnicodeError, ValueError) as exc:
        return {"unavailable": f"{type(exc).__name__}: {exc.strerror if isinstance(exc, OSError) else str(exc)}"}


def checked_paint_images(pair: Any, runtime: dict[str, Any], browser_sha256: str) -> dict[str, Any]:
    """Reduce two authenticated inventories to a portable, process-independent witness."""
    if not isinstance(pair, dict) or pair.keys() != {"before", "after"}:
        raise ValueError("paint runtime requires both observations")
    before = pair["before"]
    if not isinstance(before, dict) or not isinstance(pair["after"], dict):
        raise ValueError("malformed browser image observation")
    for row in pair.values():
        if set(row) == {"unavailable"} and isinstance(row["unavailable"], str) and row["unavailable"]:
            return {"unavailable": row["unavailable"]}
    if before != pair["after"]:
        return {"unavailable": "mapped browser code changed during capture"}
    modules, roles = before["modules"], before["roles"]
    executable = runtime["executable"]
    if (
        before.get("schema_version") != "template-linux-browser-images-v1"
        or before.get("application") != runtime["digest"]
        or before.get("executable") != executable
        or not isinstance(modules, dict)
        or not 0 < len(modules) <= 1024
        or not isinstance(roles, dict)
        or not {"browser", "renderer"} <= roles.keys() <= {"browser", "renderer", "GPU"}
        or any(
            not isinstance(paths, list) or executable not in paths or paths != sorted(set(paths))
            for paths in roles.values()
        )
        or set(modules) != {name for paths in roles.values() for name in paths}
        or modules[executable]["sha256"] != browser_sha256
    ):
        raise ValueError("paint runtime does not belong to the selected browser and its renderers")
    total = 0
    for name, module in modules.items():
        if (
            not Path(name).is_absolute()
            or ".." in Path(name).parts
            or type(module.get("bytes")) is not int
            or not 0 < module["bytes"] <= MAX_BYTES
            or not isinstance(module.get("sha256"), str)
            or len(module["sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in module["sha256"])
        ):
            raise ValueError("browser module has no bounded physical identity")
        total += module["bytes"]
    if total > MAX_BYTES:
        raise ValueError("browser image inventory exceeds its aggregate byte limit")
    return {
        "application": before["application"],
        "browser": browser_sha256,
        "image_digest": hashlib.sha256(json.dumps(before, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
    }


def observe_runtime(executable: Path, *, deadline: float) -> dict[str, Any]:
    """Hash actual renderer/framework/resource bytes before and after execution."""
    root = next((path for path in executable.parents if path.name.endswith(".app")), None)
    if root is None:
        candidate = executable.resolve().parent
        if not (candidate / "resources.pak").is_file():
            raise ValueError("complete browser runtime requires a dedicated app/resource bundle")
        root = candidate
    root = root.resolve(strict=True)
    rows: list[dict[str, Any]] = []
    total = 0
    for path in sorted(root.rglob("*")):
        if time.monotonic() >= deadline:
            raise TimeoutError("browser runtime inventory exhausted original deadline")
        if len(rows) >= MAX_FILES:
            raise ValueError("browser application file count exceeds finite bound")
        relative = path.relative_to(root).as_posix()
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode):
            target = path.resolve(strict=True)
            if not target.is_relative_to(root):
                raise ValueError("browser application alias escapes its declared bundle")
            rows.append({"path": relative, "kind": "alias", "target": target.relative_to(root).as_posix()})
        elif stat.S_ISREG(before.st_mode):
            total += before.st_size
            if before.st_size > MAX_MEMBER_BYTES or total > MAX_BYTES:
                raise ValueError("browser application bytes exceed finite bound")
            digest = _image_digest(path, deadline)
            if _identity(before) != _identity(path.lstat()):
                raise ValueError("browser application bytes changed during inventory")
            rows.append({"path": relative, "kind": "file", "bytes": before.st_size, "sha256": digest})
        elif not stat.S_ISDIR(before.st_mode):
            raise ValueError("browser application contains unsupported filesystem node")
    actual = executable.resolve(strict=True)
    if not actual.is_relative_to(root):
        raise ValueError("browser executable escapes its runtime bundle")
    payload = {
        "schema_version": RUNTIME_SCHEMA,
        "root": str(root),
        "executable": str(actual),
        "files": rows,
        "bytes": total,
    }
    payload["digest"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return payload


def validate_runtime(raw: dict[str, Any], executable: str, digest: str) -> None:
    """Validate portable original runtime identities without producer path reads."""
    import re

    if raw.get("schema_version") != RUNTIME_SCHEMA or raw.get("executable") != executable:
        raise ValueError("browser runtime executable/schema differs")
    root = Path(raw["root"])
    if not root.is_absolute() or not Path(executable).is_relative_to(root):
        raise ValueError("browser runtime original labels are not confined")
    rows = raw.get("files")
    if not isinstance(rows, list) or not rows or len(rows) > MAX_FILES:
        raise ValueError("browser runtime original inventory is absent/unbounded")
    names = set()
    total = 0
    binaries = {}
    for row in rows:
        path = Path(row["path"])
        if path.is_absolute() or ".." in path.parts or not path.parts or path.as_posix() in names:
            raise ValueError("browser runtime original member escapes/duplicates")
        names.add(path.as_posix())
        if row["kind"] == "file":
            if (
                set(row) != {"path", "kind", "bytes", "sha256"}
                or type(row["bytes"]) is not int
                or not 0 <= row["bytes"] <= MAX_MEMBER_BYTES
                or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            ):
                raise ValueError("browser runtime original file identity is invalid")
            binaries[row["path"]] = row["sha256"]
            total += row["bytes"]
        elif row["kind"] == "alias":
            target = Path(row["target"])
            if set(row) != {"path", "kind", "target"} or target.is_absolute() or ".." in target.parts:
                raise ValueError("browser runtime original alias escapes")
        else:
            raise ValueError("browser runtime original member kind is invalid")
    if (
        total > MAX_BYTES
        or total != raw["bytes"]
        or binaries.get(Path(executable).relative_to(root).as_posix()) != digest
    ):
        raise ValueError("browser runtime original executable/byte inventory differs")
    payload = {key: value for key, value in raw.items() if key != "digest"}
    if (
        raw.get("digest")
        != hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    ):
        raise ValueError("browser runtime original inventory digest differs")
