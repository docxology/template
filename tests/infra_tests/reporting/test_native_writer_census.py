"""Checked DATA boundaries for dedicated writers. No native owner is constructed."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from copy import deepcopy
from dataclasses import asdict
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_oracle_axis_facts import _suite
from infrastructure.reporting.native_oracle_control_requirements import (
    conformance_refusal_requirements,
    control_requirements,
)
from infrastructure.reporting.native_oracle_obligation_spec import (
    SPEC_SCHEMA,
    NativeOracleObligation,
    NativeOracleSpecification,
    NativeWitnessRequirement,
)
from infrastructure.reporting.native_print_artifact_controls import print_control_artifacts, selected_control_artifacts
from infrastructure.reporting.native_print_artifact_observer import REFERENCE_SCHEMA, inspect_configured_print
from infrastructure.reporting.native_storybook_source import StorybookReference
from infrastructure.reporting.native_writer_census import configured_writer_census
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@pytest.mark.parametrize("slides", [False, True], ids=["print", "slides"])
def test_replayed_roster_outcomes_keep_signed_exit_and_source_targets(slides: bool) -> None:
    root = Path(__file__).resolve().parents[3]
    scope = "templates/template_prose_project" if slides else "templates/template_newspaper"
    roles = (
        (NativeArtifact("section:01_intro.md:slides", "pdf", f"projects/{scope}/output/slides/01_intro_slides.pdf"),)
        if slides
        else print_control_artifacts(root, scope)
    )
    name = "manuscript_slides" if slides else "configured_print"
    declaration = "projection-visual-oracle" if slides else "newspaper-print-oracle"
    formats = ("slides",) if slides else ("pdf",)
    suites = control_requirements(
        frozenset({"pdf"}),
        roles,
        declared_formats=formats,
        manuscript_slide_pdfs=(roles[0].id,) if slides else (),
        diagram_occurrences=(),
        print_scope=None if slides else scope,
    )
    suite = next(item for item in suites if item.id == name)
    witness = NativeWitnessRequirement(roles[0].id, suite.source_selector, ("source",))
    obligation = NativeOracleObligation(declaration, (roles[0].id,), (witness,), (name,), ())
    spec = NativeOracleSpecification(
        SPEC_SCHEMA,
        scope,
        formats,
        ("a" * 40, "b" * 64),
        canonical_digest([asdict(item) for item in roles]),
        roles,
        None,
        conformance_refusal_requirements(roles),
        (suite,),
        (obligation,),
        (),
    )
    # The print and slide readers return targets and one reconstructed exit,
    # unlike a placement control with a signed outcome for each individual page.
    plan = {
        row.name: [{"fixture": "two-page-source-pdf", "name": row.name}]
        if slides
        else [asdict(item) for item in selected_control_artifacts(root, scope, row.name)]
        for row in suite.controls
    }
    rows = [
        {
            "name": row.name,
            "original_exit_code": row.original_exit_code,
            "reconstructed_exit_code": row.original_exit_code,
            "intended_diagnostic": row.intended_diagnostic,
            "targets": deepcopy(plan[row.name]),
        }
        for row in suite.controls
    ]
    group = {"scope": scope, "suite_id": name, "original_run_id": "original", "outcomes": rows}
    controls = {"original_run_id": "original", "suites": {name: group}}
    assert _suite(spec, controls, name, True, {name: plan}) == ()
    for change in (
        {"reconstructed_exit_code": 0},
        {"original_exit_code": True},
        {"intended_diagnostic": "changed"},
        {"targets": []},
        {"target_outcomes": [{"original_exit_code": 1}]},
    ):
        previous = rows[1]
        rows[1] = {**previous, **change}
        with pytest.raises(ValueError, match="configured control"):
            _suite(spec, controls, name, True, {name: plan})
        rows[1] = previous
    rows.reverse()
    assert _suite(spec, controls, name, True, {name: plan})


def _write(root: Path, relative: str, body: bytes) -> dict[str, str]:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return {"path": relative, "sha256": hashlib.sha256(body).hexdigest()}


def test_storybook_real_pixels_bind_the_complete_order_and_selected_page(tmp_path: Path) -> None:
    scope = "templates/template_storybook"
    base = f"projects/{scope}/output"
    evidence = "output/readiness/print-reference-storybook"
    images = []
    for color in ("blue", "red"):
        stream = BytesIO()
        Image.new("RGB", (16, 16), color).save(stream, format="PNG")
        images.append(stream.getvalue())
    names = ("00_cover.png", "01_end.png")
    reference = StorybookReference("a" * 64, (16, 16), names, tuple(images), b"")
    pages = [_write(tmp_path, f"{evidence}/page-{index:04d}.png", data) for index, data in enumerate(images)]
    source = {"source_sha256": reference.source_sha256, "filenames": names, "pages": pages}
    packet = {"schema_version": REFERENCE_SCHEMA, "scope": scope, "source": source}
    binding = _write(tmp_path, f"{evidence}/source-reference.json", json.dumps(packet).encode())
    roles = (
        NativeArtifact("storybook:print:pdf", "pdf", f"{base}/pdf/book.pdf"),
        *(
            NativeArtifact(f"storybook:page:{i}", "png", f"{base}/figures/storybook_pages/{name}")
            for i, name in enumerate(names)
        ),
        NativeArtifact("storybook:contact-sheet", "png", f"{base}/figures/storybook_contact_sheet.png"),
    )
    artifact = roles[2]
    observation = inspect_configured_print(
        images[1], reference, kind="page", page_number=1, deadline=time.monotonic() + 10
    )
    assert observation["status"] == "pass"
    row = {**asdict(artifact), "print_reference": binding, "input": _write(tmp_path, artifact.path, images[1])}
    checked = [(row, [observation])]
    reader = SnapshotReader(tmp_path)
    assert configured_writer_census(artifact, scope, roles, checked, None, reader) == ()
    for changed in (roles[:1] + roles[2:], roles[:1] + (roles[2], roles[1]) + roles[-1:]):
        with pytest.raises(ValueError, match="omitted or reordered"):
            configured_writer_census(artifact, scope, changed, checked, None, reader)
    with pytest.raises(ValueError, match="scope"):
        configured_writer_census(artifact, "templates/template_newspaper", roles, checked, None, reader)
    changed_projection = {**observation, "projection": {**observation["projection"], "pages": 1}}
    with pytest.raises(ValueError, match="compared artifact"):
        configured_writer_census(artifact, scope, roles, [*checked, (row, [changed_projection])], None, reader)
    with pytest.raises(ValueError, match="compared artifact"):
        configured_writer_census(artifact, scope, roles, [(row, [{**observation, "selected_page": 0}])], None, reader)


def _raster(folder: Path, pdf: bytes) -> tuple[bytes, ...]:
    executable = shutil.which("pdftoppm")
    assert executable
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [executable, "-r", "150", "-png", "-", str(folder / "raster-0000")],
        input=pdf,
        capture_output=True,
        check=True,
        timeout=15,
    )
    return tuple(path.read_bytes() for path in sorted(folder.glob("raster-0000-*.png")))


def test_newspaper_real_page_text_cannot_move_to_another_raster(tmp_path: Path) -> None:
    from reportlab.pdfgen.canvas import Canvas

    from infrastructure.reporting.native_newspaper_source import NewspaperReference

    scope = "templates/template_newspaper"
    base = f"projects/{scope}"
    root = "output/readiness/print-reference-newspaper"
    edition = _write(tmp_path, f"{base}/content/edition.yaml", b"pages: [a.yaml, b.yaml]\n")
    artifact = NativeArtifact("newspaper:edition:pdf", "pdf", f"{base}/output/pdf/test.pdf")
    stream = BytesIO()
    paper = Canvas(stream, pagesize=(144, 144), invariant=True)
    order = (("Front",), ("Back",))
    for (title,) in order:
        paper.drawString(20, 90, title)
        paper.showPage()
    paper.save()
    pdf = stream.getvalue()
    rasters = _raster(tmp_path / root, pdf)
    reference = NewspaperReference(edition["sha256"], (144, 144), pdf, order)
    observation = inspect_configured_print(
        pdf, reference, kind="pdf", candidate_rasters=rasters, source_rasters=rasters, deadline=time.monotonic() + 10
    )
    assert observation["status"] == "pass"
    source = {
        "source_sha256": reference.source_sha256,
        "obligations": order,
        "raster": {
            "rasters": [
                {"path": f"{root}/raster-0000-{i}.png", "sha256": hashlib.sha256(data).hexdigest()}
                for i, data in enumerate(rasters, 1)
            ]
        },
    }
    packet = {"schema_version": REFERENCE_SCHEMA, "scope": scope, "source": source}
    target = _write(tmp_path, artifact.path, pdf)
    for changed in (False, True):
        if changed:
            source["obligations"] = order[::-1]
        binding = _write(tmp_path, f"{root}/source-reference.json", json.dumps(packet).encode())
        row = {**asdict(artifact), "print_reference": binding, "input": target}
        args = (artifact, scope, (artifact,), [(row, [observation])], None, SnapshotReader(tmp_path))
        if changed:
            with pytest.raises(ValueError, match="compared artifact"):
                configured_writer_census(*args)
        else:
            assert configured_writer_census(*args) == ()


def test_pitch_pdf_joins_ordered_source_pairs_and_real_native_pages(tmp_path: Path) -> None:
    from infrastructure.rendering.slide_deck import DeckContent, Slide, render_pdf
    from infrastructure.reporting.native_office_reference_visual import inspect_office_reference_projection
    from infrastructure.reporting.native_pitch_control_plan import IDS, SCOPE
    from infrastructure.reporting.native_pitch_source_parity import PITCH_VARIANTS
    from infrastructure.reporting.native_projection_checks import inspect_projection
    from infrastructure.reporting.native_projection_contracts import (
        compile_projection_contract,
        projection_contract_record,
    )

    roles = tuple(
        NativeArtifact(identity, kind, f"projects/{SCOPE}/output/{kind}/deck-{length}.{kind}")
        for identity in IDS
        for _, length, kind in [identity.split(":")]
    )
    models = [DeckContent(length, slides=(Slide("Result", bullets=("Offset -2 mV.",)),)) for length in PITCH_VARIANTS]
    pages = [compile_projection_contract(model) for model in models]
    contracts = [projection_contract_record(items) for items in pages]
    pairs = [
        {
            "variant": length,
            "ids": list(IDS[2 * i : 2 * i + 2]),
            "source_contract_digest": contract["digest"],
            "pages": len(contract["pages"]),
        }
        for i, (length, contract) in enumerate(zip(PITCH_VARIANTS, contracts, strict=True))
    ]
    census = {"schema_version": "template-native-pitch-all-pairs-v1", "pairs": pairs}
    pdf = render_pdf(models[0], tmp_path / "source.pdf").read_bytes()
    target = _write(tmp_path, roles[0].path, pdf)
    rasters = _raster(tmp_path, pdf)
    deadline = time.monotonic() + 30
    layout = inspect_projection(pdf, rasters, pages[0], deadline=deadline)
    comparison = inspect_office_reference_projection(pdf, rasters, pdf, rasters, deadline=deadline)
    companion = {"input_sha256": target["sha256"], "projection_contract": contracts[0], "native_projection": comparison}
    row = {
        **asdict(roles[0]),
        "input": target,
        "projection_contract": contracts[0],
        "source_native_reference": companion,
    }
    checked = [(row, [layout, companion])]
    reader = SnapshotReader(tmp_path)
    assert configured_writer_census(roles[0], SCOPE, roles, checked, census, reader) == ()
    with pytest.raises(ValueError, match="scope|six configured roles"):
        configured_writer_census(roles[0], "templates/template_newspaper", roles, checked, census, reader)
    pairs.reverse()
    with pytest.raises(ValueError, match="variant"):
        configured_writer_census(roles[0], SCOPE, roles, checked, census, reader)
    pairs.reverse()
    layout["pages"].reverse()
    with pytest.raises(ValueError, match="reordered"):
        configured_writer_census(roles[0], SCOPE, roles, checked, census, reader)
    layout["pages"].pop()
    with pytest.raises(ValueError, match="page roster"):
        configured_writer_census(roles[0], SCOPE, roles, checked, census, reader)
