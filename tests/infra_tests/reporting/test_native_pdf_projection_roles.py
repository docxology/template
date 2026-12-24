"""Pure projection role checks. These fixtures never grant native observation authority."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from infrastructure.rendering import combined_native_commands
from infrastructure.rendering._pandoc_filters import formalism_filter_args
from infrastructure.rendering.combined_native_commands import pdf_combined_command
from infrastructure.reporting.native_crossref_pair import PARENT_SCHEMA
from infrastructure.reporting.native_format_pdf_projection import _lua_indices, verify_pdf_projection_data
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SDK = Path(combined_native_commands.__file__).absolute().parents[1]
NAMES = ("formalism.lua", "_table_header_breaks.lua")
PREVIOUS = Path("/previous/mirror")
ORIGINAL_SDK = Path("/previous/sdk/infrastructure")
LEAF = Path("tests/whole-reference/projection")
WRITER = "source-only-pdf-projection"


def test_real_combined_writer_has_two_ordered_lua_roles_and_one_explicit_output(tmp_path: Path) -> None:
    source = tmp_path / "source-only.md"
    tex = tmp_path / "source-only.tex"
    crossref = tmp_path / "pandoc-crossref"
    crossref.write_bytes(b"identity only")
    args = pdf_combined_command("pandoc", source, tex, tmp_path, tmp_path, None, formalism_filter_args(), str(crossref))
    first, second = _lua_indices(args, SDK, source, tex, crossref.resolve())
    assert [args[first], args[second]] == [str(SDK / "rendering" / name) for name in NAMES]
    assert args[first + 1] == "--metadata=template-latex-table-headers:true"
    swapped = args.copy()
    swapped[first], swapped[second] = swapped[second], swapped[first]
    for changed in (
        swapped,
        args[: second - 1] + args[second + 1 :],
        args[:second] + [args[first]] + args[second + 1 :],
        args[:first] + [str(tmp_path / NAMES[0])] + args[first + 1 :],
        args[: first + 1] + args[first + 2 :],
        [*args, "--filter", str(crossref)],
        [*args[:4], "--lua-filter=extra.lua", *args[4:]],
        [*args[:4], "-o", str(tex), *args[4:]],
    ):
        with pytest.raises(ValueError, match="ordered Lua"):
            _lua_indices(changed, SDK, source, tex, crossref.resolve())


def _projection(root: Path, change: str) -> tuple[PDFSourceInputs, dict[str, Any]]:
    def retain(name: str, value: Any) -> dict[str, str]:
        path = root / LEAF / name
        path.parent.mkdir(parents=True, exist_ok=True)
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        path.write_bytes(data)
        return {"path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(data).hexdigest()}

    inputs = PDFSourceInputs(b"# Source", (), ("config.yaml", b"{}"), None, (), ())
    selected = [retain("source/config.yaml", inputs.config[1]), retain("source/source-only.md", inputs.content)]
    markdown = selected[-1]
    filters = []
    for name in NAMES:
        data = (SDK / "rendering" / name).read_bytes()
        if change == "changed-source" and name == NAMES[1]:
            data += b"\n"
        selected.append(retain("filters/" + name, data))
        filters.append({"original_path": str(ORIGINAL_SDK / "rendering" / name), **selected[-1]})
    pair_launcher = retain("pair-launcher", b"paired")
    child_launcher = retain("child-launcher", b"single")
    directory = PREVIOUS / LEAF
    tex = directory / "source-only.tex"
    raw = b"raw writer output"
    retain(tex.name, raw)
    command = pdf_combined_command(
        "pandoc",
        directory / "source/source-only.md",
        tex,
        directory / "source",
        directory / "figures",
        {},
        ["--lua-filter", str(directory / "filters" / NAMES[0])],
        str(PREVIOUS / pair_launcher["path"]),
    )
    command[-3] = str(directory / "filters" / NAMES[1])
    portable = change.startswith("unpaired")
    if portable:
        command[-1] = str(PREVIOUS / child_launcher["path"])
    if change == "leg-launcher":
        command[-1] = str(PREVIOUS / child_launcher["path"])
    if change == "leg-input":
        command[-3] = command[-6]
    consumed = [
        {
            "observation": {"path": str(PREVIOUS / item["path"]), "sha256": item["sha256"]},
            "artifact": retain(f"consumed-{index:02d}.input", (root / item["path"]).read_bytes()),
        }
        for index, item in enumerate(selected)
    ]
    if change in ("input-copy", "unpaired-input-copy"):
        consumed[-1]["artifact"] = consumed[-2]["artifact"]
    if change == "unpaired-input":
        consumed.reverse()
    writer = retain("observed.json", {"command": command, "consumed_input_artifacts": consumed})
    if change == "baseline-input":
        consumed.reverse()
    baseline = retain("baseline.json", {"command": command, "consumed_input_artifacts": consumed})
    pair: dict[str, object] = {
        "tool": "pandoc",
        "purpose": WRITER,
        "observed_tool": writer,
        "baseline_tool": baseline,
        "stdin": None,
        "selected_inputs": selected[:-1] if change == "omitted-filter" else selected,
    }
    for phase in ("baseline", "observed"):
        data = b"different" if change == phase else raw
        binding = retain(f"crossref-owner/{phase}-{WRITER}-output-000.input", data)
        label = str(tex) if change != "wrong-label" else str(directory / "source-reference.tex")
        output = {"original_label": label, "artifact": binding}
        pair[phase + "_outputs"] = [] if change == "omitted-output" else [output]
    crossref = {"path": "/previous/bin/pandoc-crossref", "sha256": "a" * 64}
    version = retain("version.json", {"executable": crossref["path"], "executable_sha256": crossref["sha256"]})
    leg = retain(
        "leg.json",
        {
            "parent_tool": baseline if change == "parent-tool" else writer,
            "launcher": child_launcher,
            **({} if portable else {"pair_invocation": {"launcher": pair_launcher}}),
            "specification": retain("spec.json", {"output_format": "latex", "crossref": crossref}),
        },
    )
    parent = retain(
        "parent.json",
        {
            "schema_version": PARENT_SCHEMA,
            "scope": "templates/template_code_project",
            "run_id": "original",
            "filter": leg,
            "parent_loader_qualification": retain("qualification.json", pair),
        },
    )
    return inputs, {
        "cover_input": None,
        "crossref_filter": leg if portable or change == "leg-only" else parent,
        "crossref": {"original_path": crossref["path"], "sha256": crossref["sha256"]},
        "tool_artifacts": [version, writer],
        "markdown": markdown,
        "pandoc_arguments": command[1:],
        "filters": filters[::-1] if change == "filter-order" else filters,
    }


def _verify(root: Path, change: str) -> None:
    inputs, projection = _projection(root, change)
    reader = SnapshotReader(root)
    verify_pdf_projection_data(
        projection,
        inputs,
        reader,
        producer_root=PREVIOUS,
        sdk=ORIGINAL_SDK,
        relative=LEAF,
        read_source=lambda relative: (SDK.parent / relative).read_bytes(),
        linux=not change.startswith("unpaired"),
    )
    assert reader.unchanged()


def test_portable_readback_joins_the_pair_launcher_and_both_actual_raw_output_roles(tmp_path: Path) -> None:
    _verify(tmp_path, "none")


def test_unpaired_writer_still_requires_both_consumed_lua_copies(tmp_path: Path) -> None:
    _verify(tmp_path, "unpaired")


@pytest.mark.parametrize(
    "change",
    [
        "changed-source",
        "filter-order",
        "omitted-filter",
        "input-copy",
        "unpaired-input-copy",
        "unpaired-input",
        "leg-input",
        "baseline-input",
        "leg-launcher",
        "parent-tool",
        "leg-only",
        "omitted-output",
        "wrong-label",
        "baseline",
        "observed",
    ],
)
def test_rejects_substitution_even_with_self_consistent_local_digests(tmp_path: Path, change: str) -> None:
    with pytest.raises(ValueError):
        _verify(tmp_path, change)
