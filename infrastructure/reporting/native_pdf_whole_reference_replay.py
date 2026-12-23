"""Original whole-PDF native custody and fresh current full-reference replay.

An externally held original operation supplies authority. Reference equality
does not discharge unsupported Source nodes, scientific values or controls.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
import math
from pathlib import Path
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool
from infrastructure.reporting.native_format_joint_source import require_native_operation
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_format_pdf_whole_reference import observe_pdf_whole_reference
from infrastructure.reporting.native_pdf_reference_figures import verify_pdf_reference_figures
from infrastructure.reporting.native_pdf_citation_runtime import (
    dependency_identity,
    require_uncited_aux,
    require_uncited_source,
)
from infrastructure.reporting.native_tool_producer import current_native_producer_operation
from infrastructure.reporting.native_tool_replay import authenticate_original_native_artifact
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader


def _dependencies(
    original: dict[str, Any], current: dict[str, Any], reader: SnapshotReader, current_reader: SnapshotReader
) -> None:
    for raw, owner in ((original, reader), (current, current_reader)):
        if (
            raw["schema_version"] != "template-native-citation-dependency-observation-v1"
            or raw["phase"] != "fresh-reference-after-discovery"
            or raw["before"] != raw["after"]
            or raw["style_before"] != raw["style_after"]
            or raw["dependency_identity"] != dependency_identity(raw["before"])
            or len(raw["retained"]) != len(raw["before"]) + 1
        ):
            raise ValueError("whole PDF original/current dependency/FLS custody differs")
        for retained, observed in zip(raw["retained"], [*raw["before"], raw["style_before"]], strict=True):
            if {key: retained[key] for key in ("path", "name", "sha256", "bytes")} != observed:
                raise ValueError("whole PDF retained dependency census differs from actual observation")
            content = _file(retained["artifact"], owner)
            if content.sha256 != observed["sha256"] or len(content.content) != observed["bytes"]:
                raise ValueError("whole PDF retained package/font bytes changed")
    if original["dependency_identity"] != current["dependency_identity"] or dependency_identity(
        [original["style_before"]]
    ) != dependency_identity([current["style_before"]]):
        raise ValueError("whole PDF independently current package/font/style bytes differ from original")


def _verify_graphic_inputs(reference: dict[str, Any], cwd: Path, reader: SnapshotReader, *, deadline: float) -> None:
    """Bind every private image and its relocated TeX to all original job processes."""
    expected: list[dict[str, Any]] = []
    for binding in [reference["tex"], *(entry["compiled"] for entry in reference["graphic_artifacts"])]:
        remaining(deadline)
        body = _file(binding, reader)
        name = body.path.name
        expected.append({"name": name, "path": str(cwd / name), "sha256": body.sha256, "bytes": len(body.content)})
    expected.sort(key=lambda row: row["name"])
    for process in reference["tool_artifacts"]:
        remaining(deadline)
        tool = _file(process, reader).json_object()
        before = tool["input_observations_before"]
        graphics = [row for row in before if row["name"] == "oracle.tex" or row["name"].lower().endswith(".png")]
        if (
            tool["cwd"] != str(cwd)
            or before != tool["input_observations_after"]
            or sorted(graphics, key=lambda row: row["name"]) != expected
        ):
            raise ValueError("whole PDF compiler graphic observations differ from authenticated inputs")


def _final_auxiliary(reference: dict[str, Any], reader: SnapshotReader) -> ArtifactSnapshot:
    """Bind the retained final AUX to this compiler's observation, with or without BibTeX."""
    final = _file(reference["aux"], reader)
    diagnostic = reference["dependency_custody"]["diagnostic_outputs"]["aux"]
    if diagnostic != {"sha256": final.sha256, "bytes": len(final.content)} or type(diagnostic["bytes"]) is not int:
        raise ValueError("whole PDF final auxiliary differs from the compiler observation")
    return final


def _uncited_auxiliaries(
    reference: dict[str, Any], reader: SnapshotReader, databases: tuple[str, ...]
) -> tuple[str, ...]:
    """Reopen both first passes and the final aux, including the next real tool's observations."""
    custody = reference["dependency_custody"]
    passes = custody.get("uncited_first_pass")
    if not isinstance(passes, dict) or set(passes) != {"discovery", "reference"}:
        raise ValueError("whole PDF omitted its exact citation-free first-pass auxiliary pair")
    final = _final_auxiliary(reference, reader)
    require_uncited_aux(final.content, databases)
    digests = [final.sha256]
    offset = int("math_trace_pdf" in reference)
    for phase, index in (("discovery", 1), ("reference", 6 + offset)):
        held = _file(passes[phase], reader)
        require_uncited_aux(held.content, databases)
        name = f"{phase}-first-pass.aux"
        binding = reference["tool_artifacts"][index]
        process = _file(binding, reader).json_object()
        observation = {
            "path": str(Path(process["cwd"]) / name),
            "name": name,
            "sha256": held.sha256,
            "bytes": len(held.content),
        }
        if (
            process["purpose"] != f"{phase}-02-xelatex"
            or Path(binding["path"]).with_name(name) != Path(held.relative)
            or Path(held.relative).with_name("oracle.aux") != Path(final.relative)
            or process["input_observations_before"] != process["input_observations_after"]
            or [row for row in process["input_observations_before"] if row["name"] == name] != [observation]
        ):
            raise ValueError("whole PDF citation-free first-pass auxiliary differs from actual tool evidence")
        digests.append(held.sha256)
    if digests[1] != digests[2]:
        raise ValueError("whole PDF fresh citation-free first-pass auxiliary differs from discovery")
    return tuple(digests)


def _verify_trace_inputs(
    job: dict[str, Any], reader: SnapshotReader, bindings: tuple[dict[str, Any], ...], *, deadline: float
) -> None:
    """Prove both backend invocations used the same marked shipout, in both passes."""
    from infrastructure.reporting.native_format_pdf_positions import source_math_positions_from_aux
    from infrastructure.reporting.native_pdf_math_trace import math_position_xdv

    if ("math_trace_pdf" in job) != bool(bindings):
        raise ValueError("math trace presence differs from the reconstructed math ledger")
    if not bindings:
        return
    aux = _file(job["aux"], reader)
    positions = source_math_positions_from_aux(aux.content, bindings)
    mcids = tuple(row["mcid"] for row in positions)
    tools = {_file(binding, reader).json_object()["purpose"]: binding for binding in job["tool_artifacts"]}

    def consumed(purpose: str, name: str) -> bytes:
        tool = _file(tools[purpose], reader).json_object()
        inputs = tool["consumed_input_artifacts"]
        if len(inputs) != 1:
            raise ValueError("math trace requires the exact backend input")
        held = _file(inputs[0]["artifact"], reader)
        observation = {
            "name": name,
            "path": str(Path(tool["cwd"]) / name),
            "sha256": held.sha256,
            "bytes": len(held.content),
        }
        if (
            inputs[0]["observation"] != observation
            or Path(held.relative) != Path(aux.relative).with_name(f"consumed-{purpose}-00.input")
            or tool["input_observations_before"] != tool["input_observations_after"]
            or tool["input_observations_before"].count(observation) != 1
        ):
            raise ValueError("math trace backend differs from its retained XDV")
        return held.content

    for phase in ("discovery", "reference"):
        source = consumed(f"{phase}-math-trace", "oracle.xdv")
        visual = consumed(f"{phase}-native-backend", "oracle.position.xdv")
        if visual != math_position_xdv(source, mcids, deadline=deadline):
            raise ValueError("math trace position backend changed the recorded shipout")


def _verify_math_rows(name: str, retained: object, observed: Sequence[dict[str, Any]]) -> None:
    """Compare rows in order, preserving JSON types and bounding allocations to one row."""
    from infrastructure.core.pipeline.fingerprints import canonical_digest

    if (
        not isinstance(retained, list)
        or len(retained) != len(observed)
        or any(
            canonical_digest(actual) != canonical_digest(expected)
            for actual, expected in zip(retained, observed, strict=True)
        )
    ):
        raise ValueError(f"whole PDF recorded {name} differs from actual source occurrences")


def _verify_math_ledger(original: dict[str, Any], current: dict[str, Any]) -> None:
    """Require fresh shipout coordinates and logical pages for every retained occurrence."""
    _verify_math_rows("math_bindings", original.get("math_bindings"), current["math_bindings"])
    # A blocked projection can stop before shipout, leaving both ledgers without positions.
    if "math_positions" in current:
        _verify_math_rows("math_positions", original.get("math_positions"), current["math_positions"])
    elif "math_positions" in original:
        raise ValueError("whole PDF original has math_positions without a current shipout")


def _verify_source_math_records(reference: dict[str, Any], reader: SnapshotReader, *, deadline: float) -> None:
    """Rebuild every position and tagged paint from the admitted compiler products."""
    from infrastructure.reporting.native_format_pdf_positions import (
        source_math_paint_from_pdf,
        source_math_positions_from_aux,
    )

    bindings = tuple(reference["math_bindings"])
    job = reference["references"]["instrumented"]
    aux = _file(job["aux"], reader).content
    position_pdf = _file(job["pdf"], reader)
    paint_pdf = _file(job["math_trace_pdf"], reader) if bindings else position_pdf
    if bindings and Path(paint_pdf.relative) != Path(position_pdf.relative).with_name("oracle.trace.pdf"):
        raise ValueError("math trace was not produced beside the instrumented reference")
    paint = source_math_paint_from_pdf(
        paint_pdf.content, bindings, position_pdf=position_pdf.content if bindings else None, deadline=deadline
    )
    _verify_math_rows("math_positions", reference.get("math_positions"), source_math_positions_from_aux(aux, bindings))
    _verify_math_rows("math_paint", reference.get("math_paint"), paint)


def _compile_tools(
    original: dict[str, Any],
    current: dict[str, Any],
    reader: SnapshotReader,
    current_reader: SnapshotReader,
    *,
    run_id: str,
    current_run_id: str,
    source_ast: bytes,
    databases: tuple[str, ...],
    deadline: float,
    math_bindings: tuple[dict[str, Any], ...] = (),
) -> None:
    remaining(deadline)
    uncited = "uncited_first_pass" in current["dependency_custody"]
    outputs = {"tex", "aux", "log", "fls", "pdf"}
    if not uncited:
        outputs.update(("bbl", "blg"))
    for row in (original, current):
        custody = row["dependency_custody"]
        if ("uncited_first_pass" in custody) != uncited or set(custody["diagnostic_outputs"]) != outputs:
            raise ValueError("whole PDF original/current bibliography applicability or outputs differ")
    xelatex = [
        "-fmt=xelatex",
        "-progname=xelatex",
        "-no-pdf",
        "-recorder",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-no-shell-escape",
        "oracle.tex",
    ]
    expected = []
    for phase in ("discovery", "reference"):
        chain = ("xelatex",) * 3 if uncited else ("xelatex", "bibtex", "xelatex", "xelatex", "xelatex")
        for ordinal, tool in enumerate(chain, 1):
            expected.append((tool, f"{phase}-{ordinal:02d}-{tool}", xelatex if tool == "xelatex" else ["oracle"]))
        backend_input = "oracle.xdv"
        if math_bindings:
            expected.append(
                (
                    "xdvipdfmx",
                    phase + "-math-trace",
                    ["--kpathsea-debug=4", "-vv", "-o", "oracle.trace.pdf", backend_input],
                )
            )
            backend_input = "oracle.position.xdv"
        expected.append(
            ("xdvipdfmx", phase + "-native-backend", ["--kpathsea-debug=4", "-vv", "-o", "oracle.pdf", backend_input])
        )
        if phase == "discovery":
            expected.append(("kpsewhich", "style-resolution", ["plainnat.bst"]))
    if len(original["tool_artifacts"]) != len(expected) or len(current["tool_artifacts"]) != len(expected):
        raise ValueError("whole PDF reference lacks its complete actual compile/backend/style process cohort")
    for binding, fresh, (tool, purpose, arguments) in zip(
        original["tool_artifacts"], current["tool_artifacts"], expected, strict=True
    ):
        actual = _tool(binding, reader, run_id, tool, purpose, arguments)
        new = _file(fresh, current_reader).json_object()
        if (
            new["run_id"] != current_run_id
            or new["command"][1:] != arguments
            or any(actual[key] != new[key] for key in ("tool", "purpose", "executable", "executable_sha256"))
            or new["exit_code"] != 0
            or new["original_exit_code"] != 0
            or new["timed_out"] is not False
            or new["custody_refused"] is not False
            or new["diagnostic"] != ""
        ):
            raise ValueError("whole PDF current reference differs from its exact tool cohort or successful outcome")
    _verify_trace_inputs(original, reader, math_bindings, deadline=deadline)
    _verify_trace_inputs(current, current_reader, math_bindings, deadline=deadline)
    if uncited:
        require_uncited_source(source_ast, deadline=deadline)
        held = _uncited_auxiliaries(original, reader, databases)
        if held != _uncited_auxiliaries(current, current_reader, databases):
            raise ValueError("whole PDF original/current citation-free auxiliaries differ")
    remaining(deadline)


def _raster(
    original: dict[str, Any],
    current: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    original_directory: Path,
) -> None:
    held = original["raster"]
    fresh = current["raster"]
    if set(held) != {"dpi", "input_artifact", "rasters", "tool_artifacts"} or held["dpi"] != 150:
        raise ValueError("whole PDF reference raster omitted its complete native input/page/tool witness")
    consumed = _file(held["input_artifact"], reader)
    if consumed.content != _file(original["pdf"], reader).content or len(held["tool_artifacts"]) != 2:
        raise ValueError("whole PDF reference raster consumed another original PDF")
    if [{"path": row["path"], "sha256": row["sha256"]} for row in held["rasters"]] != original["rasters"]:
        raise ValueError("whole PDF complete raster identities differ")
    for binding, fresh_binding, (tool, purpose, arguments) in zip(
        held["tool_artifacts"],
        fresh["tool_artifacts"],
        (
            (
                "pdftoppm",
                "raster-0000",
                [
                    "-r",
                    "150",
                    "-png",
                    str(original_directory / "input-0000.pdf"),
                    str(original_directory / "raster-0000"),
                ],
            ),
            ("pdffonts", "fonts-0000", [str(original_directory / "input-0000.pdf")]),
        ),
        strict=True,
    ):
        actual = _tool(binding, reader, run_id, tool, purpose, arguments)
        current_tool = _file(fresh_binding, reader).json_object()
        if any(actual[key] != current_tool[key] for key in ("executable", "executable_sha256")):
            raise ValueError("whole PDF raster current independently nominated executable differs")


def _reference_timing(
    original: dict[str, Any],
    version: dict[str, Any],
    parser: dict[str, Any],
    version_process: dict[str, Any],
    parser_process: dict[str, Any],
) -> None:
    """Join both retained budgets to the same original tool phase, never the current host clock."""
    from infrastructure.reporting.native_format_pdf_projection import PDF_REFERENCE_CEILING_SECONDS

    def number(value: Any) -> float:
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("nonfinite PDF phase measurement")
        return float(value)

    def times(receipt: dict[str, Any]) -> tuple[float, float]:
        budget = number(receipt.get("execution_budget_seconds"))
        elapsed = number(receipt.get("elapsed_seconds"))
        if not 0 <= elapsed < budget <= PDF_REFERENCE_CEILING_SECONDS:
            raise ValueError("PDF phase exceeded its retained budget")
        return budget, elapsed

    from infrastructure.reporting.native_tool_replay import _stamp

    def require_interval(tool: dict[str, Any], process: dict[str, Any], start: float, finish: float) -> None:
        begin = _stamp(process.get("operation_begin"))
        stop = _stamp(process.get("operation_end"))
        expiry = number(tool.get("original_deadline_monotonic"))
        if (
            expiry != number(process.get("original_deadline_monotonic"))
            or not 0 < expiry <= end
            or not start <= begin <= stop <= finish
            or stop >= expiry
        ):
            raise ValueError("PDF reference tool outside the retained phase")

    whole, duration = times(original)
    projection, part = times(original["projection"])
    end = number(parser.get("caller_deadline_monotonic"))
    if (
        projection > whole
        or whole - duration > projection - part
        or end != number(version.get("caller_deadline_monotonic"))
    ):
        raise ValueError("PDF projection differs from the enclosing reference phase")
    transition = end - projection + part
    require_interval(version, version_process, end - projection, transition)
    require_interval(parser, parser_process, transition, end - whole + duration)


def _projection_launcher(projection: dict[str, Any], reader: SnapshotReader, root_label: Path) -> str:
    """Resolve the actual Pandoc operand after enclosing filter admission."""
    from infrastructure.reporting.native_crossref_pair import parent_launcher_binding, parent_observation

    parent = parent_observation(projection["crossref_filter"], reader)
    launcher = _file(parent_launcher_binding(parent), reader)
    operand = str(root_label / launcher.relative)
    args = projection["pandoc_arguments"]
    if not isinstance(args, list) or args.count("--filter") != 1:
        raise ValueError("whole PDF projection expected one Crossref filter")
    index = args.index("--filter") + 1
    if index >= len(args) or args[index] != operand:
        raise ValueError("whole PDF projection differs from its authenticated parent launcher")
    return operand


def replay_whole_pdf_reference(
    root: Path,
    directory: Path,
    scope: str,
    original_binding: dict[str, str],
    inputs: PDFSourceInputs,
    current_ast: bytes,
    reader: SnapshotReader,
    *,
    run_id: str,
    env: dict[str, str],
    deadline: float,
) -> tuple[dict[str, Any], SnapshotReader]:
    """Recompile every page and keep this distinct live reader through the controls."""
    operation = require_native_operation(reader)
    owner = current_native_producer_operation()
    if (
        deadline != operation.deadline
        or owner is None
        or owner.source is not operation.source
        or owner.run_id != operation.source.bindings.run_id
        or owner.deadline != deadline
        or reader.native_producer_operation is not None
    ):
        raise ValueError("whole PDF replay needs separate genuine original and live current Source ownership")
    owner.verify(reader, run_id=owner.run_id, deadline=deadline)
    authority = authenticate_original_native_artifact(
        original_binding,
        reader,
        run_id=run_id,
        required_sdk_modules=(
            "reporting/native_format_pdf_whole_reference.py",
            "reporting/native_format_pdf_projection.py",
            "reporting/native_format_pdf_positions.py",
            "reporting/native_pdf_math_trace.py",
            "reporting/native_pdf_reference_figures.py",
            "reporting/native_pdf_reference_cover.py",
            "reporting/native_format_scientific_pdf_observer.py",
            "reporting/native_tool_process.py",
            "reporting/native_pdf_whole_semantic_references.py",
            "reporting/native_pdf_crossref_roles.py",
            "reporting/native_pdf_citations.py",
            "reporting/native_pdf_citation_runtime.py",
            "reporting/native_pdf_citation_replay.py",
            "reporting/native_scientific_reference_replay.py",
            "reporting/native_scientific_reference_reproduction.py",
        ),
    )
    original = authority["event"].json_object()
    if (
        original["schema_version"] != "template-native-whole-source-pdf-reference-v3"
        or original["run_id"] != run_id
        or original["source_scope"] != scope
        or original["sdk_context"] != authority["source"]
        or _file(original["source_ast"], reader).content != current_ast
    ):
        raise ValueError("whole PDF reference differs from actual complete current Source AST")
    current_reader = SnapshotReader(root, native_operation=operation, native_producer_operation=owner)
    current = observe_pdf_whole_reference(
        root,
        directory,
        inputs,
        current_ast,
        env=env,
        deadline=deadline,
        run_id=owner.run_id,
        sdk_context=json.loads(operation.source.descriptor(scope, deadline=deadline)),
        source_scope=scope,
        declared_tex_dependencies=tuple(
            {"texmf_relative": row["texmf_relative"], "artifact": row["declared_artifact"]}
            for row in original.get("declared_tex_dependencies", ())
        ),
    )
    # Every original path is a label. The current rerun reads only current
    # admitted Source and portable retained dependency/input bytes.
    old_projection, new_projection = original["projection"], current["projection"]
    if len(original["implementation"]) != len(current["implementation"]):
        raise ValueError("whole PDF complete retained Source implementation roster differs")
    for retained, actual in zip(original["implementation"], current["implementation"], strict=True):
        if (
            set(retained) != {"original_path", "sha256", "artifact"}
            or Path(retained["original_path"]).name != Path(actual["original_path"]).name
            or retained["sha256"] != actual["sha256"]
            or _file(retained["artifact"], reader).sha256 != retained["sha256"]
        ):
            raise ValueError("whole PDF original retained helper bytes differ from genuine current Source")
    for field in ("source_inputs", "cover_input", "blockers", "custody_blockers", "source_scope"):
        if old_projection[field] != new_projection[field]:
            raise ValueError("whole PDF original/current complete Source projection differs")
    old_markdown = _file(old_projection["markdown"], reader)
    if (
        old_markdown.content != inputs.content
        or _file(new_projection["markdown"], current_reader).content != inputs.content
    ):
        raise ValueError("whole PDF projection consumed different complete reconstructed Markdown")
    original_root = Path(authority["source"]["current_mirror"]["root"])
    original_directory = original_root / Path(original_binding["path"]).parent
    original_parser = _tool(
        original["source_ast_parser_artifact"],
        reader,
        run_id,
        "pandoc",
        "whole-reference-original-source-ast",
        [
            str(original_root / old_projection["markdown"]["path"]),
            "--from=markdown+tex_math_dollars+raw_tex+header_attributes",
            "--to=json",
        ],
    )
    if original_parser["stdout"].encode() != current_ast:
        raise ValueError("whole PDF original actual parser stdout differs from current complete Source")
    if len(old_projection["tool_artifacts"]) != 2 or len(new_projection["tool_artifacts"]) != 2:
        raise ValueError("whole PDF projection omitted its actual Crossref/Pandoc cohort")
    version = _tool(
        old_projection["tool_artifacts"][0], reader, run_id, "pandoc-crossref", "source-crossref-version", ["--version"]
    )

    from infrastructure.reporting.native_crossref_replay import CrossrefFilterReaderOperation
    from infrastructure.reporting.native_format_pdf_projection import verify_pdf_projection_data

    _reference_timing(
        original,
        version,
        original_parser,
        _file(version["native_process_artifact"], reader).json_object(),
        _file(original_parser["native_process_artifact"], reader).json_object(),
    )

    crossref = CrossrefFilterReaderOperation(
        operation.source, old_projection["crossref_filter"], reader, scope=scope, run_id=run_id, deadline=deadline
    ).replay()
    if old_projection["custody_blockers"] != crossref["blockers"]:
        raise ValueError("whole PDF projection omitted an authenticated Crossref residual")
    host = reader.read(operation.originals[scope].process_relative).json_object()["host_before"]
    verify_pdf_projection_data(
        old_projection,
        inputs,
        reader,
        producer_root=original_root,
        sdk=Path(authority["source"]["selected_sdk"]["package_root"]),
        relative=Path(original_binding["path"]).parent / "projection",
        read_source=operation.source.reference.read,
        linux=host["system"] == "Linux",
    )
    old_arguments = old_projection["pandoc_arguments"]
    current_arguments = new_projection["pandoc_arguments"]
    old_wrapper = _projection_launcher(old_projection, reader, original_root)
    new_wrapper = _projection_launcher(new_projection, current_reader, root)
    old_projection_directory = original_directory / "projection"
    new_projection_directory = directory / "projection"
    normalized = [
        old_wrapper
        if argument == new_wrapper
        else argument.replace(str(new_projection_directory), str(old_projection_directory))
        for argument in current_arguments
    ]
    if normalized != old_arguments:
        raise ValueError("whole PDF original Source-selected writer argv differs from fresh current Source")
    _tool(old_projection["tool_artifacts"][1], reader, run_id, "pandoc", "source-only-pdf-projection", old_arguments)
    _verify_math_ledger(original, current)
    if (
        _file(old_projection["source_tex"], reader).content
        != _file(new_projection["source_tex"], current_reader).content
        or original["figure_inputs"] != current["figure_inputs"]
        or original["raw_source_obligations"] != current["raw_source_obligations"]
        or original["blockers"] != current["blockers"]
    ):
        raise ValueError("whole PDF exact Source TeX/math/raw obligation reconstruction differs")
    parity = {}
    old_refs, new_refs = original.get("references", {}), current.get("references", {})
    if set(old_refs) != set(new_refs):
        raise ValueError("whole PDF complete original/current reference cohort differs")
    for label in ("uninstrumented", "instrumented"):
        if label not in old_refs:
            continue
        old, fresh = old_refs[label], new_refs[label]
        _dependencies(old["dependency_custody"], fresh["dependency_custody"], reader, current_reader)
        for job, cwd, relative, held in (
            (old, original_directory / label, Path(original_binding["path"]).parent / label, reader),
            (fresh, directory / label, directory.relative_to(root) / label, current_reader),
        ):
            if Path(_final_auxiliary(job, held).relative) != relative / "oracle.aux":
                raise ValueError("whole PDF final auxiliary belongs to another reference job")
            artifacts = verify_pdf_reference_figures(
                current["figure_inputs"],
                job["dependency_custody"],
                cwd,
                relative,
                held,
                deadline=deadline,
                cover=new_projection["cover_input"],
            )
            if job["graphic_artifacts"] != artifacts:
                raise ValueError("whole PDF projected and job-local graphic bindings differ")
            if artifacts:
                _verify_graphic_inputs(job, cwd, held, deadline=deadline)
        _compile_tools(
            old,
            fresh,
            reader,
            current_reader,
            run_id=run_id,
            current_run_id=owner.run_id,
            source_ast=current_ast,
            databases=tuple(Path(path).stem for path, _ in inputs.bibliographies),
            math_bindings=tuple(current["math_bindings"]) if label == "instrumented" else (),
            deadline=deadline,
        )
        if "raster" not in old or "raster" not in fresh:
            raise ValueError("whole PDF compiled reference lacks a complete original/current native raster")
        if current["figure_inputs"] or new_projection["cover_input"] is not None:
            retained_tex = _file(old["tex"], reader)
            fresh_tex = _file(fresh["tex"], current_reader)
            if (
                Path(retained_tex.relative) != Path(original_binding["path"]).parent / label / "oracle.tex"
                or fresh_tex.path != directory / label / "oracle.tex"
                or retained_tex.content != fresh_tex.content
            ):
                raise ValueError("whole PDF private graphic operands differ in the compiled TeX")
        _raster(old, fresh, reader, run_id=run_id, original_directory=original_directory / label)
        parity[label] = inspect_pdf_reference_parity(
            _file(old["pdf"], reader).content,
            _file(fresh["pdf"], current_reader).content,
            tuple(_file(binding, reader).content for binding in old["rasters"]),
            tuple(_file(binding, current_reader).content for binding in fresh["rasters"]),
            deadline=deadline,
        )
        if parity[label]["status"] != "pass":
            raise ValueError("whole PDF current independently reproduced reference differs on native pages")
    noninterference = None
    if set(old_refs) == {"uninstrumented", "instrumented"}:
        _verify_source_math_records(original, reader, deadline=deadline)
        noninterference = inspect_pdf_reference_parity(
            _file(old_refs["instrumented"]["pdf"], reader).content,
            _file(old_refs["uninstrumented"]["pdf"], reader).content,
            tuple(_file(binding, reader).content for binding in old_refs["instrumented"]["rasters"]),
            tuple(_file(binding, reader).content for binding in old_refs["uninstrumented"]["rasters"]),
            deadline=deadline,
        )
        if original["instrumentation_noninterference"] != noninterference:
            raise ValueError("whole PDF retained original instrumentation parity differs from actual native bytes")
    from infrastructure.reporting.native_pdf_whole_semantic_references import replay_whole_pdf_semantic_references

    semantic_replay = replay_whole_pdf_semantic_references(
        inputs,
        current_ast,
        original,
        current,
        reader,
        current_reader,
        scope=scope,
        original_run_id=run_id,
        current_run_id=owner.run_id,
        original_root=original_root,
        current_root=root,
        original_directory=original_directory,
        current_directory=directory,
        deadline=deadline,
    )
    owner.verify(current_reader, run_id=owner.run_id, deadline=deadline)
    operation.verify(reader)
    if not current_reader.unchanged():
        raise ValueError("whole PDF independently compiled reference changed before control selection")
    remaining(deadline)
    result = {
        "schema_version": "template-native-whole-pdf-current-reproduction-v1",
        "original_run_id": run_id,
        "current_run_id": owner.run_id,
        "current_reference": current,
        "every_page_reproduction": parity,
        "original_instrumentation_noninterference": noninterference,
        "original_blockers": original["blockers"],
        "semantic_reproduction": semantic_replay,
        "status": (
            "reproduced"
            if noninterference is not None
            and noninterference["status"] == "pass"
            and current.get("component_status") == original.get("component_status") == "pass"
            and semantic_replay["status"] == "reproduced"
            and not semantic_replay["blockers"]
            and not original["blockers"]
            else "blocked"
        ),
    }
    return result, current_reader
