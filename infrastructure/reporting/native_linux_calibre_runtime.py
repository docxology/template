"""Actual Source-selected Linux Calibre package/embedded-Qt observations.

Discovery always uses the existing live Source ToolAPI and original deadline.
Portable replay authenticates every retained command without opening producer
paths. These observations grant neither loaded-memory nor descendant coverage.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from infrastructure.project.native_linux_calibre_custody import (
    POLICY,
    SCHEMA,
    canonical_linux_member,
    observe_linux_calibre_packages,
    validate_linux_calibre_packages,
)
from infrastructure.project.native_reader_runtime_custody import MAX_FILES
from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_checks import NativeToolUnavailable, native_tool_record
from infrastructure.reporting.native_format_acceptance_contracts import (
    TOOL_FIELDS,
    TOOL_SCHEMA,
    create_private_native_directory,
)
from infrastructure.reporting.native_format_portable_custody import validate_executable_observation
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes

SELECTION_SCHEMA = "template-native-linux-calibre-selection-v3"
ALIAS_LAYERS = 4
PLATFORM = "offscreen"
ENVIRONMENT = {"QT_QPA_PLATFORM": PLATFORM}
DISCOVERY = """import json, sys
from pathlib import Path
import calibre
from calibre.constants import plugins_loc
from qt.core import QLibraryInfo
module = sys.modules[QLibraryInfo.__module__]
print(json.dumps({"schema_version":"template-calibre-embedded-layout-v2",
"platform":sys.platform,
"interpreter":str(Path(sys.executable).resolve(strict=True)),
"calibre_module":str(Path(calibre.__file__).resolve(strict=True)),
"calibre_plugin":str((Path(plugins_loc) / "libheadless.so").resolve(strict=True)),
"qt_module":str(Path(module.__file__).resolve(strict=True)),
"qt_libraries":str(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.LibrariesPath)).resolve(strict=True)),
"qt_plugins":str(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)).resolve(strict=True))},sort_keys=True))"""
# Use the same platform override as ebook-convert. PyQt does not expose plugin
# metadata API. Resolve the platform loader against this process's mappings
# and the package-owned candidates. Conversion has its own required trace.
PLUGIN_DISCOVERY = """import json
from pathlib import Path
from qt.core import QGuiApplication, QPluginLoader
from calibre.gui2 import ensure_app
ensure_app(headless=True)
app = QGuiApplication.instance()
paths = json.loads(%s)
mapped = set()
with open("/proc/self/maps", encoding="utf-8") as mappings:
    for row in mappings:
        fields = row.split(None, 5)
        if len(fields) == 6 and "x" in fields[1]:
            mapped.add(fields[-1].rstrip())
selected = []
for name in paths:
    path = Path(name)
    if name not in mapped or (path.name != "libheadless.so" and path.parent.name != "platforms"):
        continue
    loader = QPluginLoader(name)
    if loader.fileName() and Path(loader.fileName()).resolve(strict=True) == path:
        selected.append(name)
print(json.dumps({"schema_version":"template-calibre-qt-platform-selection-v1",
"platform":app.platformName(),"plugins":sorted(set(selected))},sort_keys=True))"""
PACKAGE_FORMAT = "${binary:Package}\\t${Version}\\t${Architecture}\\t${Status}\\n"
# dpkg prints one indented line per path. Repeat the package name at the
# end so a truncated final file list cannot masquerade as a complete answer.
PACKAGE_FILES_FORMAT = PACKAGE_FORMAT + "${db-fsys:Files}END\\t${binary:Package}\\n"


def _owner(output: str, label: str) -> str:
    rows = output.splitlines()
    if len(rows) != 1 or ": " not in rows[0]:
        raise ValueError("Calibre runtime role requires one exact installed-package owner")
    name, actual = rows[0].split(": ", 1)
    if actual != label or re.fullmatch(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9][a-z0-9-]*)?", name) is None:
        raise ValueError("Calibre package ownership query differs from selected actual role")
    return name


def _plugin_members(output: str, prefix: str) -> dict[str, set[str]]:
    """Read actual package ownership below Qt's own discovered plugin prefix."""
    result: dict[str, set[str]] = {}
    directory = canonical_linux_member(prefix)
    for row in output.splitlines():
        if ": " not in row:
            raise ValueError("Calibre Qt plugin ownership output malformed")
        owners, label = row.split(": ", 1)
        member = canonical_linux_member(label)
        if member == directory or not member.is_relative_to(directory):
            raise ValueError("Calibre Qt package query escaped actual discovered plugin directory")
        if label in result:
            raise ValueError("Calibre Qt package query repeated a member")
        result[label] = set()
        for name in owners.split(", "):
            if name in result[label] or re.fullmatch(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9][a-z0-9-]*)?", name) is None:
                raise ValueError("Calibre Qt plugin package owner malformed")
            result[label].add(name)
    if not result or len(result) > MAX_FILES:
        raise ValueError("Calibre Qt plugin member roster absent/unbounded")
    return result


def _package_names(ownership: dict[str, set[str]]) -> list[str]:
    result = {name for owners in ownership.values() for name in owners}
    if not result or len(result) > 256:
        raise ValueError("Calibre Qt plugin owning-package roster absent/unbounded")
    return sorted(result)


def _plugin_owners(output: str, prefix: str) -> list[str]:
    return _package_names(_plugin_members(output, prefix))


def _ownership(output: str, labels: list[str], prefix: str) -> dict[str, set[str]]:
    """Match each exact search operand in order before parsing the final wildcard."""
    rows = output.split("\n", len(labels))
    if "\r" in output or not output.endswith("\n") or len(rows) != len(labels) + 1:
        raise ValueError("Calibre package search omitted a role or plugin response")
    result = {label: {_owner(row, label)} for label, row in zip(labels, rows[:-1], strict=True)}
    plugins = _plugin_members(rows[-1], prefix)
    if not labels or len(result) != len(labels) or result.keys() & plugins.keys():
        raise ValueError("Calibre exact and plugin package searches overlap")
    return result | plugins


def _package(status: str, members: str, name: str) -> dict[str, Any]:
    rows = status.splitlines()
    fields = rows[0].split("\t") if len(rows) == 1 else []
    if len(fields) != 4 or fields[0] != name:
        raise ValueError("Calibre package status query differs from exact selected owner")
    labels = sorted(set("/" if label == "/." else label for label in members.splitlines()))
    for label in labels:
        canonical_linux_member(label)
    return {"package": name, "version": fields[1], "architecture": fields[2], "status": fields[3], "members": labels}


def _packages(output: str, ownership: dict[str, set[str]], prefix: str) -> list[dict[str, Any]]:
    """Parse complete frames and require both actual package queries to agree."""
    names = _package_names(ownership)
    rows = output.split("\n")
    if rows.pop() or "\r" in output or len(rows) > MAX_FILES + 2 * len(names):
        raise ValueError("Calibre package query is incomplete or exceeds the member bound")
    packages: dict[str, dict[str, Any]] = {}
    observed: dict[str, set[str]] = {}
    start = 0
    for index, row in enumerate(rows):
        if not row.startswith("END\t"):
            continue
        name = row[4:]
        members = rows[start + 1 : index]
        if name not in names or name in packages or not members or any(not label.startswith(" /") for label in members):
            raise ValueError("Calibre package frame is empty, malformed or unexpected")
        package = _package(rows[start], "\n".join(label[1:] for label in members), name)
        if (
            len(package["members"]) != len(members)
            or not package["version"]
            or re.fullmatch(r"[a-z0-9][a-z0-9-]*", package["architecture"]) is None
            or package["status"] != "install ok installed"
        ):
            raise ValueError("Calibre package status or filesystem member count differs")
        for label in package["members"]:
            if label in ownership or label.startswith(prefix + "/"):
                observed.setdefault(label, set()).add(name)
        packages[name] = package
        start = index + 1
    if start != len(rows) or sorted(packages) != names or observed != ownership:
        raise ValueError("Calibre package files disagree with the complete ownership search")
    return [packages[name] for name in names]


def _installed_alias(member: str) -> str | None:
    """Nominate dependencies only. The held package observation rechecks every link."""
    path = Path(member)
    return str(path.resolve(strict=True)) if path.is_symlink() else None


def _package_closure(
    packages: list[dict[str, Any]],
    prefix: str,
    tool: Callable[[str, list[str], str], dict[str, Any]],
    alias_target: Callable[[str], str | None],
) -> list[dict[str, Any]]:
    """Include the complete owners of external alias targets, one batch per layer."""
    selected = {row["package"]: row for row in packages}
    layer = packages
    for depth in range(ALIAS_LAYERS + 1):
        members = {member for row in selected.values() for member in row["members"]}
        if len(selected) > 256 or len(members) > MAX_FILES:
            raise ValueError("Calibre selected alias package inventory is unbounded")
        labels = sorted(
            {
                target
                for row in layer
                for member in row["members"]
                if (target := alias_target(member)) is not None and target not in members
            }
        )
        if not labels:
            return [selected[name] for name in sorted(selected)]
        for label in labels:
            canonical_linux_member(label)
            if "\\" in label:
                raise ValueError("Calibre alias package search contains a pattern escape")
        if depth == ALIAS_LAYERS or sum(len(name.encode()) + 1 for name in labels) > 65536:
            raise ValueError("Calibre package dependency query exceeded its bounds")
        search = tool("dpkg-query", ["--search", *labels], f"linux-calibre-alias-owners-{depth}")
        lines = search["stdout"].splitlines()
        if len(lines) != len(labels) or not search["stdout"].endswith("\n") or "\r" in search["stdout"]:
            raise ValueError("Calibre package search omitted an alias target")
        owners = {label: {_owner(line, label)} for label, line in zip(labels, lines, strict=True)}
        names = _package_names(owners)
        if selected.keys() & set(names):
            raise ValueError("Calibre package query omitted a previously selected member")
        args = ["--show", "--showformat=" + PACKAGE_FILES_FORMAT, *names]
        inventory = tool("dpkg-query", args, f"linux-calibre-alias-packages-{depth}")
        layer = _packages(inventory["stdout"], owners, prefix)
        selected.update({row["package"]: row for row in layer})
    raise ValueError("Calibre package dependency depth exceeded")


def _selected_packages(
    roles: dict[str, str],
    nominations: dict[str, str],
    prefix: str,
    plugin: str,
    tool: Callable[[str, list[str], str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Read the entry points and Qt plugin tree in a single pair of queries."""
    keys = ("launcher", "debug_launcher", "package_query", "interpreter", "calibre_module", "qt_module")
    labels = sorted({plugin, *(roles[key] for key in keys), *nominations.values()})
    for label in (*labels, prefix):
        canonical_linux_member(label)
        if "\\" in label:
            raise ValueError("Calibre package search operand contains a pattern escape")
    search = tool("dpkg-query", ["--search", *labels, prefix + "/*"], "linux-calibre-owners")
    ownership = _ownership(search["stdout"], labels, prefix)
    arguments = ["--show", "--showformat=" + PACKAGE_FILES_FORMAT, *_package_names(ownership)]
    inventory = tool("dpkg-query", arguments, "linux-calibre-packages")
    return _packages(inventory["stdout"], ownership, prefix)


def _layout(output: str) -> dict[str, str]:
    value = json_object_from_bytes(output.encode())
    fields = {"platform", "interpreter", "calibre_module", "calibre_plugin", "qt_module", "qt_libraries", "qt_plugins"}
    if set(value) != {"schema_version", *fields} or value["schema_version"] != "template-calibre-embedded-layout-v2":
        raise ValueError("Calibre embedded Python/Qt discovery schema differs")
    if value["platform"] != "linux":
        raise ValueError("Calibre embedded discovery requires genuine Linux execution")
    for name in fields - {"platform"}:
        canonical_linux_member(value[name])
    return value


def _plugin_command(packages: list[dict[str, Any]], layout: dict[str, str]) -> tuple[str, list[str]]:
    """Build a candidate list only. Both readers require the exact embedded selection."""
    directory = Path(layout["qt_plugins"])
    candidates = sorted(
        {
            path
            for package in packages
            for path in package["members"]
            if path == layout.get("calibre_plugin") or (Path(path).is_relative_to(directory) and path.endswith(".so"))
        }
    )
    if not candidates or len(candidates) > 4096:
        raise ValueError("Calibre Qt discovery requires a bounded package-owned candidate roster")
    encoded = json.dumps(candidates, separators=(",", ":"))
    if len(encoded.encode()) > 128 * 1024:
        raise ValueError("Calibre Qt candidate command exceeds finite source-owned bound")
    return PLUGIN_DISCOVERY % repr(encoded), candidates


def _plugin(output: str, candidates: list[str]) -> str:
    value = json_object_from_bytes(output.encode())
    if (
        set(value) != {"schema_version", "platform", "plugins"}
        or value["schema_version"] != "template-calibre-qt-platform-selection-v1"
        or value["platform"] != "headless"
        or not isinstance(value["plugins"], list)
        or len(value["plugins"]) != 1
        or value["plugins"][0] not in candidates
    ):
        raise ValueError("Calibre requires one actual package-owned headless plugin")
    plugin = value["plugins"][0]
    if not isinstance(plugin, str):
        raise ValueError("Calibre selected package-owned Qt plugin must be a canonical string label")
    canonical_linux_member(plugin)
    return plugin


def observe_linux_calibre_runtime(
    root: Path, directory: Path, *, selected: Path, env: dict[str, str], deadline: float, run_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Discover real selected runtime roles; no package/module metadata pass."""
    owner = current_native_producer_operation()
    reader = SnapshotReader(root)
    if (
        sys.platform != "linux"
        or owner is None
        or owner.source.bindings.current_root != root
        or env.get("QT_QPA_PLATFORM") != PLATFORM
    ):
        raise NativeToolUnavailable(
            "Linux Calibre discovery requires actual Linux and its live Source owner/offscreen selection"
        )
    owner.verify(reader, run_id=run_id, deadline=deadline)
    check_owner = owner._owner_check(reader, run_id=run_id, deadline=deadline)
    if directory.exists() or directory.is_symlink():
        raise ValueError("Linux Calibre discovery requires one fresh owned evidence directory")
    create_private_native_directory(root, directory)
    chosen = shutil.which("ebook-convert", path=env.get("PATH"))
    debug, query = (shutil.which(name, path=env.get("PATH")) for name in ("calibre-debug", "dpkg-query"))
    if chosen is None or selected != Path(chosen).absolute() or debug is None or query is None:
        raise NativeToolUnavailable("Linux Calibre requires the actual selected reader/debug/package tools")
    launchers = {
        "launcher": str(selected.resolve(strict=True)),
        "debug_launcher": str(Path(debug).resolve(strict=True)),
        "package_query": str(Path(query).resolve(strict=True)),
    }
    nominations = {
        "ebook-convert": str(selected),
        "calibre-debug": str(Path(debug).absolute()),
        "dpkg-query": str(Path(query).absolute()),
    }
    tools: list[dict[str, str]] = []
    executed: list[dict[str, Any]] = []

    def execute(name: str, arguments: list[str], purpose: str) -> dict[str, Any]:
        # ToolAPI checks the full Source before launch and again on retention.
        # Check the enclosing owner, clock and our own earlier reads separately.
        check_owner()
        if not reader.unchanged():
            raise ValueError("Linux Calibre discovery evidence changed before the next tool")
        result = native_tool_record(
            root, directory, name, arguments, env=env, deadline=deadline, run_id=run_id, purpose=purpose
        )
        check_owner()
        binding = result["artifact"]
        tool = reader.read(binding["path"]).json_object()
        owner.validate_tool(binding, tool, reader, run_id=run_id)
        if type(tool["original_exit_code"]) is int and tool["original_exit_code"] in (130, -2, 124):
            source_code = 130 if tool["original_exit_code"] in (130, -2) else 124
            failure = SystemExit(source_code)
            setattr(
                failure,
                "native_linux_calibre_attempt",
                {
                    "actual_tool": binding,
                    "original_exit_code": tool["original_exit_code"],
                    "source_exit_code": source_code,
                    "timed_out": tool["timed_out"],
                    "observer_complete": False,
                },
            )
            raise failure
        _checked_tool(tool, name, arguments, purpose, run_id)
        tools.append(binding)
        executed.append(tool)
        return tool

    layout = _layout(execute("calibre-debug", ["-c", DISCOVERY], "linux-calibre-embedded-layout")["stdout"])
    roles = {**launchers, **{name: layout[name] for name in ("interpreter", "calibre_module", "qt_module")}}
    packages = _selected_packages(roles, nominations, layout["qt_plugins"], layout["calibre_plugin"], execute)
    packages = _package_closure(packages, layout["qt_plugins"], execute, _installed_alias)
    command, candidates = _plugin_command(packages, layout)
    roles["platform_plugin"] = _plugin(
        execute("calibre-debug", ["-c", command], "linux-calibre-qt-platform")["stdout"], candidates
    )
    if roles["platform_plugin"] != layout["calibre_plugin"]:
        raise ValueError("Calibre loaded a different platform plugin")
    runtime = observe_linux_calibre_packages(packages, roles, deadline=deadline)
    # Initial discovery supplies no body/loaded authority. Repeat embedded and
    # plugin selection only after the complete selected package bytes are held.
    if _layout(execute("calibre-debug", ["-c", DISCOVERY], "linux-calibre-bound-layout")["stdout"]) != layout:
        raise ValueError("Calibre embedded runtime changed after complete package admission")
    if (
        _plugin(execute("calibre-debug", ["-c", command], "linux-calibre-bound-platform")["stdout"], candidates)
        != roles["platform_plugin"]
    ):
        raise ValueError("Calibre Qt platform changed after complete package admission")
    validate_linux_calibre_packages(runtime, observe_linux_calibre_packages(packages, roles, deadline=deadline))
    _package_tool_bytes(runtime, executed)
    check_owner()
    owner.verify(reader, run_id=run_id, deadline=deadline)
    if not reader.unchanged():
        raise ValueError("Linux Calibre discovery evidence changed during real Source observation")
    remaining(deadline)
    return {
        "schema_version": SELECTION_SCHEMA,
        "policy": POLICY,
        "nominations": nominations,
        "layout": layout,
        "tools": tools,
    }, runtime


def _checked_tool(tool: dict[str, Any], name: str, arguments: list[str], purpose: str, run_id: str) -> None:
    if (
        frozenset(tool) != TOOL_FIELDS
        or tool["schema_version"] != TOOL_SCHEMA
        or tool["tool"] != name
        or tool["purpose"] != purpose
        or tool["run_id"] != run_id
        or tool["command"] != [tool["executable"], *arguments]
        or tool["exit_code"] != 0
        or type(tool["exit_code"]) is not int
        or tool["original_exit_code"] != 0
        or type(tool["original_exit_code"]) is not int
        or tool["timed_out"] is not False
        or tool["custody_refused"] is not False
        or tool["diagnostic"] != ""
        or not isinstance(tool["stdout"], str)
        or not isinstance(tool["stderr"], str)
    ):
        raise ValueError("Linux Calibre actual discovery ToolAPI/signed outcome differs")
    for field in ("executable_observation_before", "executable_observation_after"):
        validate_executable_observation(tool[field], tool["executable"], tool["executable_sha256"])


def calibre_discovery_tools(selection: dict[str, Any]) -> list[dict[str, Any]]:
    """Bound the discovery roster before either batch admission or command replay."""
    bindings = selection["tools"]
    if not isinstance(bindings, list) or len(bindings) not in range(6, 7 + 2 * ALIAS_LAYERS, 2):
        raise ValueError("Linux Calibre requires paired package queries and four embedded probes")
    return bindings


def replay_linux_calibre_runtime(
    selection: dict[str, Any],
    before_binding: dict[str, str],
    after_binding: dict[str, str],
    *,
    read_artifact: Callable[[dict[str, Any]], bytes],
    authenticate_tool: Callable[[dict[str, Any], dict[str, Any]], None],
    run_id: str,
    reader_tool: dict[str, Any],
) -> dict[str, Any]:
    """Reconstruct package commands/Qt selection from actual signed tools."""
    if (
        set(selection) != {"schema_version", "policy", "nominations", "layout", "tools"}
        or selection["schema_version"] != SELECTION_SCHEMA
        or selection["policy"] != POLICY
    ):
        raise ValueError("Linux Calibre original selection fieldset/policy differs")
    nominations = selection["nominations"]
    if not isinstance(nominations, dict) or set(nominations) != {"ebook-convert", "calibre-debug", "dpkg-query"}:
        raise ValueError("Linux Calibre requires complete actual tool nominations")
    for label in nominations.values():
        canonical_linux_member(label)
    bindings = calibre_discovery_tools(selection)
    index = 0
    executed: list[dict[str, Any]] = []

    def tool(name: str, arguments: list[str], purpose: str) -> dict[str, Any]:
        nonlocal index
        if index >= len(bindings):
            raise ValueError("Linux Calibre discovery command missing")
        binding = bindings[index]
        content = read_artifact(binding)
        if hashlib.sha256(content).hexdigest() != binding["sha256"]:
            raise ValueError("Linux Calibre original discovery artifact changed")
        raw = json_object_from_bytes(content)
        authenticate_tool(binding, raw)
        _checked_tool(raw, name, arguments, purpose, run_id)
        process_binding = raw["native_process_artifact"]
        process_content = read_artifact(process_binding)
        process = json_object_from_bytes(process_content)
        if hashlib.sha256(process_content).hexdigest() != process_binding["sha256"] or process["nomination"] != {
            "tool": name,
            "path": nominations[name],
            "resolved_path": raw["executable"],
        }:
            raise ValueError("Calibre discovered launcher nomination differs from actual native process")
        index += 1
        executed.append(raw)
        return raw

    embedded = tool("calibre-debug", ["-c", DISCOVERY], "linux-calibre-embedded-layout")
    layout = _layout(embedded["stdout"])
    if layout != selection["layout"]:
        raise ValueError("Calibre original layout differs from actual embedded discovery")
    runtime_records = []
    for binding in (before_binding, after_binding):
        content = read_artifact(binding)
        raw = json_object_from_bytes(content)
        if (
            hashlib.sha256(content).hexdigest() != binding["sha256"]
            or binding["path"] != f"output/readiness/native-reader-runtimes/{run_id}/{raw.get('digest')}.json"
        ):
            raise ValueError("Calibre retained package inventory differs from original run")
        runtime_records.append(raw)
    runtime = runtime_records[0]
    validate_linux_calibre_packages(runtime, runtime_records[1])
    if (
        runtime["schema_version"] != SCHEMA
        or runtime["roles"]["launcher"] != reader_tool["executable"]
        or runtime["roles"]["debug_launcher"] != embedded["executable"]
    ):
        raise ValueError("Calibre embedded/reader actual executable differs from package roles")
    for name in ("interpreter", "calibre_module", "qt_module"):
        if runtime["roles"][name] != layout[name]:
            raise ValueError("Calibre actual interpreter/module role differs from signed discovery")
    packages = _selected_packages(runtime["roles"], nominations, layout["qt_plugins"], layout["calibre_plugin"], tool)
    aliases = {row["path"]: row["target"] for row in runtime["files"] if row["kind"] == "alias"}
    packages = _package_closure(packages, layout["qt_plugins"], tool, aliases.get)
    command, candidates = _plugin_command(packages, layout)
    plugin = _plugin(tool("calibre-debug", ["-c", command], "linux-calibre-qt-platform")["stdout"], candidates)
    if (
        _layout(tool("calibre-debug", ["-c", DISCOVERY], "linux-calibre-bound-layout")["stdout"]) != layout
        or _plugin(tool("calibre-debug", ["-c", command], "linux-calibre-bound-platform")["stdout"], candidates)
        != plugin
    ):
        raise ValueError("Calibre bound discovery changed after complete original package observation")
    reader_process_binding = reader_tool["native_process_artifact"]
    reader_process_bytes = read_artifact(reader_process_binding)
    reader_process = json_object_from_bytes(reader_process_bytes)
    if hashlib.sha256(reader_process_bytes).hexdigest() != reader_process_binding["sha256"] or reader_process[
        "nomination"
    ] != {"tool": "ebook-convert", "path": nominations["ebook-convert"], "resolved_path": reader_tool["executable"]}:
        raise ValueError("Calibre reader launcher differs from independently discovered actual nomination")
    if (
        index != len(bindings)
        or packages != runtime["packages"]
        or plugin != runtime["roles"]["platform_plugin"]
        or plugin != layout["calibre_plugin"]
    ):
        raise ValueError("Calibre package/plugin discovery roster differs from retained custody")
    row = next(r for r in runtime["files"] if r["path"] == reader_tool["executable"])
    if row.get("sha256") != reader_tool["executable_sha256"]:
        raise ValueError("Calibre package bytes differ from actual conversion executable")
    _package_tool_bytes(runtime, executed)
    return runtime


def _package_tool_bytes(runtime: dict[str, Any], tools: list[dict[str, Any]]) -> None:
    """Every real discovery executable must match held selected package bytes."""
    files = {row["path"]: row for row in runtime["files"]}
    for tool in tools:
        row = files.get(tool["executable"], {})
        role = "debug_launcher" if tool["tool"] == "calibre-debug" else "package_query"
        if tool["executable"] != runtime["roles"][role] or row.get("sha256") != tool["executable_sha256"]:
            raise ValueError("Calibre discovery executable differs from actual selected package bytes")


def require_linux_calibre_plugin_trace(runtime: dict[str, Any], stderr: str) -> None:
    """Retain actual selected plugin consumption; package metadata cannot pass."""
    validate_linux_calibre_packages(runtime, runtime)
    expected = f'qt.core.library: "{runtime["roles"]["platform_plugin"]}" loaded library'
    if not isinstance(stderr, str) or expected not in {line.strip() for line in stderr.splitlines()}:
        raise ValueError("Linux Calibre lacks actual selected Qt plugin loaded-library trace")
