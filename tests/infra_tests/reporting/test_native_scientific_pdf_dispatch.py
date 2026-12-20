"""Real source parsing/assets retain scientific PDF acceptance obligations."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from infrastructure.reporting.native_format_pdf_semantic_plan import (
    compile_pdf_semantic_plan,
)
from infrastructure.reporting.native_format_pdf_source import PDFSourceInputs
from infrastructure.reporting.native_format_pdf_source_witness import (
    inspect_pdf_source_witness,
)
from infrastructure.reporting.native_format_scientific_pdf_observer import (
    ENCLOSING_BLOCKERS,
    compile_scientific_pdf_assets,
    replay_current_scientific_pdf_ast,
    require_scientific_pdf_source_context,
    scientific_pdf_source_observation,
    verify_scientific_pdf_reader_input,
)
from infrastructure.reporting.native_projection_contracts import (
    ProjectionSourceUnsupported,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

from .test_native_pdf_source_witness import SOURCE, native_pdf, parsed, source_asset

SCOPE = "templates/template_code_project"


def inputs(source: bytes) -> PDFSourceInputs:
    relative = f"projects/{SCOPE}/output/manuscript/source.md"
    return PDFSourceInputs(
        source,
        ((relative, source),),
        (f"projects/{SCOPE}/output/manuscript/config.yaml", b"{}"),
        None,
        (),
        (),
    )


def test_actual_scientific_source_asset_and_native_witness_stay_scoped(
    tmp_path: Path,
) -> None:
    original = inputs(SOURCE)
    plan = compile_pdf_semantic_plan("manuscript:pdf", original.sources, parsed(SOURCE))
    asset = tmp_path / "projects" / SCOPE / "output/figures/asset.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(source_asset())
    reader = SnapshotReader(tmp_path)
    deadline = time.monotonic() + 30
    assets = compile_scientific_pdf_assets(tmp_path, SCOPE, original, plan, reader, deadline=deadline)
    pdf, pixels = native_pdf(tmp_path / "native.pdf", "baseline")
    witness = inspect_pdf_source_witness(
        pdf,
        pixels,
        plan,
        assets={
            identity: (binding["path"], reader.read(binding["path"]).content) for identity, binding in assets.items()
        },
        deadline=deadline,
    )
    observation = scientific_pdf_source_observation(witness, original.blockers)
    assert not observation["findings"]
    assert observation["status"] == "blocked"
    assert all(blocker in observation["blockers"] for blocker in ENCLOSING_BLOCKERS)
    assert any("independently admitted source figure/caption positions" in item for item in observation["blockers"])


def test_whole_reference_freezes_each_direct_operand_and_requires_actual_dependencies(tmp_path: Path) -> None:
    from infrastructure.reporting.native_pdf_reference_figures import (
        project_pdf_figure_paths,
        freeze_pdf_reference_figures,
        stage_pdf_reference_figures,
        verify_pdf_reference_figures,
    )
    from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime, file_observation

    deadline = time.monotonic() + 60
    original = inputs(b"![First](figures/a.png)\n\n![Second](../figures/a.png)\n")
    ast = parsed(original.content)
    asset = tmp_path / "projects" / SCOPE / "output/figures/a.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(source_asset())
    directory = tmp_path / "output/readiness/reference"
    directory.mkdir(parents=True)
    tex = subprocess.run(
        ["pandoc", "-f", "json", "-t", "latex"], input=ast, capture_output=True, check=True, timeout=15
    ).stdout.decode()

    project = tmp_path / "projects" / SCOPE
    manuscript = project / "manuscript"
    shadow = manuscript / "figures/a.png"
    shadow.parent.mkdir(parents=True)
    Image.new("RGB", (19, 11), "purple").save(shadow)
    assert shadow.read_bytes() != asset.read_bytes()

    def freeze(value: str) -> list[dict[str, str]]:
        return freeze_pdf_reference_figures(tmp_path, directory, SCOPE, original, ast, value, deadline=deadline)

    assert tex.count("../figures/a.png") == 1
    with pytest.raises(ProjectionSourceUnsupported):
        freeze(tex)
    for prefix in ("./figures/", "../output/figures/", "other/", "figures/nested/", "figures/../"):
        with pytest.raises(ProjectionSourceUnsupported):
            project_pdf_figure_paths(
                tex.replace("figures/", prefix, 1), manuscript, project / "output/pdf", deadline=deadline
            )
    tex = project_pdf_figure_paths(tex, manuscript, project / "output/pdf", deadline=deadline)
    assert tex.count("../figures/a.png") == 2
    bad_inputs = inputs(original.content.replace(b"(figures/", b"(other/"))
    with pytest.raises(ProjectionSourceUnsupported):
        freeze_pdf_reference_figures(
            tmp_path, directory, SCOPE, bad_inputs, parsed(bad_inputs.content), tex, deadline=deadline
        )
    for bad in (tex + tex, tex.replace("a.png", "b.png", 1), tex.replace("../figures/", "/", 1)):
        with pytest.raises(ProjectionSourceUnsupported):
            freeze(bad)
    assert not (directory / "figures").exists()
    rows = freeze(tex)
    assert len(rows) == len({row["identity"] for row in rows}) == 2
    staged = directory / "figures/a.png"
    assert staged.read_bytes() == asset.read_bytes()
    runtime = CitationRuntime(tmp_path, directory / "uninstrumented", env={}, deadline=deadline, run_id="source")
    guard = SnapshotReader(tmp_path)
    with pytest.raises(ValueError, match="ordered projected figure"):
        stage_pdf_reference_figures(
            runtime, original, tex.replace("a.png", "b.png", 1).encode(), rows, guard, cover=None
        )
    source = tex + "\n% ../figures/a.png"
    local = stage_pdf_reference_figures(runtime, original, source.encode(), rows, guard, cover=None)
    assert local == source.replace("../figures/a.png", "figure-000000.png", 2).encode()
    assert len(runtime.inputs) == 1 and guard.unchanged()
    before = [file_observation(runtime.directory / "figure-000000.png")]

    def verify(observed: list[dict[str, Any]], after: list[dict[str, Any]]) -> None:
        verify_pdf_reference_figures(
            rows,
            {"before": observed, "after": after},
            runtime.directory,
            runtime.directory.relative_to(tmp_path),
            SnapshotReader(tmp_path),
            deadline=deadline,
        )

    verify(before, before)
    for wrong in ([], [file_observation(staged)], [file_observation(asset)], [*before, file_observation(asset)]):
        with pytest.raises(ValueError):
            verify(wrong, wrong)
    with pytest.raises(ValueError):
        verify(before, [])
    staged.write_bytes(b"changed")
    with pytest.raises(ValueError):
        verify(before, before)

    _check_configured_cover(tmp_path, original, ast, tex, deadline)


def _check_configured_cover(root: Path, original: PDFSourceInputs, ast: bytes, tex: str, deadline: float) -> None:
    from infrastructure.reporting.native_format_pdf_projection import project_pdf_preamble
    from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime, file_observation
    from infrastructure.reporting.native_pdf_reference_cover import select_pdf_cover
    from infrastructure.reporting.native_pdf_reference_figures import (
        freeze_pdf_reference_figures,
        stage_pdf_reference_figures,
        verify_pdf_reference_figures,
    )

    project = root / "projects" / SCOPE
    source = project / "manuscript"
    cover_source = source / "figures/a.png"
    image = project / "output/figures/a.png"
    config = source / "config.yaml"
    config.write_text("paper:\n  title: Test\n  cover:\n    image: figures/a.png\n    alt: The cover\n")
    manuscript = replace(original, config=(config.relative_to(root).as_posix(), config.read_bytes()))
    for target in ("../figures/a.png", "/figures/a.png", "other/a.png", "figures/absent.png"):
        changed = manuscript.config[1].replace(b"figures/a.png", target.encode())
        config.write_bytes(changed)
        with pytest.raises(ProjectionSourceUnsupported):
            select_pdf_cover(SCOPE, replace(manuscript, config=(manuscript.config[0], changed)), SnapshotReader(root))

    config.write_bytes(manuscript.config[1])
    attempt = root / "output/readiness/title"
    private = attempt / "projection/source"
    private.mkdir(parents=True)
    body = "\\documentclass{article}\n\\begin{document}\n" + tex + "\n\\end{document}\n"
    (private / "config.yaml").write_bytes(b"{}")
    with pytest.raises(ValueError, match="private title configuration"):
        project_pdf_preamble(
            body, private, manuscript, SnapshotReader(root), source_scope=SCOPE, link_color=None, deadline=deadline
        )
    shutil.copyfile(config, private / "config.yaml")
    projected, cover, _ = project_pdf_preamble(
        body, private, manuscript, SnapshotReader(root), source_scope=SCOPE, link_color=None, deadline=deadline
    )
    assert cover and root / cover["path"] == cover_source
    operand = r"\detokenize{../projection/source/figures/a.png}"
    assert projected.count(operand) == 1 and projected.count("../figures/a.png") == 2
    staged = private / "figures/a.png"
    assert staged.read_bytes() == cover_source.read_bytes() != image.read_bytes()

    def freeze(value: str) -> list[dict[str, str]]:
        return freeze_pdf_reference_figures(
            root, attempt, SCOPE, manuscript, ast, value, deadline=deadline, cover=cover
        )

    for wrong in (tex, projected.replace(operand, "../figures/a.png"), projected.replace("The cover", "Another")):
        with pytest.raises(ProjectionSourceUnsupported):
            freeze(wrong)
    staged.write_bytes(image.read_bytes())
    with pytest.raises(ValueError, match="private cover"):
        freeze(projected)
    staged.write_bytes(cover_source.read_bytes())
    rows = freeze(projected)
    assert len(rows) == 2 and all(root / item["path"] == image for item in rows)
    runtime = CitationRuntime(root, attempt / "uninstrumented", env={}, deadline=deadline, run_id="title")
    guard = SnapshotReader(root)
    with pytest.raises(ValueError, match="projected cover"):
        changed_tex = projected.replace(operand, "../figures/a.png").encode()
        stage_pdf_reference_figures(runtime, manuscript, changed_tex, rows, guard, cover=cover)
    local = stage_pdf_reference_figures(runtime, manuscript, projected.encode(), rows, guard, cover=cover)
    assert (
        local
        == projected.replace(operand, r"\detokenize{cover.png}")
        .replace("../figures/a.png", "figure-000000.png")
        .encode()
    )
    assert len(runtime.inputs) == 2 and guard.unchanged()
    compiled = runtime.directory / "cover.png"
    private_image = runtime.directory / "figure-000000.png"
    assert compiled.read_bytes() == staged.read_bytes() and private_image.read_bytes() == image.read_bytes()
    held = [file_observation(compiled), file_observation(private_image)]

    def verify(files: list[dict[str, Any]], retained: Path = root) -> None:
        verify_pdf_reference_figures(
            rows,
            {"before": files, "after": files},
            runtime.directory,
            runtime.directory.relative_to(root),
            SnapshotReader(retained),
            deadline=deadline,
            cover=cover,
        )

    verify(held)
    _check_slide_projection(root, attempt, projected, local, rows, cover, held, deadline)
    for wrong_files in (held[:1], held[1:], [file_observation(cover_source), held[1]]):
        with pytest.raises(ValueError):
            verify(wrong_files)
    # An authenticated original's absolute path is a label during relocated replay.
    portable = root / "relocated"
    shutil.copytree(attempt, portable / attempt.relative_to(root))
    compiled.write_bytes(image.read_bytes())
    assert not guard.unchanged()
    with pytest.raises(ValueError, match="retained private image"):
        verify(held)
    verify(held, portable)
    compiled.write_bytes(staged.read_bytes())
    staged.write_bytes(image.read_bytes())
    with pytest.raises(ValueError, match="retained private image"):
        verify(held)

    # With hydrated Markdown the renderer prefers output/figures to the source manuscript.
    hydrated = project / "output/manuscript"
    hydrated.mkdir(parents=True)
    (hydrated / "source.md").write_bytes(original.content)
    shutil.copyfile(config, hydrated / "config.yaml")
    injected = replace(original, config=(original.config[0], config.read_bytes()))
    selected = select_pdf_cover(SCOPE, injected, SnapshotReader(root))
    assert selected and root / selected["path"] == image


def _check_slide_projection(
    root: Path,
    attempt: Path,
    projected: str,
    local: bytes,
    rows: list[dict[str, str]],
    cover: dict[str, str],
    held: list[dict[str, Any]],
    deadline: float,
) -> None:
    """Only operand substitution may separate slide source labels from the actual compiler TeX."""
    from infrastructure.reporting.native_format_pdf_whole_reference import _binding
    from infrastructure.reporting.native_pdf_reference_figures import (
        verify_pdf_reference_figures,
        verify_slide_reference_tex,
    )

    directory = attempt / "uninstrumented"
    source = attempt / "projection/source-reference.tex"
    tex, aux = directory / "oracle.tex", directory / "oracle.aux"
    literal = rb"\texttt{../figures/a.png}\label{fig:slide}"
    source.write_bytes(projected.encode() + literal)
    tex.write_bytes(local + literal)
    aux.write_bytes(rb"\newlabel{fig:slide}{{7}{2}{}{figure.7}{}}")
    artifacts = verify_pdf_reference_figures(
        rows,
        {"before": held, "after": held},
        directory,
        directory.relative_to(root),
        SnapshotReader(root),
        deadline=deadline,
        cover=cover,
    )
    native: dict[str, Any] = {"aux": _binding(root, aux), "graphic_artifacts": artifacts}
    reference = {
        "source_scope": SCOPE,
        "figure_inputs": rows,
        "projection": {
            "source_scope": SCOPE,
            "source_tex": _binding(root, source),
            "source_inputs": [_binding(root, source.parent / "source/config.yaml")],
            "cover_input": cover,
        },
        "references": {"uninstrumented": native},
    }
    native["tex"] = _binding(root, tex)
    assert verify_slide_reference_tex(reference, SnapshotReader(root), deadline=deadline) == (
        source.read_bytes(),
        aux.read_bytes(),
    )
    for wrong in (
        local + literal.replace(b"fig:slide", b"fig:other"),
        local + literal.replace(b"../figures/a.png", b"figure-000000.png"),
        local.replace(b"cover.png", b"figure-000000.png") + literal,
    ):
        tex.write_bytes(wrong)
        native["tex"] = _binding(root, tex)
        with pytest.raises(ValueError, match="slide reference TeX"):
            verify_slide_reference_tex(reference, SnapshotReader(root), deadline=deadline)
    tex.write_bytes(local + literal)
    native["tex"] = _binding(root, tex)
    native["graphic_artifacts"] = artifacts[1:]
    with pytest.raises(ValueError, match="graphic bindings"):
        verify_slide_reference_tex(reference, SnapshotReader(root), deadline=deadline)


def test_source_repeated_images_keep_each_occurrence(tmp_path: Path) -> None:
    source = b"![First](asset.png)\n\n![Second](asset.png)\n"
    original = inputs(source)
    plan = compile_pdf_semantic_plan("manuscript:pdf", original.sources, parsed(source))
    asset = tmp_path / "projects" / SCOPE / "output/figures/asset.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(source_asset())
    bindings = compile_scientific_pdf_assets(
        tmp_path,
        SCOPE,
        original,
        plan,
        SnapshotReader(tmp_path),
        deadline=time.monotonic() + 10,
    )
    assert len(bindings) == 2
    assert len({binding["path"] for binding in bindings.values()}) == 1


@pytest.mark.parametrize(
    "target",
    ["https://example.invalid/asset.png", "../../../../../../asset.png", "absent.png"],
)
def test_original_source_asset_cannot_use_external_or_unadmitted_resource(tmp_path: Path, target: str) -> None:
    source = f"![Original]({target})\n".encode()
    original = inputs(source)
    plan = compile_pdf_semantic_plan("manuscript:pdf", original.sources, parsed(source))
    with pytest.raises(ProjectionSourceUnsupported):
        compile_scientific_pdf_assets(
            tmp_path,
            SCOPE,
            original,
            plan,
            SnapshotReader(tmp_path),
            deadline=time.monotonic() + 10,
        )


def test_scientific_source_requires_actual_immutable_source_context(
    tmp_path: Path,
) -> None:
    with pytest.raises(ProjectionSourceUnsupported, match="immutable source"):
        require_scientific_pdf_source_context(
            tmp_path,
            SnapshotReader(tmp_path),
            None,
            None,
            deadline=time.monotonic() + 10,
        )


@pytest.mark.parametrize("replace_identity", [False, True])
def test_reader_actual_source_corruption_and_substitution_are_refused(tmp_path: Path, replace_identity: bool) -> None:
    path = tmp_path / "output/readiness/original/source-only.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(SOURCE)
    reader = SnapshotReader(tmp_path)
    original = reader.read(path.relative_to(tmp_path).as_posix())
    verify_scientific_pdf_reader_input(original, reader)
    if replace_identity:
        replacement = path.with_name("replacement.md")
        replacement.write_bytes(SOURCE)
        replacement.replace(path)
    else:
        path.write_bytes(b"Changed source value +3.26 mV.\n")
    with pytest.raises(ValueError, match="source input changed"):
        verify_scientific_pdf_reader_input(original, reader)


def test_actual_retained_parser_process_cannot_mint_current_source_authority(
    tmp_path: Path,
) -> None:
    from infrastructure.reporting.native_format_acceptance_checks import (
        native_tool_record,
    )
    from infrastructure.reporting.native_format_acceptance_validation import native_environment_for_replay

    if shutil.which("pandoc") is None:
        pytest.skip("actual Pandoc required for retained native-process refusal")
    directory = tmp_path / "output/readiness/retained-parser"
    directory.mkdir(parents=True)
    path = directory / "source-only.md"
    path.write_bytes(SOURCE)
    deadline = time.monotonic() + 30
    env = native_environment_for_replay(tmp_path)
    record = native_tool_record(
        tmp_path,
        directory,
        "pandoc",
        [str(path), "--to=json"],
        env=env,
        deadline=deadline,
        run_id="retained-data-only",
        purpose="retained-parser-without-source-admission",
    )
    data = SnapshotReader(tmp_path).read(record["artifact"]["path"]).json_object()
    assert data["original_exit_code"] == 0 and data["owner_pid"] == os.getpid()
    reader = SnapshotReader(tmp_path, native_operation=data)
    original = reader.read(path.relative_to(tmp_path).as_posix())
    with pytest.raises(ProjectionSourceUnsupported, match="externally admitted source"):
        replay_current_scientific_pdf_ast(
            tmp_path,
            original,
            reader,
            env=env,
            deadline=deadline,
        )
    assert not (tmp_path / "output/readiness/current-native-readers").exists()
