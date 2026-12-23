"""Observe actual Textbook gallery and glossary roles in independent XeLaTeX renders."""

from __future__ import annotations

import shutil
import subprocess
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, NumberObject, TextStringObject

from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan
from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_source_witness
from infrastructure.reporting.native_pdf_whole_batches import batch_members, batch_outcomes
from infrastructure.reporting.native_pdf_whole_control_effect import inspect_whole_pdf_native_effect
from infrastructure.reporting.native_pdf_whole_controls import (
    compile_whole_pdf_control_requirements,
    mutate_whole_pdf_native,
)

ROOT = Path(__file__).resolve().parents[3]
GALLERY = "projects/templates/template_textbook/manuscript/appendices/appendix_format_gallery.md"
READER = "--from=markdown+tex_math_dollars+raw_tex+header_attributes"


def test_textbook_reconstruction_preserves_each_part_introduction(tmp_path: Path) -> None:
    from infrastructure.rendering._pdf_markdown_combine import combine_manuscript_markdown_sections
    from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
    from infrastructure.reporting.native_format_pdf_source import _freeze_pdf_input
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    manuscript = (ROOT / GALLERY).parents[1]
    reader = SnapshotReader(ROOT)
    sources = discover_manuscript_files(manuscript)
    assert len([path for path in sources if path.name == "unit_intro.md"]) == 4
    held = [
        _freeze_pdf_input(tmp_path, tmp_path / "frozen", manuscript, reader.read(path.relative_to(ROOT).as_posix()))
        for path in sources
    ]
    assert len(set(held)) == len(sources)
    assert combine_manuscript_markdown_sections(held) == combine_manuscript_markdown_sections(list(sources))
    assert reader.unchanged()


def _run(tmp_path: Path, command: str, content: bytes, *args: str) -> bytes:
    binary = shutil.which(command)
    assert binary, command
    result = subprocess.run(
        [binary, *args],
        input=content,
        cwd=tmp_path,
        env=build_bounded_env(),
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        print(result.stderr[-1800:].decode(errors="replace"))
        if command == "xelatex":
            log = tmp_path / Path(args[-1]).with_suffix(".log")
            if log.is_file():
                print(log.read_bytes()[-1800:].decode(errors="replace"))
        result.check_returncode()
    return result.stdout


def _raster(tmp_path: Path, pdf: bytes, name: str) -> tuple[bytes, ...]:
    _run(tmp_path, "pdftoppm", pdf, "-r", "150", "-png", "-", name)
    return tuple(path.read_bytes() for path in sorted(tmp_path.glob(name + "-*.png")))


def _annotations(writer: PdfWriter) -> ArrayObject:
    annotations = writer.pages[0]["/Annots"]
    assert isinstance(annotations, ArrayObject)
    return annotations


def _obstruct_link(pdf: bytes, index: int, flags: int, other: str = "") -> bytes:
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf), strict=True))
    annotations = _annotations(writer)
    original = annotations[index].get_object()
    if other:
        duplicate = DictionaryObject(original)
        left, bottom, right, top = original["/Rect"]
        duplicate[NameObject("/Rect")] = ArrayObject([left, bottom, FloatObject((left + right) / 2), top])
        action = DictionaryObject(original["/A"])
        action[NameObject("/D")] = TextStringObject(other)
        duplicate[NameObject("/A")] = action
        annotations.append(writer._add_object(duplicate))
    else:
        original[NameObject("/F")] = NumberObject(flags)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.timeout(60)
def test_textbook_scripts_and_both_footnote_markers(tmp_path: Path) -> None:
    deadline = time.monotonic() + 90
    source = (
        (ROOT / GALLERY)
        .read_bytes()
        .split(b"## 1. Text and inline formatting\n", 1)[1]
        .split(b"You can hard-break", 1)[0]
    )
    assert b"H~2~O" in source and b"mc^2^" in source and source.count(b"[^demo]") == 2
    ast = _run(tmp_path, "pandoc", source, READER, "--to=json")
    plan = compile_pdf_semantic_plan("manuscript:pdf", ((GALLERY, source),), ast)

    def render(name: str) -> tuple[bytes, tuple[bytes, ...]]:
        target = tmp_path / (name + ".pdf")
        _run(
            tmp_path,
            "pandoc",
            source,
            READER,
            "--pdf-engine=xelatex",
            "--variable=geometry:margin=1in",
            "-o",
            str(target),
        )
        pdf = target.read_bytes()
        return pdf, _raster(tmp_path, pdf, name)

    pdf, pixels = render("native")
    independent, rasters = render("independent")

    def inspect(native: bytes, images: tuple[bytes, ...], reference: bool = True) -> dict[str, Any]:
        return inspect_pdf_source_witness(
            native,
            images,
            plan,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": plan.digest}
            if reference
            else None,
        )

    observed = inspect(pdf, pixels)
    assert observed["status"] == "pass", (observed["findings"], observed["blockers"])
    roles = {row["role"]: row for row in observed["layout_positions"]}
    assert set(roles) == {"Superscript", "Subscript", "footnote-callout-and-label"}
    note = roles["footnote-callout-and-label"]
    assert note["annotation"]["uri"] == "#Hfootnote.1" and note["annotation"]["target_page"] == 1
    assert len(note["targets"]) == 2 and note["note_block"] == plan.notes[0].id
    assert note["note_words"] == observed["notes"]["matches"][0]["word_indices"]
    plain = inspect(pdf, pixels, False)
    assert plain["status"] == "blocked" and not plain["layout_positions"]
    # Match both native rasters, then require real changed pixels at every
    # individual number and at every body word after its disjoint mutation.
    requirements = compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)
    assert not any(row["unsupported"] for row in requirements["controls"])
    for batch in requirements["batches"][2:]:
        members = batch_members(requirements, batch)
        mutant = mutate_whole_pdf_native(pdf, requirements, batch["identity"], deadline=deadline)
        altered = _raster(tmp_path, mutant, batch["identity"])
        effect = inspect_whole_pdf_native_effect(
            pdf, mutant, pixels, altered, batch, members=members, deadline=deadline
        )
        parity = inspect_pdf_reference_parity(mutant, pdf, altered, pixels, deadline=deadline)
        assert len(batch_outcomes(members, effect, parity)) == len(members)
    # A wrong authored role has the same visible digits in both PDFs. Even
    # exact byte-for-byte pixel parity cannot discharge it.
    for before, after in ((b"H~2~O", b"H^2^O"), (b"mc^2^", b"mc~2~"), (b"document", b"journal")):
        mutated = source.replace(before, after, 1)
        assert mutated != source
        altered_ast = _run(tmp_path, "pandoc", mutated, READER, "--to=json")
        wrong = compile_pdf_semantic_plan("manuscript:pdf", ((GALLERY, mutated),), altered_ast)
        invalid = inspect_pdf_source_witness(
            pdf,
            pixels,
            wrong,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": wrong.digest},
        )
        assert invalid["status"] != "pass" and invalid["whole_page_parity"]["status"] == "pass"

    # Preserve every glyph and pixel, but redirect the actual footnote link.
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf), strict=True))
    annotation = _annotations(writer)[0].get_object()
    annotation["/A"][NameObject("/D")] = TextStringObject("not-the-footnote")
    output = BytesIO()
    writer.write(output)
    invalid = inspect(output.getvalue(), _raster(tmp_path, output.getvalue(), "redirected"))
    assert invalid["status"] != "pass"
    assert all(row["role"] != "footnote-callout-and-label" for row in invalid["layout_positions"])
    for flags in (2, 32):
        changed = _obstruct_link(pdf, 0, flags)
        invalid = inspect(changed, _raster(tmp_path, changed, f"note{flags}"))
        assert invalid["status"] == "fail"
        assert invalid["whole_page_parity"]["pages"][0]["pixels_match"]
        assert all(row["role"] != "footnote-callout-and-label" for row in invalid["layout_positions"])


@pytest.mark.timeout(60)
def test_textbook_glossary_internal_links(tmp_path: Path) -> None:
    deadline = time.monotonic() + 90
    glossary = "projects/templates/template_textbook/manuscript/glossary.md"
    source = (
        b"# Intro\n\nParameter\n:   A [**parameter**](#gl:parameter).\n\n"
        b"Model\n:   A [**model**](#gl:model) and "
        b"[**variables**](#gl:variable).\n\n" + (ROOT / glossary).read_bytes()
    )
    ast = _run(tmp_path, "pandoc", source, READER, "--to=json")

    def render(name: str) -> tuple[bytes, tuple[bytes, ...], bytes, bytes]:
        tex = _run(
            tmp_path,
            "pandoc",
            source,
            READER,
            "--to=latex",
            "--standalone",
            "--number-sections",
            "--variable=geometry:margin=1in",
        )
        (tmp_path / (name + ".tex")).write_bytes(tex)
        for _ in range(2):
            _run(tmp_path, "xelatex", b"", "-interaction=batchmode", "-halt-on-error", name + ".tex")
        pdf = (tmp_path / (name + ".pdf")).read_bytes()
        return pdf, _raster(tmp_path, pdf, name), tex, (tmp_path / (name + ".aux")).read_bytes()

    pdf, pixels, _, _ = render("native")
    independent, rasters, tex, aux = render("independent")

    def compile_plan(operands: tuple[bytes, bytes] | None) -> Any:
        return compile_pdf_semantic_plan("manuscript:pdf", ((glossary, source),), ast, glossary_inputs=operands)

    plan = compile_plan((tex, aux))
    links = [row["glossary"] for row in plan.occurrences if row["kind"] == "Link"]
    assert [row["word"] for row in links] == ["parameter", "model", "variables"]
    for old, new in (
        (b"#gl:parameter", b"#gl:model"),
        (b"**parameter**", b"*parameter*"),
        (b"## Parameter {#gl:parameter}", b"## Model {#gl:parameter}"),
    ):
        wrong = source.replace(old, new, 1)
        assert wrong != source
        other_ast = _run(tmp_path, "pandoc", wrong, READER, "--to=json")
        other = compile_pdf_semantic_plan("manuscript:pdf", ((glossary, wrong),), other_ast, glossary_inputs=(tex, aux))
        assert not any("glossary" in row for row in other.occurrences)
    label = next(line for line in aux.splitlines() if line.startswith(rb"\newlabel{gl:parameter}"))
    for changed in (
        None,
        (tex.replace(rb"\hyperref[gl:parameter]", rb"\hyperref[gl:model]"), aux),
        (tex.replace(rb"\textbf{parameter}", rb"\textbf{model}"), aux),
        (tex.replace(rb"\label{gl:model}", rb"\label{gl:variable}"), aux),
        (tex, aux.replace(label, b"")),
        (tex, aux + b"\n" + label),
        (tex, aux.replace(label, label.replace(b"{Parameter}", b"{Model}"))),
        (tex, aux.replace(label, label.replace(b"subsection.", b"section."))),
    ):
        assert not any("glossary" in row for row in compile_plan(changed).occurrences)

    def observe(native: bytes, images: tuple[bytes, ...], selected: Any) -> dict[str, Any]:
        return inspect_pdf_source_witness(
            native,
            images,
            selected,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": independent, "rasters": rasters, "source_plan_digest": selected.digest},
        )

    observed = observe(pdf, pixels, plan)
    assert observed["status"] == "pass", (observed["findings"], observed["blockers"])
    roles = observed["literal_roles"]["observations"]
    assert len(roles) == 3
    assert [row["glossary_target"]["heading"] for row in roles] == [label["heading"] for label in links]
    assert [row["annotations"][0]["uri"] for row in roles] == ["#" + label["destination"] for label in links]
    controls = compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)
    assert not any(row["unsupported"] for row in controls["controls"])
    assert observe(pdf, pixels, compile_plan(None))["status"] == "blocked"

    # A false page in a syntactically complete AUX entry cannot borrow
    # another page's numbered heading, even with perfect native parity.
    wrong_page = label.replace(b"}{" + links[0]["folio"].encode() + b"}{Parameter}", b"}{99}{Parameter}")
    assert wrong_page != label
    invalid = observe(pdf, pixels, compile_plan((tex, aux.replace(label, wrong_page))))
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])

    # Repoint a real link to another valid heading, changing no paint.
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf), strict=True))
    annotation = _annotations(writer)[0].get_object()
    assert annotation["/A"]["/D"] == links[0]["destination"]
    annotation["/A"][NameObject("/D")] = TextStringObject(links[1]["destination"])
    output = BytesIO()
    writer.write(output)
    bad = output.getvalue()
    invalid = observe(bad, _raster(tmp_path, bad, "redirected"), plan)
    assert invalid["whole_page_parity"]["pages"][0]["pixels_match"]
    assert not invalid["whole_page_parity"]["pages"][0]["links_match"]
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])

    for flags, competing in ((2, ""), (32, ""), (0, links[1]["destination"])):
        bad = _obstruct_link(pdf, 0, flags, competing)
        invalid = observe(bad, _raster(tmp_path, bad, f"link{flags}"), plan)
        assert invalid["whole_page_parity"]["pages"][0]["pixels_match"]
        assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])
        assert all(row["identity"] != roles[0]["identity"] for row in invalid["literal_roles"]["observations"])

    # Keep both documents' internal URIs and positions identical but move
    # the named destination itself off the printed heading in both catalogs.
    def move_anchor(original: bytes) -> bytes:
        writer = PdfWriter(clone_from=PdfReader(BytesIO(original), strict=True))
        directory = writer.root_object["/Names"]
        assert isinstance(directory, DictionaryObject)
        pending: list[Any] = [directory["/Dests"]]
        moved = 0
        while pending:
            node = pending.pop()
            assert isinstance(node, DictionaryObject)
            pending.extend(item.get_object() for item in node.get("/Kids", []))
            names = node.get("/Names", [])
            for index in range(0, len(names), 2):
                if names[index] != links[0]["destination"]:
                    continue
                item = names[index + 1].get_object()
                anchor = item["/D"] if isinstance(item, dict) else item
                assert anchor[1] == "/XYZ" and anchor[2] > 0
                anchor[2] = NumberObject(0)
                moved += 1
        assert moved == 1
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    moved, counterpart = move_anchor(pdf), move_anchor(independent)
    invalid = inspect_pdf_source_witness(
        moved,
        _raster(tmp_path, moved, "shifted"),
        plan,
        assets={},
        deadline=deadline,
        full_source_reference={
            "pdf": counterpart,
            "rasters": _raster(tmp_path, counterpart, "shifted-source"),
            "source_plan_digest": plan.digest,
        },
    )
    assert invalid["whole_page_parity"]["status"] == "pass"
    assert any(item["code"] == "pdf.link.target" for item in invalid["findings"])


@pytest.mark.timeout(60)
def test_textbook_task_states_and_separator_after_table(tmp_path: Path) -> None:
    deadline = time.monotonic() + 60
    original = (ROOT / GALLERY).read_bytes()
    tasks = original.split(b"Task list (", 1)[1].split(b"Definition list:", 1)[0]
    source = (
        b"# Checks\n\nTask list (" + tasks + b"\n\n---\n\n## Summary\n\n"
        b"| Kind | Result |\n|---|---|\n| Tests | Green |\n| Release | Open |\n\n"
        b"---\n\n## End\n\nRead the results.\n"
    )
    assert source.count(b"[x]") == source.count(b"[ ]") == 2
    ast = _run(tmp_path, "pandoc", source, READER, "--to=json")
    plan = compile_pdf_semantic_plan("manuscript:pdf", ((GALLERY, source),), ast)
    assert sum(block.kind == "task-item" for block in plan.text) == 4

    def render(name: str, text: bytes) -> tuple[bytes, tuple[bytes, ...]]:
        target = tmp_path / (name + ".pdf")
        _run(
            tmp_path,
            "pandoc",
            text,
            READER,
            "--pdf-engine=xelatex",
            "--variable=geometry:margin=0.75in",
            "-o",
            str(target),
        )
        pdf = target.read_bytes()
        return pdf, _raster(tmp_path, pdf, name)

    independent, rasters = render("expected", source)

    def observe(name: str, content: bytes, *, missing: bool = False) -> dict[str, Any]:
        pdf, pixels = render(name, content)
        peer, peer_rasters = render(name + "peer", content) if missing else (independent, rasters)
        return inspect_pdf_source_witness(
            pdf,
            pixels,
            plan,
            assets={},
            deadline=deadline,
            full_source_reference={"pdf": peer, "rasters": peer_rasters, "source_plan_digest": plan.digest},
        )

    observed = observe("actual", source)
    assert observed["status"] == "pass", (observed["findings"], observed["blockers"])
    rules = [row for row in observed["layout_positions"] if row["role"] == "horizontal-rule"]
    assert len(rules) == 2 and rules[0]["targets"] != rules[1]["targets"]
    for rule in rules:
        target = rule["targets"][0]
        left, _, right, _ = target["box_pt"]
        page = observed["literal"]["pages"][target["page"] - 1]
        assert abs((right - left) * 2 - (page["media_box_pt"][2] - 2 * 0.75 * 72)) < 0.1
    assert not any(
        row["unsupported"]
        for row in compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)["controls"]
    )
    for name, old, new in (("empty", b"[x]", b"[ ]"), ("full", b"[ ]", b"[x]")):
        invalid = observe(name, source.replace(old, new, 1))
        assert any(item["code"] == "pdf.content.missing" for item in invalid["literal"]["findings"])
    no_rule = observe("missing", source.replace(b"---\n\n## End", b"\n## End"), missing=True)
    assert no_rule["whole_page_parity"]["status"] == "pass"
    assert no_rule["status"] != "pass"
    assert all(row["identity"] != rules[1]["identity"] for row in no_rule["layout_positions"])


def test_whole_pdf_tool_membership_uses_only_original_artifact_edges(tmp_path: Path) -> None:
    """A retained child closure can precede the pair of original raster tools."""
    import json

    from infrastructure.reporting.native_tool_producer import validate_live_native_tools
    from infrastructure.reporting.native_tool_replay import _original_graph_contains, validate_original_native_tools
    from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

    reader = SnapshotReader(tmp_path)
    directory = tmp_path / "docs" / "cell"
    directory.mkdir(parents=True)

    def retain(name: str, value: object) -> ArtifactSnapshot:
        path = directory / (name + ".json")
        path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
        return reader.read(path.relative_to(tmp_path).as_posix())

    def link(item: ArtifactSnapshot) -> dict[str, str]:
        return {"path": item.relative, "sha256": item.sha256}

    fonts = retain("fonts", {"purpose": "fonts-0000"})
    raster = retain("raster", {"purpose": "raster-0000"})
    tools = retain("reference", {"tool_artifacts": [link(raster), link(fonts)]})
    closure = retain("closure", {"payload": {"path": "payload-000000.bin", "sha256": "0" * 64, "bytes": 1}})
    unrelated = retain("unrelated", {"purpose": "fonts-0000"})

    def verify(root: ArtifactSnapshot, *requested: ArtifactSnapshot, digest: str | None = None) -> None:
        _original_graph_contains(
            requested, root, reader, execution_sha256=digest or root.sha256, deadline=time.monotonic() + 10
        )

    execution = retain(
        "native-execution",
        {"reference": link(tools), "whole_pdf_source_controls": link(closure), "values": list(range(10001))},
    )
    verify(retain("many", {"tools": link(tools), "values": list(range(10001))}), raster, fonts)
    verify(execution, raster, fonts)
    verify(execution, fonts, raster)
    verify(execution, tools, raster)
    roster = retain("nested-roster", [link(fonts), link(raster)])
    verify(retain("nested", {"children": link(roster)}), raster, fonts)
    with pytest.raises(ValueError, match="object"):
        verify(roster, raster)
    with pytest.raises(ValueError, match="absent"):
        verify(execution, raster, fonts, unrelated)
    with pytest.raises(ValueError, match="external original"):
        verify(execution, raster, digest=tools.sha256)
    with pytest.raises(ValueError, match="closure changed"):
        verify(retain("wrong-parent", {"reference": {**link(tools), "sha256": fonts.sha256}}), fonts)
    with pytest.raises(ValueError, match="closure changed"):
        verify(retain("conflict", {"tools": [link(fonts), {**link(fonts), "sha256": raster.sha256}]}), fonts)
    with pytest.raises(ValueError, match="absent"):
        verify(retain("size", {"tools": [{**link(fonts), "bytes": len(fonts.content)}]}), fonts)
    with pytest.raises(ValueError, match="repeats"):
        verify(execution, raster, raster)
    for validate in (validate_live_native_tools, validate_original_native_tools):
        with pytest.raises(ValueError, match="nonempty"):
            validate((), reader, run_id="original")
        duplicate = (link(fonts), fonts.json_object())
        with pytest.raises(ValueError, match="repeats"):
            validate((duplicate, duplicate), reader, run_id="original")


def test_control_payloads_require_their_own_schema_and_exact_siblings(tmp_path: Path) -> None:
    """Exercise real packed records, graph resolution and closing directory checks."""
    import hashlib
    import json

    from infrastructure.reporting.native_stage_payloads import (
        CONTROL_CLOSURE_SCHEMA,
        STAGE_CLOSURE_SCHEMA,
        STAGE_PAYLOAD_FILE,
        StagePayloadWriter,
        open_child_payloads,
    )
    from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    group = tmp_path / "output/readiness/native"
    root = group / "cell/closure"
    root.mkdir(parents=True)
    info = root.stat()
    deadline = time.monotonic() + 30
    writer = StagePayloadWriter(deadline=deadline)
    hook, implementation = b"def check(): pass\n", b'{"files":{}}'
    receipt = {
        "schema_version": CONTROL_CLOSURE_SCHEMA,
        "status": "pass",
        "errors": [],
        "worker_outcome": {},
        "native_os_exit_authority": "original external process guardian only",
        "selected_sdk_package_root": str(tmp_path),
        "source_roots": [str(tmp_path)],
        "original_operation_deadline": deadline,
        "prefix": str(tmp_path / "prefix"),
        "runtime": {},
        "hook_sha256": hashlib.sha256(hook).hexdigest(),
        "implementation_input": {},
        "raw_hook": writer.retain(hook),
        "implementation_bytes": writer.retain(implementation),
        "executions": [],
        "payload_bundle": writer.publish_control(tmp_path, root, (info.st_dev, info.st_ino)),
        "retained_payload_bytes": len(hook) + len(implementation),
    }
    writer.verify_control(root, (info.st_dev, info.st_ino))
    target = root / "receipt.json"
    target.write_text(json.dumps(receipt), encoding="utf-8")
    reader = SnapshotReader(tmp_path)
    selected = reader.read(target.relative_to(tmp_path).as_posix())
    raw = selected.json_object()
    with pytest.raises(ValueError, match="closure"):
        open_child_payloads(selected, raw, reader, deadline=deadline, expected_schema=STAGE_CLOSURE_SCHEMA)
    bundle, body = open_child_payloads(selected, raw, reader, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA)
    assert body.path == group / ("control-payload-" + body.sha256) / STAGE_PAYLOAD_FILE
    assert list(root.iterdir()) == [target]
    old = {**raw, "payload_bundle": {**raw["payload_bundle"], "path": STAGE_PAYLOAD_FILE}}
    with pytest.raises(ValueError, match="another group or path"):
        open_child_payloads(selected, old, reader, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA)
    assert artifact_graph_paths(tmp_path, selected.relative, reader, deadline=deadline) == {
        selected.relative: selected.sha256,
        body.relative: body.sha256,
    }
    assert bundle.read(raw["raw_hook"]) == hook
    with pytest.raises(ValueError, match="census"):
        bundle.finish()
    assert bundle.read(raw["implementation_bytes"]) == implementation
    bundle.finish()
    assert reader.unchanged()
    (root / "payload-000001.bin").write_bytes(hook)
    assert not reader.unchanged()
    fresh = SnapshotReader(tmp_path)
    selected = fresh.read(selected.relative)
    with pytest.raises(ValueError):
        open_child_payloads(
            selected, selected.json_object(), fresh, deadline=deadline, expected_schema=CONTROL_CLOSURE_SCHEMA
        )


def test_newspaper_photos_charts_and_ads_require_each_actual_paint(tmp_path: Path) -> None:
    from infrastructure.reporting.native_newspaper_graphics import (
        MISSING_GRAPHIC,
        decode_graphics,
        edition_graphics,
        graphic_bindings,
        graphic_placements,
        replay_graphics,
        require_visible_graphics,
    )
    from PIL import Image
    from infrastructure.reporting.native_newspaper_source import NewspaperReference
    from infrastructure.reporting.native_pdf_stream_bounds import preflight_pdf_streams
    from infrastructure.reporting.native_print_artifact_observer import inspect_configured_print
    from infrastructure.reporting.native_print_mutations import mutate_print
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    base = "projects/templates/template_newspaper"
    project = tmp_path / base
    reference = tmp_path / "output/readiness/native/source"
    shutil.copytree(ROOT / base / "content", project / "content")
    figures = ROOT / base / "output/figures"
    for location in (project, reference):
        shutil.copytree(figures, location / "output/figures")
    reader = SnapshotReader(tmp_path)
    pages = edition_graphics(base, reader)
    images = decode_graphics(pages, lambda name: (reference / name).read_bytes())
    bindings = graphic_bindings(images, reference, tmp_path)
    assert len(bindings) == 13
    assert images[0][0] == images[3][0] and images[0][0].path.endswith("harbor.png")
    assert images == replay_graphics(project, reference, reader, bindings, pipeline=True)
    pdf = (ROOT / base / "output/pdf/the-triplicate.pdf").read_bytes()
    deadline = time.monotonic() + 60
    preflight_pdf_streams(pdf, deadline=deadline)
    document = PdfReader(BytesIO(pdf), strict=True)
    placements = [graphic_placements(page, expected) for page, expected in zip(document.pages, images, strict=True)]
    assert len(placements) == 12 and sum(map(len, placements)) == 18
    rasters = _raster(tmp_path, pdf, "edition")
    for page, group, boxes, raster in zip(document.pages, images, placements, rasters, strict=True):
        with Image.open(BytesIO(raster)) as ink:
            height = float(page.mediabox.height)
            require_visible_graphics(ink, height, group, boxes)
            if group:
                w, _, _, h, x, y = boxes[0]
                bounds = (x, height - y - h, x + w, height - y)
                left, top, right, bottom = (round(v * 150 / 72) for v in bounds)
                ink.paste("white", (left, top, right, bottom))
                with pytest.raises(ValueError, match="obscures"):
                    require_visible_graphics(ink, height, group, boxes)
    with pytest.raises(ValueError, match="painted pixels"):
        graphic_placements(document.pages[10], images[10][::-1])
    missing = mutate_print(pdf, "pdf-image", "newspaper")
    source = NewspaperReference("tracked", (792, 1224), pdf, ((),) * len(images), images)
    result = inspect_configured_print(missing, source, kind="pdf", deadline=deadline)
    assert result["findings"] == [{"code": "configured-print-source-parity", "message": MISSING_GRAPHIC}]
    assert reader.unchanged()
    shutil.copyfile(figures / "ad_realty.png", project / "output/figures/ad_bakery.png")
    with pytest.raises(ValueError, match="generated newspaper pixels"):
        replay_graphics(project, reference, SnapshotReader(tmp_path), bindings, pipeline=True)
