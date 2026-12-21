"""Check real Calibre, Qt and dpkg-query together on the packaged Linux runner."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any
from uuid import uuid4

import pytest

from infrastructure.project.native_linux_calibre_custody import (
    observe_linux_calibre_packages,
    validate_linux_calibre_packages,
)
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record
from infrastructure.reporting.native_format_acceptance_contracts import native_environment
from infrastructure.reporting.native_linux_calibre_runtime import (
    DISCOVERY,
    PACKAGE_FORMAT,
    _checked_tool,
    _layout,
    _owner,
    _ownership,
    _package,
    _package_tool_bytes,
    _packages,
    _plugin,
    _plugin_command,
    _plugin_owners,
    _selected_packages,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def test_packaged_calibre_discovery(tmp_path: Path) -> None:
    """Compare batched receipts to direct single-package queries and actual held files."""
    directory = tmp_path / "output/readiness/calibre"
    directory.mkdir(parents=True)
    deadline = time.monotonic() + 210
    env = native_environment(tmp_path, Path(sys.executable), directory)
    env.update(
        QT_QPA_PLATFORM="offscreen",
        CALIBRE_CONFIG_DIRECTORY=str(directory / "profile"),
        CALIBRE_CACHE_DIRECTORY=str(directory / "cache"),
    )
    run_id = uuid4().hex
    reader = SnapshotReader(tmp_path)
    records: list[dict[str, Any]] = []

    def run(name: str, args: list[str], purpose: str) -> dict[str, Any]:
        result = native_tool_record(
            tmp_path, directory, name, args, env=env, deadline=deadline, run_id=run_id, purpose=purpose
        )
        record = reader.read(result["artifact"]["path"]).json_object()
        assert record["owner_pid"] == os.getpid() and record["exit_code"] == 0, record["stderr"][-1000:]
        _checked_tool(record, name, args, purpose, run_id)
        records.append(record)
        return record

    nominations = {}
    for name in ("ebook-convert", "calibre-debug", "dpkg-query"):
        executable = shutil.which(name, path=env["PATH"])
        assert executable, name
        nominations[name] = executable

    def query(*args: str) -> str:
        return subprocess.run(
            [nominations["dpkg-query"], *args],
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=min(15, deadline - time.monotonic()),
        ).stdout

    layout = _layout(run("calibre-debug", ["-c", DISCOVERY], "linux-calibre-embedded-layout")["stdout"])
    roles = {
        "launcher": str(Path(nominations["ebook-convert"]).resolve(strict=True)),
        "debug_launcher": str(Path(nominations["calibre-debug"]).resolve(strict=True)),
        "package_query": str(Path(nominations["dpkg-query"]).resolve(strict=True)),
        **{key: layout[key] for key in ("interpreter", "calibre_module", "qt_module")},
    }
    prefix = layout["qt_plugins"]
    packages = _selected_packages(roles, nominations, prefix, run)
    assert [row["tool"] for row in records] == ["calibre-debug", "dpkg-query", "dpkg-query"]
    labels = sorted({*roles.values(), *nominations.values()})
    owners = {_owner(query("--search", label), label) for label in labels}
    owners.update(_plugin_owners(query("--search", prefix + "/*"), prefix))
    assert packages == [
        _package(query("--show", "--showformat=" + PACKAGE_FORMAT, name), query("--listfiles", name), name)
        for name in sorted(owners)
    ]
    search, inventory = records[1]["stdout"], records[2]["stdout"]
    ownership = _ownership(search, labels, prefix)
    with pytest.raises(ValueError):
        _ownership(search.partition("\n")[2], labels, prefix)
    for invalid in (
        inventory.rsplit("END\t", 1)[0],
        inventory + inventory,
        inventory.replace("install ok installed", "deinstall ok config-files", 1),
        inventory.replace(" " + roles["launcher"] + "\n", "", 1),
    ):
        with pytest.raises(ValueError):
            _packages(invalid, ownership, prefix)

    command, candidates = _plugin_command(packages, layout)
    selected = _plugin(run("calibre-debug", ["-c", command], "linux-calibre-qt-platform")["stdout"], candidates)
    roles["platform_plugin"] = selected
    runtime = observe_linux_calibre_packages(packages, roles, deadline=deadline)
    assert _layout(run("calibre-debug", ["-c", DISCOVERY], "linux-calibre-bound-layout")["stdout"]) == layout
    repeated = run("calibre-debug", ["-c", command], "linux-calibre-bound-platform")
    assert _plugin(repeated["stdout"], candidates) == selected
    validate_linux_calibre_packages(runtime, observe_linux_calibre_packages(packages, roles, deadline=deadline))
    _package_tool_bytes(runtime, records)
    assert reader.unchanged()
