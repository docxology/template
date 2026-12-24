"""Validate the two real Mermaid producers and the independent SVG paint.

The enclosing Source/process reader owns the original authenticated streams and
signed exits. These checks never reopen an archived executable, mint a loader
close or treat a virtual mapping as a regular body.
"""

from __future__ import annotations

import hashlib
import math
import re
import stat
from pathlib import PurePosixPath
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_browser_runtime import checked_paint_images, validate_runtime
from infrastructure.reporting.native_format_portable_custody import validate_executable_observation

APPLICATION_FLAG = "--source-chrome-application="


def checked_mermaid_images(images: dict[str, Any], chrome: dict[str, Any]) -> dict[str, Any]:
    """Check the held application as well as each observed file-backed executable."""
    root = PurePosixPath(chrome["root"])
    files = {root / file["path"]: file for file in chrome["files"] if file["kind"] == "file"}
    browser = files[PurePosixPath(chrome["executable"])]
    checked = checked_paint_images(images, chrome, browser["sha256"])
    if "unavailable" in checked:
        return checked
    before = images["before"]
    if set(before) != {"schema_version", "application", "executable", "modules", "roles"}:
        raise ValueError("unexpected fields in the Mermaid paint library inventory")
    for path, module in before["modules"].items():
        selected = PurePosixPath(path)
        if str(selected) != path or set(module) != {"sha256", "bytes"}:
            raise ValueError("Mermaid paint module does not identify a physical body")
        if selected.is_relative_to(root):
            if selected not in files or any(module[key] != files[selected][key] for key in ("sha256", "bytes")):
                raise ValueError("Mermaid mapped application image differs from the held runtime")
        elif not selected.is_relative_to("/usr/lib") and not selected.is_relative_to("/usr/lib64"):
            raise ValueError("Mermaid paint library lies outside the admitted system and application roots")
    return checked


def checked_node_images(reports: tuple[dict[str, Any], dict[str, Any]], chrome: dict[str, Any]) -> dict[str, Any]:
    """Inspect authenticated Node API data. No observation alone supplies exit or EOF."""
    before, after = reports
    browser = after.get("browser_images")
    if not isinstance(browser, dict) or set(browser) != {"pid", "before", "after"}:
        return {"unavailable": "missing supervised Puppeteer browser observations"}
    pid = browser["pid"]
    if type(pid) is not int or pid <= 1 or pid in (after["pid"], after["owner_pid"]):
        raise ValueError("Mermaid Chrome child identity differs from the supervised Node process")
    images = {phase: browser[phase] for phase in ("before", "after")}
    observed = checked_mermaid_images(images, chrome)
    if "unavailable" in observed:
        return observed
    if before["platform"] != "linux" or any(
        before[key] != after[key] for key in ("architecture", "platform", "node_version", "shared_objects")
    ):
        return {"unavailable": "unsupported or changed Node runtime and loaded library roster"}
    libraries = before["shared_objects"]
    if (
        not libraries
        or len(libraries) != len(set(libraries))
        or before["loaded_library_bodies"] != after["loaded_library_bodies"]
    ):
        return {"unavailable": "absent, duplicate or unstable Node library bodies"}
    # /proc reports the kernel's real virtual mapping. The Node diagnostic API
    # may name it but cannot supply a file, so keep that label separate.
    kernel = before.get("kernel_mapping")
    if (
        not isinstance(kernel, dict)
        or kernel != after.get("kernel_mapping")
        or set(kernel) != {"label", "permissions", "device", "inode", "range_sha256"}
        or kernel["label"] != "[vdso]"
        or kernel["permissions"] != "r-xp"
        or kernel["device"] != "00:00"
        or kernel["inode"] != "0"
        or not isinstance(kernel["range_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", kernel["range_sha256"])
    ):
        return {"unavailable": "kernel virtual mapping not witnessed by the same Node process"}
    files = 0
    for body in before["loaded_library_bodies"]:
        if body["path"] == "linux-vdso.so.1":
            continue  # The report parser rejects every claim of a file body at this label.
        if body["status"] != "observed-regular-body" or body["bytes"] <= 0:
            return {"unavailable": "unsupported or empty loaded Node provider"}
        identity = body["identity_before"]
        if not stat.S_ISREG(int(identity["mode"])) or not int(identity["nlink"]) or not int(identity["ino"]):
            raise ValueError("loaded Node provider lacks a physical regular file identity")
        files += 1
    if not files:
        return {"unavailable": "Node reported no regular loaded provider"}
    return observed


def original_streams_complete(process: dict[str, Any]) -> bool:
    """Require the enclosing successful ToolAPI's exact post-reap streams through EOF."""
    if (
        any(type(process.get(key)) is not int or process[key] != 0 for key in ("original_exit_code", "exit_code"))
        or process.get("timed_out") is not False
        or process.get("custody_refused") is not False
        or process.get("diagnostic")
    ):
        return False
    for channel in ("stdout", "stderr"):
        text = process.get(channel)
        raw = process.get("raw_" + channel)
        if not isinstance(text, str) or not isinstance(raw, dict):
            return False
        data = text.encode()
        if (
            type(raw.get("bytes")) is not int
            or raw["bytes"] != len(data)
            or raw.get("sha256") != hashlib.sha256(data).hexdigest()
        ):
            return False
    return True


def production_runtime_snapshot(runtime: dict[str, Any]) -> dict[str, str]:
    """Bind one verified Source122 inventory without copying a full npm tree for every PNG."""
    chrome = runtime["chrome"]
    member = PurePosixPath(chrome["executable"]).relative_to(chrome["root"]).as_posix()
    content = {
        "profile": runtime["schema_version"],
        "package": runtime["package_name"],
        "version": runtime["version"],
        "cli": runtime["cli_member"],
        "source": {key: row["sha256"] for key, row in runtime["source_npm_inputs"].items()},
        "installed": runtime["installation"]["content_digest"],
        "dependencies": runtime["dependency_tree"]["content_digest"],
        "node": runtime["node"],
        "chrome_member": member,
        "chrome_files": chrome["files"],
    }
    return {
        "package": runtime["package_root_label"],
        "node": runtime["node_executable_label"],
        "root": chrome["root"],
        "application": chrome["digest"],
        "content": canonical_digest(content),
    }


def _checked_application(runtime: dict[str, Any], original: dict[str, str], executable: str) -> dict[str, Any]:
    """Check the original Chrome labels against the independently selected reader's files."""
    local = runtime["chrome"]
    member = PurePosixPath(local["executable"]).relative_to(local["root"])
    if (
        set(original) != {"package", "node", "root", "application", "content"}
        or not all(isinstance(value, str) for value in original.values())
        or original["content"] != production_runtime_snapshot(runtime)["content"]
        or not re.fullmatch("[a-f0-9]{64}", original["application"])
        or PurePosixPath(original["package"]).parts[-2:] != ("@mermaid-js", "mermaid-cli")
        or any(
            not PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts
            for path in (original["node"], original["package"], original["root"])
        )
        or str(PurePosixPath(original["root"]) / member) != executable
    ):
        raise ValueError("Mermaid production differs from independent Source npm, Node or Chrome selection")
    chrome = {**local, "root": original["root"], "executable": executable, "digest": original["application"]}
    digest = next(row["sha256"] for row in local["files"] if row["path"] == member.as_posix())
    validate_runtime(chrome, executable, digest)
    return chrome


def checked_production_images(
    command: dict[str, Any],
    tool: dict[str, Any],
    record: dict[str, Any],
    reports: tuple[dict[str, Any], dict[str, Any]],
    *,
    package: str,
    runtime: dict[str, Any],
    version_process: dict[str, Any],
) -> dict[str, Any]:
    """Join independently selected bytes, original ToolAPI streams and actual child identities."""
    original = command.get("runtime_before")
    if original is None or command.get("runtime_after") is None:
        return {"unavailable": "no complete production runtime observations"}
    if not isinstance(original, dict) or original != command["runtime_after"]:
        raise ValueError("Mermaid production runtime changed while writing the PNG")
    if not original_streams_complete(tool) or not original_streams_complete(version_process):
        return {"unavailable": "incomplete original Node exit or stdout/stderr through EOF"}
    chrome = _checked_application(runtime, original, record["browser"])
    node = original["node"]
    digest = runtime["node"]["sha256"]
    if (
        command["command"] != tool["command"]
        or len(tool["command"]) != 5
        or tool["command"][-1] != APPLICATION_FLAG + chrome["digest"]
        or tool["command"][0] != node
        or tool["executable"] != node
        or tool["executable_sha256"] != digest
        or tool["owner_pid"] != command["owner_pid"]
        or tool["input_observations_before"] != tool["input_observations_after"]
        or original["package"] != package
        or version_process["command"] != [runtime["node_executable_label"], "--version"]
        or version_process["executable_sha256"] != digest
        or reports[0]["node_version"] != version_process["stdout"].strip()
    ):
        raise ValueError("Mermaid actual Node process, package, browser or independent version differs")
    for phase in ("before", "after"):
        validate_executable_observation(tool["executable_observation_" + phase], node, digest)
    start, duration, end = (
        tool[key] for key in ("started_at_monotonic", "duration_seconds", "original_deadline_monotonic")
    )
    if (
        not all(type(value) in (float, int) and math.isfinite(value) and value >= 0 for value in (start, duration, end))
        or start + duration > end
        or end > tool["caller_deadline_monotonic"]
    ):
        raise ValueError("Mermaid production exceeded its original phase or enclosing clock")
    after = reports[1]
    observed = checked_node_images(reports, chrome)
    if "unavailable" in observed:
        return observed
    browser = after["browser_images"]
    close = after.get("browser_close")
    if browser["pid"] != record["browser_pid"]:
        raise ValueError("Mermaid production PNG was written by a different browser child")
    if (
        not isinstance(close, dict)
        or close != {"pid": browser["pid"], "code": 0, "signal": None}
        or type(close["pid"]) is not int
        or type(close["code"]) is not int
    ):
        return {"unavailable": "Puppeteer child lacks an original zero exit and closed streams"}
    # Preserve role membership and every loaded body, without comparing
    # process-specific addresses, host paths, inodes or PIDs across runners.
    paint = browser["before"]
    portable = {
        "content": original["content"],
        "version": after["node_version"],
        "platform": after["platform"],
        "architecture": after["architecture"],
        "providers": sorted(
            row["sha256"] for row in after["loaded_library_bodies"] if row["status"] == "observed-regular-body"
        ),
        "roles": {
            role: sorted(paint["modules"][name]["sha256"] for name in paths) for role, paths in paint["roles"].items()
        },
    }
    return {**observed, "runtime_sha256": canonical_digest(portable)}
