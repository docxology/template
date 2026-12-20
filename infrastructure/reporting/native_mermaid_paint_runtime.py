"""Validate the two real Mermaid producers and the independent SVG paint.

The enclosing Source/process reader owns the original authenticated streams and
signed exits. These checks never reopen an archived executable, mint a loader
close or treat a virtual mapping as a regular body.
"""

from __future__ import annotations

import hashlib
import re
import stat
from pathlib import PurePosixPath
from typing import Any

from infrastructure.reporting.native_format_browser_runtime import checked_paint_images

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
