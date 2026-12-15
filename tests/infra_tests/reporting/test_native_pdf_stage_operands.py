"""Reconstruct both renderer Lua operands under the original SDK locator."""

from pathlib import Path

import pytest

from infrastructure.rendering.combined_native_commands import pdf_combined_command, pre_crossref_json_command
from infrastructure.reporting.native_renderer_stage_replay import _pdf_sdk_operands


@pytest.mark.parametrize("crossref", [None, "/old/launcher"])
def test_renderer_keeps_the_two_producer_sdk_paths_in_the_cold_parser(crossref: str | None) -> None:
    sdk = Path("/old/installed/infrastructure")
    formalism = sdk / "rendering/formalism.lua"
    table = sdk / "rendering/_table_header_breaks.lua"
    command = pdf_combined_command(
        "/old/pandoc",
        Path("/old/source.md"),
        Path("/old/out.tex"),
        Path("/old/manuscript"),
        Path("/old/figures"),
        None,
        ["--lua-filter", str(formalism)],
        crossref,
    )
    changed = command.copy()
    changed[changed.index("--lua-filter") + 1] = str(table)
    with pytest.raises(ValueError, match="ordered SDK filter"):
        _pdf_sdk_operands(changed, sdk)
    assert _pdf_sdk_operands(command, sdk) == [formalism, table]
    first = command.index("--lua-filter")
    assert command[first : first + 5] == [
        "--lua-filter",
        str(formalism),
        "--metadata=template-latex-table-headers:true",
        "--lua-filter",
        str(table),
    ]
    if crossref:
        parser = pre_crossref_json_command(command, "latex")
        assert parser[-5:] == command[first : first + 5]
        assert "--to=json" in parser and "--filter" not in parser and "-o" not in parser


def test_render_and_authored_rosters_differ_only_for_reconstructed_bookends(tmp_path: Path) -> None:
    import hashlib
    from infrastructure.reporting.native_renderer_stage_replay import _manuscript_inputs
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    project = tmp_path / "projects/templates/template_code_project"
    source = project / "manuscript"
    rendered = project / "output/manuscript"
    source.mkdir(parents=True)
    rendered.mkdir(parents=True)
    paths = ["00_00_transmission_begin.md", "01_intro.md", "99_zz_transmission_end.md"]
    (source / paths[1]).write_text("Original manuscript")
    rows = []
    for pos, name in enumerate(paths):
        path = rendered / name
        path.write_text(name)
        rows.append(
            {
                "consumed": {
                    "path": path.relative_to(tmp_path).as_posix(),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                },
                "transformation": "Source-generated-transmission-boundary" if pos != 1 else "authored",
            }
        )
    reader = SnapshotReader(tmp_path)
    consumed, original = _manuscript_inputs(rows, reader, source, rendered)
    assert [item.path.name for item in consumed] == paths
    assert [item.path for item in original] == [source / paths[1]]
    assert reader.unchanged()
    rows[0]["transformation"] = "authored"
    with pytest.raises(ValueError, match="reconstructed transmission"):
        _manuscript_inputs(rows, reader, source, rendered)
    rows[0]["transformation"] = "Source-generated-transmission-boundary"
    (source / paths[1]).unlink()
    with pytest.raises(ValueError):
        _manuscript_inputs(rows, SnapshotReader(tmp_path), source, rendered)
