"""Fresh source-only canonical PDF TeX projection, before native compilation."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from infrastructure.reporting.native_tool_producer import NativeProducerOperation

import yaml

from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined
from infrastructure.reporting.native_format_acceptance_checks import NativeToolUnavailable, native_tool_record
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_pdf_reference_cover import cover_commands, stage_pdf_cover, verify_staged_cover
from infrastructure.reporting.native_pdf_reference_figures import project_pdf_figure_paths
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

_LUA_NAMES = ("formalism.lua", "_table_header_breaks.lua")
_HEADER_METADATA = "--metadata=template-latex-table-headers:true"
_PURPOSE = "source-only-pdf-projection"
PDF_REFERENCE_CEILING_SECONDS = 3600.0
FIGURE_INPUT_REQUIRED = "source figures require independently bound assets and native figure/domain observations"


def require_pdf_reference_owner(root: Path, *, run_id: str, deadline: float) -> NativeProducerOperation:
    """Refuse a scoped operation before it creates any attempt files."""
    from infrastructure.reporting.native_tool_producer import current_native_producer_operation

    owner = current_native_producer_operation()
    if (
        owner is None
        or owner.deadline != deadline
        or owner.run_id != run_id
        or owner.source.bindings.current_root != root
        or owner.source.bindings.selected_sdk_package_root != Path(__file__).absolute().parents[1]
    ):
        raise ValueError("source PDF projection requires its selected Source SDK and unchanged owner clock")
    return owner


def pdf_reference_phase_deadline(deadline: float, *, started: float, inherited: float | None = None) -> float:
    """Start one whole-reference phase, or validate its unchanged end in a child."""
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or not started < deadline:
        raise ValueError("PDF reference requires a live finite caller clock")
    if inherited is None:
        inherited = min(deadline, started + PDF_REFERENCE_CEILING_SECONDS)
        # Adding the ceiling can round up when the monotonic clock crosses a power of two.
        if inherited - started > PDF_REFERENCE_CEILING_SECONDS:
            inherited = math.nextafter(inherited, started)
    if (
        type(inherited) not in (int, float)
        or not math.isfinite(inherited)
        or inherited > deadline
        or not 0 < inherited - started <= PDF_REFERENCE_CEILING_SECONDS
    ):
        raise ValueError("PDF reference phase exceeds its original finite budget")
    return inherited


def pdf_reference_elapsed(started: float, finished: float, phase_deadline: float) -> float:
    """Close even a blocked receipt under the same finite clock."""
    if not started <= finished < phase_deadline:
        raise TimeoutError("PDF reference exhausted its original finite budget")
    return finished - started


def _lua_indices(command: list[str], sdk: Path, source: Path, tex: Path, crossref: Path) -> tuple[int, int]:
    """Require the exact combined writer roles before freezing either operand."""
    first, second = (str(sdk / "rendering" / name) for name in _LUA_NAMES)
    if (
        command[1:4] != [str(source), "-o", str(tex)]
        or command.count("-o") != 1
        or command.count("--lua-filter") != 2
        or command.count("--filter") != 1
        or command.count(_HEADER_METADATA) != 1
        or any(arg.startswith(("--lua-filter=", "--filter=", "--output", "-L", "-F")) for arg in command)
        or any(arg.startswith("-o") and arg != "-o" for arg in command)
        or command[-7:-1] != ["--lua-filter", first, _HEADER_METADATA, "--lua-filter", second, "--filter"]
        or Path(command[-1]).resolve(strict=True) != crossref
    ):
        raise ValueError("source PDF projection differs from its ordered Lua, Crossref or output operands")
    return len(command) - 6, len(command) - 3


def verify_pdf_projection_data(
    projection: dict[str, Any],
    inputs: PDFSourceInputs,
    reader: SnapshotReader,
    *,
    producer_root: Path,
    sdk: Path,
    relative: Path,
    read_source: Callable[[str], bytes],
    linux: bool,
) -> None:
    """Join retained role data. Original ToolAPI and Crossref replay remain mandatory."""
    from infrastructure.rendering.combined_native_commands import pdf_combined_command
    from infrastructure.reporting.native_crossref_pair import PARENT_SCHEMA, parent_launcher_binding, parent_observation
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    selected = []
    frozen = [inputs.config, *((inputs.preamble,) if inputs.preamble else ()), *inputs.bibliographies]
    for original, data in [*frozen, ("source-only.md", inputs.content)]:
        snapshot = reader.read((relative / "source" / Path(original).name).as_posix())
        if snapshot.content != data:
            raise ValueError("PDF projection frozen input differs from admitted Source")
        selected.append({"path": snapshot.relative, "sha256": snapshot.sha256})
    verify_staged_cover(inputs, projection["cover_input"], relative / "source", reader)
    if projection["markdown"] != selected[-1]:
        raise ValueError("PDF projection Markdown belongs to a different attempt")
    expected_filters = []
    for name in _LUA_NAMES:
        member = "rendering/" + name
        snapshot = reader.read((relative / "filters" / name).as_posix(), max_bytes=4 * 1024 * 1024)
        if snapshot.content != read_source("infrastructure/" + member):
            raise ValueError("PDF projection Lua bytes differ from admitted Source")
        selected.append({"path": snapshot.relative, "sha256": snapshot.sha256})
        expected_filters.append({"original_path": str(sdk / member), **selected[-1]})
    if projection["filters"] != expected_filters:
        raise ValueError("PDF projection changed the exact ordered SDK filter bindings")
    binding = projection["crossref_filter"]
    parent = _file(binding, reader).json_object()
    leg = parent_observation(binding, reader)
    launcher = _file(parent_launcher_binding(leg), reader)
    writer = projection["tool_artifacts"][1]
    spec = _file(leg["specification"], reader).json_object()
    version = _file(projection["tool_artifacts"][0], reader).json_object()
    if (
        leg["parent_tool"] != writer
        or spec["output_format"] != "latex"
        or spec["crossref"]["path"] != version["executable"]
        or spec["crossref"]["sha256"] != version["executable_sha256"]
        or projection["crossref"]["original_path"] != version["executable"]
        or projection["crossref"]["sha256"] != version["executable_sha256"]
    ):
        raise ValueError("PDF projection substituted another Crossref parent or format")
    directory = producer_root / relative
    tex = directory / "source-only.tex"
    expected = pdf_combined_command(
        "pandoc",
        directory / "source/source-only.md",
        tex,
        directory / "source",
        directory / "figures",
        yaml.safe_load(inputs.config[1]),
        ["--lua-filter", str(directory / "filters" / _LUA_NAMES[0])],
        str(producer_root / launcher.relative),
    )
    # The builder names the installed table filter. Only this fixed operand
    # changes to its authenticated frozen copy in the source-only projection.
    if expected[-4] != "--lua-filter" or Path(expected[-3]).name != _LUA_NAMES[1]:
        raise ValueError("PDF projection builder no longer declares the table-header filter")
    expected[-3] = str(directory / "filters" / _LUA_NAMES[1])
    if projection["pandoc_arguments"] != expected[1:]:
        raise ValueError("PDF projection changed its exact Source-selected writer arguments")
    if (parent.get("schema_version") == PARENT_SCHEMA) != linux:
        raise ValueError("PDF projection differs from its actual host's paired Crossref role")

    def verify_inputs(binding: dict[str, str]) -> None:
        tool = _file(binding, reader).json_object()
        consumed = tool["consumed_input_artifacts"]
        if tool["command"][1:] != expected[1:] or not isinstance(consumed, list) or len(consumed) != len(selected):
            raise ValueError("PDF projection changed its observed writer command or input count")
        for row, held in zip(consumed, selected, strict=True):
            observation = row["observation"]
            if (
                observation["path"] != str(producer_root / held["path"])
                or observation["sha256"] != held["sha256"]
                or _file(row["artifact"], reader).content != _file(held, reader).content
            ):
                raise ValueError("PDF projection changed a consumed writer input or its retained bytes")

    verify_inputs(writer)
    if not linux:
        return
    pair = _file(parent["parent_loader_qualification"], reader).json_object()
    if (
        pair["tool"] != "pandoc"
        or pair["purpose"] != _PURPOSE
        or pair["observed_tool"] != writer
        or pair["selected_inputs"] != selected
        or pair["stdin"] is not None
    ):
        raise ValueError("PDF projection changed its qualified writer or ordered input cohort")
    raw_tex = reader.read((relative / tex.name).as_posix())
    for phase in ("baseline", "observed"):
        if phase == "baseline":
            verify_inputs(pair["baseline_tool"])
        copy = relative / "crossref-owner" / f"{phase}-{_PURPOSE}-output-000.input"
        expected_output = {"path": copy.as_posix(), "sha256": raw_tex.sha256}
        if (
            pair[phase + "_outputs"] != [{"original_label": str(tex), "artifact": expected_output}]
            or _file(expected_output, reader).content != raw_tex.content
        ):
            raise ValueError("PDF projection lacks its exact qualified raw TeX output")


def project_pdf_preamble(
    text: str,
    source_dir: Path,
    inputs: PDFSourceInputs,
    reader: SnapshotReader,
    *,
    source_scope: str | None,
    link_color: str | None,
    deadline: float,
) -> tuple[str, dict[str, str] | None, bool]:
    """Follow the combined renderer's figure correction and title injection order."""
    from infrastructure.rendering._pdf_combined_preamble import inject_latex_preamble
    from infrastructure.rendering._pdf_title_page import generate_title_page_body
    from infrastructure.transmission.transmission_bookends import transmission_bookends_enabled

    text = project_pdf_figure_paths(text, source_dir, source_dir.parent, deadline=deadline)
    cover = stage_pdf_cover(source_dir, source_scope, inputs, reader)
    bookends = transmission_bookends_enabled(source_dir / "config.yaml")
    text = inject_latex_preamble(
        text,
        source_dir,
        skip_title_page=bookends,
        link_color=link_color,
    )
    if cover is not None:
        generated, private = cover_commands(inputs, cover, source_dir)
        title = generate_title_page_body(source_dir).strip()
        if title.count(generated) != 1 or text.count(title) != 1 or text.count(generated) != 1:
            raise ValueError("PDF cover is missing from its exact generated title")
        text = text.replace(generated, private, 1)
    return text, cover, bookends


def observe_pdf_source_projection(
    root: Path,
    directory: Path,
    inputs: PDFSourceInputs,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    source_scope: str | None = None,
    phase_deadline: float | None = None,
) -> dict[str, Any]:
    """Project current admitted sources through their actual declared writer.

    This is a source projection receipt, not a document acceptance result.
    Figures and domain editions remain explicit obligations of the caller.
    """
    from infrastructure.rendering._pdf_combined_bibliography import inject_bibliography
    from infrastructure.rendering._pdf_combined_latex import fix_starred_section_nameref_labels, postprocess_latex
    from infrastructure.rendering._pdf_combined_pandoc import build_pandoc_tex_command
    from infrastructure.rendering._pdf_title_page_config import _rendering_options
    from infrastructure.rendering.config import RenderingConfig

    started = time.monotonic()
    phase = pdf_reference_phase_deadline(
        deadline, started=started, inherited=deadline if phase_deadline is None else phase_deadline
    )
    owner = require_pdf_reference_owner(root, run_id=run_id, deadline=deadline) if source_scope is not None else None
    sdk = Path(__file__).absolute().parents[1]
    if len(inputs.content) > 4 * 1024 * 1024:
        raise ValueError("source PDF projection exceeds its Markdown budget")
    source_dir = directory / "source"
    snapshots = []
    names: set[str] = set()
    for original, content in (inputs.config, *((inputs.preamble,) if inputs.preamble else ()), *inputs.bibliographies):
        name = Path(original).name
        if name in names:
            raise ValueError("source PDF projection has ambiguous frozen basenames")
        names.add(name)
        target = source_dir / name
        atomic_write_bytes_confined(root, target, content, mode=0o600)
        snapshots.append((target, content))
    if Path(inputs.config[0]).name != "config.yaml":
        raise ValueError("source projection requires the actual declared config.yaml")
    source = source_dir / "source-only.md"
    atomic_write_bytes_confined(root, source, inputs.content, mode=0o600)
    snapshots.append((source, inputs.content))
    config = yaml.safe_load(inputs.config[1])
    if not isinstance(config, dict):
        raise ValueError("source PDF projection config is not a mapping")
    crossref = shutil.which("pandoc-crossref", path=env.get("PATH"))
    if crossref is None:
        raise NativeToolUnavailable("the actual source cross-reference filter is unavailable")
    crossref_path = Path(crossref).resolve(strict=True)
    crossref_bytes = read_bytes_confined(crossref_path.parent, crossref_path, max_bytes=512 * 1024 * 1024)
    version = native_tool_record(
        root,
        directory,
        "pandoc-crossref",
        ["--version"],
        env=env,
        deadline=phase,
        run_id=run_id,
        purpose="source-crossref-version",
    )
    rendering = RenderingConfig.from_project_config(config, env={})
    rendering.figures_dir = str(directory / "figures")
    tex = directory / "source-only.tex"
    if tex.exists() or tex.is_symlink():
        raise ValueError("source PDF projection requires a fresh raw TeX output")
    command = build_pandoc_tex_command(rendering, source, tex, source_dir)
    sdk_reader = SnapshotReader(sdk.parent)
    filter_bindings = []
    for index in _lua_indices(command, sdk, source, tex, crossref_path):
        original = Path(command[index])
        held = sdk_reader.read(original.relative_to(sdk.parent).as_posix(), max_bytes=4 * 1024 * 1024)
        if owner is not None and held.content != owner.source.reference.read(held.relative):
            raise ValueError("installed PDF Lua operand differs from independently admitted Source")
        target = directory / "filters" / original.name
        atomic_write_bytes_confined(root, target, held.content, mode=0o600)
        snapshots.append((target, held.content))
        command[index] = str(target)
        filter_bindings.append(
            {"original_path": str(original), "path": target.relative_to(root).as_posix(), "sha256": held.sha256}
        )
    crossref_filter = None
    if source_scope is None:
        process = native_tool_record(
            root,
            directory,
            "pandoc",
            command[1:],
            env=env,
            deadline=phase,
            run_id=run_id,
            purpose="source-only-pdf-projection",
        )
        custody_blockers = ["source PDF projection has no genuine nested Crossref child-role nomination"]
    else:
        from infrastructure.reporting.native_crossref_pair import parent_observation
        from infrastructure.reporting.native_crossref_pandoc import source_crossref_pandoc
        from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime

        runtime = CitationRuntime(root, directory / "crossref-owner", env=env, deadline=deadline, run_id=run_id)
        actual, crossref_filter = source_crossref_pandoc(
            runtime,
            source_scope,
            command[1:],
            "source-only-pdf-projection",
            output_format="latex",
            input_paths=tuple(path for path, _ in snapshots),
            output_paths=(tex,),
            phase_deadline=phase,
        )
        process = {
            "artifact": runtime.tools[-1],
            "exit_code": actual["exit_code"],
            "original_exit_code": actual["original_exit_code"],
        }
        custody_blockers = list(parent_observation(crossref_filter, SnapshotReader(root))["blockers"])
    receipt = json.loads(SnapshotReader(root).read(process["artifact"]["path"]).content)
    version_receipt = json.loads(SnapshotReader(root).read(version["artifact"]["path"]).content)
    if any(row["original_exit_code"] != 0 or row["exit_code"] != 0 for row in (receipt, version_receipt)):
        raise ValueError("actual source writer or cross-reference version failed")
    output_reader = SnapshotReader(root)
    text = output_reader.read(tex.relative_to(root).as_posix()).content.decode()
    options = _rendering_options(config)
    metadata = config.get("metadata", {})
    text = postprocess_latex(
        text,
        language=str(metadata.get("language", "en")),
        figure_height_fraction=options["figure_height_fraction"],
        front_matter_figure_height_fraction=options["front_matter_figure_height_fraction"],
    )
    text, cover, bookends = project_pdf_preamble(
        text,
        source_dir,
        inputs,
        output_reader,
        source_scope=source_scope,
        link_color=rendering.link_color,
        deadline=phase,
    )
    text = inject_bibliography(
        text,
        bool(inputs.bibliographies),
        ",".join(Path(path).stem for path, _ in inputs.bibliographies),
        before_end_transmission=bookends,
    )
    text, _ = fix_starred_section_nameref_labels(text)
    projected = directory / "source-reference.tex"
    atomic_write_bytes_confined(root, projected, text.encode(), mode=0o600)
    blockers = list(inputs.blockers)
    if re.search(r"\\includegraphics\b", text):
        blockers.append(FIGURE_INPUT_REQUIRED)
    # The source-owned postprocessor emits one deterministic PDF trailer-ID
    # special. Admit only that exact generated form; other specials retain the
    # dynamic-scope blocker and never disappear from the source ledger.
    scope_text = re.sub(r"(?m)^\\special\{pdf:trailerid \[ <([0-9a-f]{32})> <\1> \]\}\s*$", "", text)
    if re.search(r"\\(?:input|include|openin|openout|read|write|catcode|special)\b", scope_text):
        blockers.append("source TeX external or dynamic scope requires explicit consumed-input admission")
    if any(path.read_bytes() != content for path, content in snapshots):
        raise ValueError("frozen source projection inputs changed during execution")
    crossref_after = read_bytes_confined(crossref_path.parent, crossref_path, max_bytes=512 * 1024 * 1024)
    if crossref_after != crossref_bytes:
        raise ValueError("actual source cross-reference executable changed during execution")
    projection = {
        "schema_version": "template-native-source-pdf-projection-v2",
        "source_scope": source_scope,
        "cover_input": cover,
        "crossref_filter": crossref_filter,
        "custody_blockers": custody_blockers,
        "pandoc_arguments": receipt["command"][1:],
        "source_tex": {
            "path": projected.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
        },
        "markdown": {"path": source.relative_to(root).as_posix(), "sha256": hashlib.sha256(inputs.content).hexdigest()},
        "source_inputs": [
            {"path": path, "sha256": hashlib.sha256(content).hexdigest()}
            for path, content in (
                *inputs.sources,
                inputs.config,
                *((inputs.preamble,) if inputs.preamble else ()),
                *inputs.bibliographies,
            )
        ],
        "filters": filter_bindings,
        "crossref": {
            "original_path": str(crossref_path),
            "sha256": hashlib.sha256(crossref_bytes).hexdigest(),
            "size_bytes": len(crossref_bytes),
            "observation_before": {
                "sha256": hashlib.sha256(crossref_bytes).hexdigest(),
                "size_bytes": len(crossref_bytes),
            },
            "observation_after": {
                "sha256": hashlib.sha256(crossref_after).hexdigest(),
                "size_bytes": len(crossref_after),
            },
            "retention_policy": (
                "original process/tool byte metadata under enclosing source/SDK custody; "
                "executable bytes are not redistributed"
            ),
        },
        "tool_artifacts": [version["artifact"], process["artifact"]],
        "execution_budget_seconds": phase - started,
        "blockers": blockers,
        "status": "blocked" if blockers else "projected",
    }
    if owner is not None:
        verify_pdf_projection_data(
            projection,
            inputs,
            output_reader,
            producer_root=root,
            sdk=sdk,
            relative=directory.relative_to(root),
            read_source=owner.source.reference.read,
            linux=platform.system() == "Linux",
        )
    if not sdk_reader.unchanged() or not output_reader.unchanged():
        raise ValueError("source PDF installed filters or raw output changed during projection")
    projection["elapsed_seconds"] = pdf_reference_elapsed(started, time.monotonic(), phase)
    return projection
