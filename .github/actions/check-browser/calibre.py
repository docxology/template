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
    QT_LOGGING,
    observe_linux_calibre_packages,
    validate_linux_calibre_packages,
)
from infrastructure.reporting.native_epub_observer import (
    EPUB_CONTROL_CODES,
    epub_control_bytes,
    inspect_epub,
    inspect_epub_reader_layout,
    inspect_epub_spine,
)
from infrastructure.reporting.native_epub_replay import (
    _original_epub_events,
    _require_epub_tool_paths,
    replay_epub_conversion,
    replay_original_office_epub,
)
from infrastructure.reporting.native_format_acceptance_checks import (
    audit_pdf_raster,
    native_tool_record,
    parse_native_bytes,
)
from infrastructure.reporting.native_format_acceptance_contracts import native_environment
from infrastructure.reporting.native_linux_calibre_runtime import (
    ALIAS_LAYERS,
    DISCOVERY,
    PACKAGE_FORMAT,
    _checked_tool,
    _installed_alias,
    _layout,
    _owner,
    _ownership,
    _package,
    _package_closure,
    _package_tool_bytes,
    _packages,
    _plugin,
    _plugin_command,
    _plugin_owners,
    _selected_packages,
    require_linux_calibre_plugin_trace,
)
from infrastructure.reporting.native_tool_replay import check_tool_batch
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _environment(tmp_path: Path, directory: Path) -> dict[str, str]:
    env = native_environment(tmp_path, Path(sys.executable), directory)
    env.update(
        QT_QPA_PLATFORM="offscreen",
        CALIBRE_CONFIG_DIRECTORY=str(directory / "profile"),
        CALIBRE_CACHE_DIRECTORY=str(directory / "cache"),
        QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu",
        QT_DEBUG_PLUGINS="1",
        QT_LOGGING_RULES=QT_LOGGING,
    )
    for key in (
        "QTWEBENGINE_DISABLE_SANDBOX",
        "QT_PLUGIN_PATH",
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        "CALIBRE_DEVELOP_FROM",
        "CALIBRE_PYTHON_PATH",
    ):
        env.pop(key, None)
    return env


def test_packaged_calibre_discovery(tmp_path: Path) -> None:
    """Compare batched receipts to direct single-package queries and actual held files."""
    directory = tmp_path / "output/readiness/calibre"
    directory.mkdir(parents=True)
    deadline = time.monotonic() + 210
    env = _environment(tmp_path, directory)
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
        _require_epub_tool_paths(directory.relative_to(tmp_path).as_posix(), result["artifact"], record)
        with pytest.raises(ValueError, match="another conversion or discovery phase"):
            _require_epub_tool_paths("output/readiness/calibre-after", result["artifact"], record)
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
    packages = _selected_packages(roles, nominations, prefix, layout["calibre_plugin"], run)
    assert [row["tool"] for row in records] == ["calibre-debug", "dpkg-query", "dpkg-query"]
    labels = sorted({layout["calibre_plugin"], *roles.values(), *nominations.values()})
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

    expanded = _package_closure(packages, prefix, run, _installed_alias)
    members = {Path(item) for package in packages for item in package["members"]}
    for _ in range(ALIAS_LAYERS):
        missing = {str(p.resolve(strict=True)) for p in members if p.is_symlink() and p.resolve() not in members}
        if not missing:
            break
        additional = {_owner(query("--search", label), label) for label in sorted(missing)}
        assert not additional & owners
        owners.update(additional)
        for owner in sorted(additional):
            members.update(Path(path) for path in query("--listfiles", owner).splitlines())
    assert expanded == [
        _package(query("--show", "--showformat=" + PACKAGE_FORMAT, name), query("--listfiles", name), name)
        for name in sorted(owners)
    ]
    assert len({item["purpose"] for item in records}) == len(records)
    print("Verified package owners", len(owners), "members", len(members), "queries", len(records) - 1)
    command, candidates = _plugin_command(expanded, layout)
    selected = _plugin(run("calibre-debug", ["-c", command], "linux-calibre-qt-platform")["stdout"], candidates)
    assert selected == layout["calibre_plugin"]
    roles["platform_plugin"] = selected
    runtime = observe_linux_calibre_packages(expanded, roles, deadline=deadline)
    source, target = directory / "input.epub", directory / "reader.pdf"
    source.write_bytes(epub_control_bytes("baseline")[0])
    converted = run("ebook-convert", [str(source), str(target), "--disable-font-rescaling"], "epub-reader-conversion")
    assert target.read_bytes().startswith(b"%PDF")
    require_linux_calibre_plugin_trace(runtime, converted["stderr"])
    with pytest.raises(ValueError, match="trace"):
        require_linux_calibre_plugin_trace(runtime, converted["stderr"].replace(selected, "/different.so"))

    assert _layout(run("calibre-debug", ["-c", DISCOVERY], "linux-calibre-bound-layout")["stdout"]) == layout
    repeated = run("calibre-debug", ["-c", command], "linux-calibre-bound-platform")
    assert _plugin(repeated["stdout"], candidates) == selected
    validate_linux_calibre_packages(runtime, observe_linux_calibre_packages(expanded, roles, deadline=deadline))
    _package_tool_bytes(runtime, [item for item in records if item["tool"] != "ebook-convert"])
    assert reader.unchanged()


@pytest.mark.parametrize("name", tuple(EPUB_CONTROL_CODES))
def test_packaged_epub_layout(tmp_path: Path, name: str) -> None:
    """Exercise the renderer and all valid mutants even on discovery failure."""
    directory = tmp_path / "output/readiness/epub"
    directory.mkdir(parents=True)
    env = _environment(tmp_path, directory)
    deadline = time.monotonic() + 210
    run_id = uuid4().hex
    reader = SnapshotReader(tmp_path)
    content, chapters = epub_control_bytes(name)
    source, target = directory / "input.epub", directory / "reader.pdf"
    source.write_bytes(content)
    result = native_tool_record(
        tmp_path,
        directory,
        "ebook-convert",
        [str(source), str(target), "--disable-font-rescaling"],
        env=env,
        deadline=deadline,
        run_id=run_id,
        purpose="epub-reader-conversion",
    )
    tool = reader.read(result["artifact"]["path"]).json_object()
    assert tool["exit_code"] == tool["original_exit_code"] == 0, tool["stderr"][-1200:]
    if name == "baseline":
        print("Qt platform loading evidence", [s[:230] for s in tool["stderr"].splitlines() if "headless" in s][:4])
    pdf = reader.read(target.relative_to(tmp_path).as_posix())
    raster = audit_pdf_raster(
        tmp_path,
        directory,
        pdf,
        parse_native_bytes("pdf", pdf.content),
        env=env,
        deadline=deadline,
        run_id=run_id,
        ordinal=0,
    )
    pixels = tuple(reader.read(row["path"]).content for row in raster["rasters"])
    spine = inspect_epub_spine(content, chapters)
    layout = inspect_epub_reader_layout(pdf.content, pixels, chapters, deadline=deadline)
    expected = EPUB_CONTROL_CODES[name]
    codes = {item["code"] for item in spine["findings"] + layout["findings"]}
    assert not spine["blockers"] and not layout["blockers"]
    assert expected in codes if expected else not codes, (name, codes)
    assert reader.unchanged()


def test_packaged_conversion_receipts(tmp_path: Path) -> None:
    """Replay real Linux commands in order, without claiming signed child authority."""
    directory = tmp_path / "output/readiness/epub-batch"
    directory.mkdir(parents=True)
    leaf = directory.relative_to(tmp_path).as_posix()
    source = directory / "fixture.epub"
    source.write_bytes(epub_control_bytes("baseline")[0])
    reader = SnapshotReader(tmp_path)
    artifact = reader.read(f"{leaf}/fixture.epub")
    deadline = time.monotonic() + 210
    owner = uuid4().hex
    raw = inspect_epub(
        tmp_path,
        directory,
        artifact,
        env=_environment(tmp_path, directory),
        run_id=owner,
        deadline=deadline,
        epubcheck_jar=Path(os.environ["TEMPLATE_NATIVE_EPUBCHECK"]),
        java_executable=Path(os.environ["JAVA_HOME"], "bin/java").resolve(strict=True),
    )
    assert raw["schema_version"] == "template-native-epub-reader-v3"
    events = _original_epub_events(raw, leaf, reader)
    check_tool_batch(events)
    expected = iter(events)

    def check_local_command(binding: dict[str, Any], tool: dict[str, Any]) -> None:
        assert next(expected) == (binding, tool)
        assert tool["owner_pid"] == os.getpid() and tool["run_id"] == owner
        for key in ("native_process_artifact", "raw_stdout", "raw_stderr"):
            retained = tool[key]
            assert reader.read(retained["path"]).sha256 == retained["sha256"]

    replay_epub_conversion(
        raw,
        artifact.content,
        read_artifact=lambda binding: reader.read(binding["path"]).content,
        authenticate_tool=check_local_command,
        producer_path=lambda path: str(tmp_path / path),
        run_id=owner,
    )
    assert next(expected, None) is None
    with pytest.raises(ValueError, match="owner missing"):
        replay_original_office_epub(directory, artifact, raw, reader, run_id=owner, custody={}, deadline=deadline)
    with pytest.raises(ValueError, match="repeats"):
        check_tool_batch((*events, events[0]))
    with pytest.raises(ValueError, match="all actual"):
        _original_epub_events({**raw, "tool_artifacts": raw["tool_artifacts"][:-1]}, leaf, reader)
    phases = raw["linux_calibre_selection"]
    swapped = {"before": phases["after"], "after": phases["before"]}
    with pytest.raises(ValueError, match="another conversion or discovery phase"):
        _original_epub_events({**raw, "linux_calibre_selection": swapped}, leaf, reader)
    assert reader.unchanged()
