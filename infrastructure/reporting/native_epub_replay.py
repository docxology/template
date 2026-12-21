"""Portable replay of retained EPUB validator and reader execution custody."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from collections.abc import Callable
from functools import partial
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from infrastructure.project.native_linux_calibre_custody import POLICY as LINUX_CALIBRE_POLICY, QT_LOGGING
from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes
from infrastructure.reporting.native_format_acceptance_contracts import TOOL_FIELDS, TOOL_SCHEMA
from infrastructure.reporting.native_format_portable_custody import validate_executable_observation

if TYPE_CHECKING:
    from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

_PHASES = ("before", "after")
_PURPOSES = (
    "java-runtime-version",
    "epubcheck-version",
    "epubcheck-validation",
    "epub-reader-version",
    "epub-reader-conversion",
)


def _require_epub_tool_paths(directory: str, binding: dict[str, Any], tool: dict[str, Any]) -> None:
    """Tie a real command and both streams to one conversion and discovery phase."""
    stem = f"{directory}/{tool['purpose']}"
    if (
        binding.get("path") != stem + ".json"
        or tool["native_process_artifact"]["path"] != stem + ".native-process.json"
        or tool["raw_stdout"]["path"] != stem + ".stdout.bin"
        or tool["raw_stderr"]["path"] != stem + ".stderr.bin"
    ):
        raise ValueError("EPUB tool belongs to another conversion or discovery phase")


def _calibre_selections(raw: dict[str, Any]) -> dict[str, Any]:
    selections = raw["linux_calibre_selection"]
    if not isinstance(selections, dict) or set(selections) != set(_PHASES):
        raise ValueError("Linux Calibre requires both actual package/embedded Qt selections")
    return selections


def _original_epub_events(
    raw: dict[str, Any], directory: str, reader: SnapshotReader
) -> tuple[tuple[dict[str, Any], dict[str, Any]], ...]:
    """Read only this conversion's commands in portable replay order."""
    primary = raw["tool_artifacts"]
    if not isinstance(primary, list) or len(primary) != len(_PURPOSES):
        raise ValueError("portable EPUB requires all actual version/validation/reader commands")
    groups = [(directory, primary)]
    if raw["schema_version"] == "template-native-epub-reader-v3":
        from infrastructure.reporting.native_linux_calibre_runtime import calibre_discovery_tools

        selections = _calibre_selections(raw)
        for phase in _PHASES:
            groups.append((f"{directory}/calibre-{phase}", calibre_discovery_tools(selections[phase])))
    elif raw["schema_version"] != "template-native-epub-reader-v2" or "linux_calibre_selection" in raw:
        raise ValueError("unexpected original EPUB conversion schema or selection")
    return _read_epub_commands(groups, reader)


def _read_epub_commands(
    groups: list[tuple[str, list[dict[str, Any]]]], reader: SnapshotReader
) -> tuple[tuple[dict[str, Any], dict[str, Any]], ...]:
    """Bind each tool to its own retained command and both stream paths."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    events = []
    for phase_directory, bindings in groups:
        for binding in bindings:
            snapshot = _file(binding, reader)
            if snapshot.path.parent != reader.root / phase_directory:
                raise ValueError("original EPUB tool belongs to another conversion or discovery phase")
            tool = snapshot.json_object()
            if frozenset(tool) != TOOL_FIELDS:
                raise ValueError("portable EPUB original tool fieldset differs")
            _require_epub_tool_paths(phase_directory, binding, tool)
            events.append((binding.copy(), tool))
    return tuple(events)


def replay_original_office_epub(
    directory: Path,
    package: ArtifactSnapshot,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    custody: dict[str, str],
    deadline: float,
) -> ArtifactSnapshot:
    """Authenticate one original conversion before replaying its retained commands."""
    from infrastructure.project.public_reference_git import remaining
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_format_portable_custody import producer_path
    from infrastructure.reporting.native_tool_replay import validate_original_native_tools

    root = reader.root
    control, operation = reader.native_control_operation, reader.native_operation

    def check_owner() -> None:
        remaining(deadline)
        if (
            (control is None and operation is None)
            or reader.native_control_operation is not control
            or reader.native_operation is not operation
            or reader.native_producer_operation is not None
        ):
            raise ValueError("original EPUB reader owner missing or changed during replay")

    check_owner()
    leaf = directory.relative_to(root).as_posix()
    if raw["input"]["path"] != f"{leaf}/input.epub" or raw["pdf"]["path"] != f"{leaf}/reader.pdf":
        raise ValueError("original EPUB input or output belongs to another conversion")
    events = _original_epub_events(raw, leaf, reader)
    # Freeze values before authentication. Each independently parsed record must
    # consume exactly its own slot, including all JSON scalar types.
    expected = iter(tuple(json.dumps(event, sort_keys=True, allow_nan=False) for event in events))
    check_owner()
    validate_original_native_tools(events, reader, run_id=run_id)
    check_owner()

    def authenticate(binding: dict[str, Any], tool: dict[str, Any]) -> None:
        check_owner()
        if json.dumps((binding, tool), sort_keys=True, allow_nan=False) != next(expected, None):
            raise ValueError("EPUB command differs from the authenticated original conversion")

    replay_epub_conversion(
        raw,
        package.content,
        read_artifact=lambda binding: _file(binding, reader).content,
        authenticate_tool=authenticate,
        producer_path=lambda relative: str(producer_path(custody, root, root / relative)),
        run_id=run_id,
    )
    pdf = _file(raw["pdf"], reader)
    if next(expected, None) is not None or not reader.unchanged():
        raise ValueError("original EPUB conversion incomplete or changed during replay")
    check_owner()
    return pdf


def replay_epub_conversion(
    raw: dict[str, Any],
    input_bytes: bytes,
    *,
    read_artifact: Callable[[dict[str, Any]], bytes],
    authenticate_tool: Callable[[dict[str, Any], dict[str, Any]], None],
    producer_path: Callable[[str], str],
    run_id: str,
) -> dict[str, Any]:
    """Validate frozen receipt bytes without reopening any producer engine path.

    The enclosing reader supplies confined artifact admission and the recorded
    original producer root mapping. External Java identity is original execution
    custody; only admitted private JAR bytes are reopened during portable replay.
    Every retained tool additionally passes the enclosing genuine original
    process authenticator. This DATA leaf never constructs that authority.
    """

    def admitted(binding: dict[str, Any]) -> bytes:
        data = read_artifact(binding)
        if hashlib.sha256(data).hexdigest() != binding["sha256"]:
            raise ValueError("portable EPUB artifact differs from original admitted bytes")
        return data

    def authenticate_in(directory: str, binding: dict[str, Any], tool: dict[str, Any]) -> None:
        _require_epub_tool_paths(directory, binding, tool)
        authenticate_tool(binding, tool)

    linux_calibre = raw["schema_version"] == "template-native-epub-reader-v3"
    if (
        raw["schema_version"] not in {"template-native-epub-reader-v2", "template-native-epub-reader-v3"}
        or admitted(raw["input"]) != input_bytes
    ):
        raise ValueError("portable EPUB conversion differs from exact original input")
    parse_native_bytes("epub", input_bytes)
    directory = str(PurePosixPath(raw["input"]["path"]).parent)
    from infrastructure.reporting.release_readiness_snapshot import json_object_from_bytes

    environment = json_object_from_bytes(admitted(raw["reader_environment_artifact"]))
    if environment != {
        "schema_version": "template-native-epub-reader-environment-v3"
        if linux_calibre
        else "template-native-epub-reader-environment-v2",
        **({"QT_QPA_PLATFORM": "offscreen", "calibre_policy": LINUX_CALIBRE_POLICY} if linux_calibre else {}),
        "run_id": run_id,
        "CALIBRE_CONFIG_DIRECTORY": producer_path(directory + "/calibre-profile"),
        "CALIBRE_CACHE_DIRECTORY": producer_path(directory + "/calibre-cache"),
        "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu",
        "QT_DEBUG_PLUGINS": "1",
        "QT_LOGGING_RULES": QT_LOGGING
        if linux_calibre
        else "qt.core.plugin.factoryloader.debug=false;qt.core.plugin.loader.debug=false",
    }:
        raise ValueError("portable EPUB reader environment differs from exact source-owned software rendering")
    engine = raw["engine"]
    if engine["schema_version"] != "template-native-epubcheck-engine-v1":
        raise ValueError("portable EPUB engine identity is invalid")
    rows = engine["files"]
    keys = [(row["category"], row["path"]) for row in rows]
    if not rows or len(rows) > 20_000 or len(set(keys)) != len(keys):
        raise ValueError("portable EPUB runtime/JAR inventory is incomplete or duplicated")
    for row in rows:
        path = PurePosixPath(row["path"])
        if (
            row["category"] not in {"java-runtime", "epubcheck-bundle"}
            or path.is_absolute()
            or ".." in path.parts
            or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            or type(row["bytes"]) is not int
            or not 0 <= row["bytes"] <= 512 * 1024 * 1024
        ):
            raise ValueError("portable EPUB engine inventory violates source-owned bounds")
    if sum(row["bytes"] for row in rows) > 2 * 1024 * 1024 * 1024:
        raise ValueError("portable EPUB engine exceeds source-owned byte budget")
    runtime = {row["path"]: row for row in rows if row["category"] == "java-runtime"}
    bundle = {row["path"]: row for row in rows if row["category"] == "epubcheck-bundle"}
    if "bin/java" not in runtime or "release" not in runtime:
        raise ValueError("portable EPUB lacks independently bound actual Java runtime")
    private_main = raw["consumed_jar"]
    private_base = PurePosixPath(private_main["path"]).parent
    consumed = raw["consumed_jars"]
    relative = [PurePosixPath(row["path"]).relative_to(private_base).as_posix() for row in consumed]
    if len(set(relative)) != len(relative) or set(relative) != set(bundle):
        raise ValueError("portable EPUB consumed JAR set differs from original admitted bundle")
    jars = {}
    for name, binding in zip(relative, consumed, strict=True):
        content = admitted(binding)
        if binding["sha256"] != bundle[name]["sha256"] or len(content) != bundle[name]["bytes"]:
            raise ValueError("portable EPUB consumed JAR differs from original engine identity")
        jars[name] = content
    main_name = PurePosixPath(engine["jar"]).name
    if private_main["path"] != str(private_base / main_name) or admitted(private_main) != jars[main_name]:
        raise ValueError("portable EPUB actual main JAR binding is invalid")
    with zipfile.ZipFile(BytesIO(jars[main_name])) as archive:
        manifest = archive.read("META-INF/MANIFEST.MF").decode("utf-8").replace("\r\n ", "").replace("\n ", "")
    for line in manifest.splitlines():
        if line.startswith("Class-Path:") and any(name not in jars for name in line.partition(":")[2].split()):
            raise ValueError("portable EPUB manifest dependency is outside frozen consumed JARs")
    tools = [json_object_from_bytes(admitted(binding)) for binding in raw["tool_artifacts"]]
    if len(tools) != len(_PURPOSES):
        raise ValueError("portable EPUB requires all actual version/validation/reader commands")
    reader_exe = tools[3]["executable"]
    commands = (
        [engine["java"], "-version"],
        [engine["java"], "-jar", producer_path(private_main["path"]), "--version"],
        [engine["java"], "-jar", producer_path(private_main["path"]), producer_path(raw["input"]["path"])],
        [reader_exe, "--version"],
        [
            reader_exe,
            producer_path(raw["input"]["path"]),
            producer_path(raw["pdf"]["path"]),
            "--disable-font-rescaling",
        ],
    )
    for index, (tool, purpose, command) in enumerate(zip(tools, _PURPOSES, commands, strict=True)):
        if frozenset(tool) != TOOL_FIELDS:
            raise ValueError("portable EPUB original tool fieldset differs")
        authenticate_in(directory, raw["tool_artifacts"][index], tool)
        for name in ("executable_observation_before", "executable_observation_after"):
            validate_executable_observation(tool[name], tool["executable"], tool["executable_sha256"])
        if (
            tool["schema_version"] != TOOL_SCHEMA
            or tool["purpose"] != purpose
            or tool["run_id"] != run_id
            or tool["command"] != command
            or tool["executable"] != command[0]
            or tool["tool"] != (engine["java"] if index < 3 else "ebook-convert")
            or type(tool["exit_code"]) is not int
            or tool["exit_code"] != 0
            or type(tool["original_exit_code"]) is not int
            or tool["original_exit_code"] != 0
            or tool["timed_out"] is not False
            or tool["custody_refused"] is not False
            or tool["diagnostic"] != ""
            or not isinstance(tool["stdout"], str)
            or not isinstance(tool["stderr"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", tool["executable_sha256"])
        ):
            raise ValueError("portable EPUB actual original command custody differs")
        if index < 3 and (
            tool["executable"] != engine["java"] or tool["executable_sha256"] != runtime["bin/java"]["sha256"]
        ):
            raise ValueError("portable EPUB Java receipt differs from independently bound runtime bytes")
    if tools[3]["executable_sha256"] != tools[4]["executable_sha256"]:
        raise ValueError("portable EPUB reader executable changed between version and conversion")
    from infrastructure.project.native_reader_runtime_custody import (
        replay_retained_native_reader_runtime,
        require_native_reader_plugin_trace,
    )

    if linux_calibre:
        from infrastructure.reporting.native_linux_calibre_runtime import (
            replay_linux_calibre_runtime,
            require_linux_calibre_plugin_trace,
        )

        selections = _calibre_selections(raw)
        runtimes = [
            replay_linux_calibre_runtime(
                selections[phase],
                raw["reader_runtime_before"],
                raw["reader_runtime_after"],
                read_artifact=admitted,
                authenticate_tool=partial(authenticate_in, f"{directory}/calibre-{phase}"),
                run_id=run_id,
                reader_tool=tools[4],
            )
            for phase in _PHASES
        ]
        if {k: v for k, v in selections["before"].items() if k != "tools"} != {
            k: v for k, v in selections["after"].items() if k != "tools"
        } or runtimes[0] != runtimes[1]:
            raise ValueError("Linux Calibre genuine before/after package/embedded Qt selections differ")
        reader_runtime = runtimes[0]
        require_linux_calibre_plugin_trace(reader_runtime, tools[4]["stderr"])
    else:
        if "linux_calibre_selection" in raw:
            raise ValueError("Darwin EPUB runtime cannot carry Linux selection DATA")
        consumed_plugin = "Contents/Frameworks/plugins/headless.so"
        reader_runtime = replay_retained_native_reader_runtime(
            raw["reader_runtime_before"],
            raw["reader_runtime_after"],
            read_artifact=admitted,
            run_id=run_id,
            executable=reader_exe,
            executable_sha256=tools[4]["executable_sha256"],
            consumed_members=(consumed_plugin,),
        )
        require_native_reader_plugin_trace(reader_runtime, tools[4]["stderr"], consumed_plugin)
    pdf = admitted(raw["pdf"])
    parsed = parse_native_bytes("pdf", pdf)
    if parsed != raw["observation"]:
        raise ValueError("portable EPUB native reader PDF observation differs from actual bytes")
    return {
        "reader_runtime": reader_runtime,
        "input": raw["input"],
        "pdf": raw["pdf"],
        "observation": parsed,
        "engine": engine,
        "consumed_jar": private_main,
        "consumed_jars": consumed,
        "tool_artifacts": raw["tool_artifacts"],
        "reader_environment_artifact": raw["reader_environment_artifact"],
        "reader_runtime_before": raw["reader_runtime_before"],
        "reader_runtime_after": raw["reader_runtime_after"],
    }
