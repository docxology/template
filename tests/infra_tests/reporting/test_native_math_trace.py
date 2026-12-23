"""Exercise real marked shipout, lossless visual replay and adverse input."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

import pytest

from infrastructure.reporting import native_pdf_whole_reference_replay as replay
from infrastructure.reporting.native_format_pdf_positions import (
    instrument_source_math_positions,
    source_math_paint_from_pdf,
    source_math_positions_from_aux,
)
from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity
from infrastructure.reporting.native_format_scientific_math import ScientificMath
from infrastructure.reporting.native_pdf_math_trace import math_position_xdv
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _body(instructions: bytes) -> bytes:
    # A bounded XDV instruction tape for parser controls. No execution result is asserted.
    prefix = b"\xf7\x07" + bytes(12) + b"\x1d XeTeX output 2026.01.01:0000"
    post = len(prefix) + len(instructions)
    return prefix + instructions + b"\xf8" + bytes(28) + b"\xf9" + post.to_bytes(4) + b"\x07" + b"\xdf" * 4


def test_only_authorized_specials_are_neutralized_at_instruction_boundaries() -> None:
    begin = b"\xef\x1epdf:code /Span <</MCID 0>> BDC"
    end = b"\xef\x0cpdf:code EMC"
    markers = begin + end
    payload = b"literal data " + markers
    literal = bytes([239, len(payload)]) + payload
    shipout = _body(literal + markers * 2)
    deadline = time.monotonic() + 5
    assert math_position_xdv(shipout, (0, 0), deadline=deadline) == _body(literal + b"\x8a" * (2 * len(markers)))
    for tape in (
        literal,
        end + begin,
        begin,
        markers * 2,
        begin.replace(b"0", b"1") + end,
        b"\xef\xff" + markers,
        b"\xfc" + markers,
        b"\xfb" + markers,
    ):
        with pytest.raises(ValueError):
            math_position_xdv(_body(tape), (0,), deadline=deadline)
    with pytest.raises(TimeoutError):
        math_position_xdv(shipout, (0, 0), deadline=time.monotonic() - 1)


def test_native_math_trace_retains_identity_without_changing_the_visual_page(tmp_path: Path) -> None:
    """Repeated mathematical expressions share content, never a source identity."""
    root = tmp_path
    tmp_path = root / "output/readiness/math-trace"
    tmp_path.mkdir(parents=True)
    env = dict(os.environ, openin_any="p", openout_any="p")
    for var in ("TEXMFHOME", "TEXMFCONFIG", "TEXMFVAR", "TEXMFLOCAL"):
        private = tmp_path / var.lower()
        private.mkdir()
        env[var] = str(private)

    def run(*cmd: str) -> None:
        subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, check=True, timeout=15)

    def bind(name: str) -> dict[str, str]:
        path = tmp_path / name
        return {"path": path.relative_to(root).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    deadline = time.monotonic() + 50
    tex = r"\documentclass{article}\pagestyle{empty}\begin{document}First \(x^2-2\). Second \(x^2-2\).\end{document}"
    nodes = tuple(ScientificMath(f"blocks/{index}", "x^2-2", "InlineMath", "body", "", "") for index in (0, 1))
    marked, bindings, blockers = instrument_source_math_positions(tex, nodes)
    assert not blockers and len(bindings) == 2
    for label, source in (("plain", tex), ("oracle", marked)):
        (tmp_path / f"{label}.tex").write_text(source)
        run("xelatex", "-no-pdf", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", f"{label}.tex")
    positions = source_math_positions_from_aux((tmp_path / "oracle.aux").read_bytes(), bindings)
    tape = (tmp_path / "oracle.xdv").read_bytes()
    observed = tuple(row["mcid"] for row in positions)
    assert observed == (0, 1)
    with pytest.raises(ValueError, match="shipout"):
        math_position_xdv(tape, (1, 0), deadline=deadline)
    (tmp_path / "visual.xdv").write_bytes(math_position_xdv(tape, observed, deadline=deadline))
    for role, name in (("plain", "plain"), ("oracle", "oracle.trace"), ("visual", "oracle")):
        run("xdvipdfmx", "-o", f"{name}.pdf", f"{role}.xdv")
    for name in ("plain", "oracle"):
        run("pdftoppm", "-r", "150", "-png", "-singlefile", f"{name}.pdf", name)
    native = (tmp_path / "oracle.pdf").read_bytes()
    trace = (tmp_path / "oracle.trace.pdf").read_bytes()
    parity = inspect_pdf_reference_parity(
        native,
        (tmp_path / "plain.pdf").read_bytes(),
        ((tmp_path / "oracle.png").read_bytes(),),
        ((tmp_path / "plain.png").read_bytes(),),
        deadline=deadline,
    )
    assert parity["status"] == "pass", parity
    paint = source_math_paint_from_pdf(trace, bindings, deadline=deadline, position_pdf=native)
    assert [row["mcid"] for row in paint] == [0, 1]
    assert all(len(row["glyphs"]) == 4 for row in paint)
    _check_thin_stroke(native, tmp_path / "oracle.png", paint[0]["glyphs"][2], deadline)
    job = {"pdf": bind("oracle.pdf"), "aux": bind("oracle.aux"), "math_trace_pdf": bind("oracle.trace.pdf")}
    aux = tmp_path / "oracle.aux"
    original = aux.read_bytes()
    diagnostic = {"sha256": job["aux"]["sha256"], "bytes": len(original)}
    custody = {"diagnostic_outputs": {"aux": diagnostic}}
    reference = json.loads(
        json.dumps(
            {
                "math_bindings": bindings,
                "math_positions": positions,
                "math_paint": paint,
                "references": {"instrumented": {**job, "dependency_custody": custody}},
            }
        )
    )
    assert replay._final_auxiliary(reference["references"]["instrumented"], SnapshotReader(root)).content == original
    replay._verify_source_math_records(reference, SnapshotReader(root), deadline=deadline)
    replay._verify_math_ledger(reference, {"math_bindings": list(bindings), "math_positions": list(positions)})
    for key in ("math_positions", "math_paint"):
        altered = {**reference, key: reference[key][::-1]}
        with pytest.raises(ValueError, match=key):
            replay._verify_source_math_records(altered, SnapshotReader(root), deadline=deadline)
    with pytest.raises(ValueError, match="lost"):
        source_math_paint_from_pdf(native, bindings, deadline=deadline)

    # Shift one real start by one scaled point. Both marker order and the PDF bytes stay identical.
    x = positions[0]["start_sp"][0]
    prefix = rb"\NativeSourceMathPosition{M000000-start}{"
    shifted = original.replace(prefix + str(x).encode() + b"}", prefix + str(x + 1).encode() + b"}", 1)
    assert shifted != original and len(shifted) == len(original)
    aux.write_bytes(shifted)
    altered = json.loads(json.dumps(reference))
    retained = altered["references"]["instrumented"]
    retained["aux"] = bind("oracle.aux")
    altered["math_positions"] = list(source_math_positions_from_aux(shifted, bindings))
    assert tuple(row["mcid"] for row in altered["math_positions"]) == observed
    reader = SnapshotReader(root)
    with pytest.raises(ValueError, match="compiler observation"):
        replay._final_auxiliary(retained, reader)
    observation = retained["dependency_custody"]["diagnostic_outputs"]["aux"]
    observation.update(sha256=retained["aux"]["sha256"], bytes=len(shifted) + 1)
    with pytest.raises(ValueError, match="compiler observation"):
        replay._final_auxiliary(retained, reader)
    observation["bytes"] = len(shifted)
    # Even a self-consistent replacement of the AUX and all local rows must disagree with fresh shipout.
    assert replay._final_auxiliary(retained, reader).content == shifted
    replay._verify_source_math_records(altered, reader, deadline=deadline)
    with pytest.raises(ValueError, match="math_positions"):
        replay._verify_math_ledger(altered, reference)


def _check_thin_stroke(pdf: bytes, raster: Path, minus: dict, deadline: float) -> None:
    """Whole-page verification must catch a one-pixel plus stem even with identical glyph metadata."""
    from io import BytesIO

    from PIL import Image, ImageDraw

    assert minus["text"] in {"−", "-"}
    x = round((minus["x0"] + minus["x1"]) * 75 / 72)
    y = round((minus["top"] + minus["bottom"]) * 75 / 72)
    altered = BytesIO()
    with Image.open(raster) as original:
        page = original.convert("RGB")
        ImageDraw.Draw(page).line((x, y - 6, x, y + 6), fill="black", width=1)
        page.save(altered, format="PNG")
    report = inspect_pdf_reference_parity(pdf, pdf, (altered.getvalue(),), (raster.read_bytes(),), deadline=deadline)
    assert report["pages"][0]["glyphs_match"]
    assert report["findings"] == [{"code": "pdf.reference.pixels", "page": 1}]
