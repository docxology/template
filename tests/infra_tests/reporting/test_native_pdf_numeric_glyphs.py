"""A correct extracted number still needs visible paint at each numeral and sign."""

from __future__ import annotations

import time
from io import BytesIO
from pathlib import Path

from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.reporting.native_format_acceptance_checks import audit_pdf_raster, parse_native_bytes
from infrastructure.reporting.native_format_content_contracts import content_contract_from_bytes
from infrastructure.reporting.native_format_pdf_oracles import inspect_pdf_content
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

_VALUE = "-1.2226e+14"
_PREFIX = "Measured offset "
_TEXT = _PREFIX + _VALUE + " mV."


def _measurement(covered: tuple[int, ...]) -> bytes:
    """Paint an opaque rectangle over just one glyph per page after drawing the text."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen.canvas import Canvas

    stream = BytesIO()
    page = Canvas(stream, pagesize=(360, 180), invariant=1)
    for position in covered or (None,):
        page.setFont("Helvetica", 16)
        page.drawString(35, 98, _TEXT)
        if position is not None:
            left = 35 + stringWidth(_PREFIX + _VALUE[:position], "Helvetica", 16)
            width = stringWidth(_VALUE[position], "Helvetica", 16)
            page.setFillColorRGB(1, 1, 1)
            page.rect(left, 95, width, 17, stroke=0, fill=1)
            if position == 0:
                # A dark stroke at the edge of the empty minus box must not
                # let an adjacent glyph stand in for the missing sign.
                page.setFillColorRGB(0, 0, 0)
                page.rect(left + width - 0.5, 98, 0.5, 10, stroke=0, fill=1)
        page.showPage()
    page.save()
    return stream.getvalue()


def test_extracted_numeric_text_requires_individually_visible_glyphs(tmp_path: Path) -> None:
    import pdfplumber

    deadline = time.monotonic() + 90
    contract = content_contract_from_bytes("numeric", (("source.md", _TEXT.encode()),))
    for run, covered in enumerate(((), (0, 1, 2, 6, 7, 8, 9))):
        directory = tmp_path / "output/readiness/numeric" / str(run)
        directory.mkdir(parents=True, mode=0o700)
        path = directory / "test.pdf"
        path.write_bytes(_measurement(covered))
        reader = SnapshotReader(tmp_path)
        pdf = reader.read(path.relative_to(tmp_path).as_posix())
        with pdfplumber.open(BytesIO(pdf.content)) as document:
            assert [page.extract_text() for page in document.pages] == [_TEXT] * (len(covered) or 1)
        raster = audit_pdf_raster(
            tmp_path,
            directory,
            pdf,
            parse_native_bytes("pdf", pdf.content),
            env=build_bounded_env(),
            deadline=deadline,
            run_id="e" * 32,
            ordinal=run,
        )
        pixels = tuple(reader.read(row["path"]).content for row in raster["rasters"])
        result = inspect_pdf_content(pdf.content, pixels, contract, deadline=deadline)
        assert not result["blockers"] and result["matches"]
        assert result["status"] == ("fail" if covered else "pass")
        words = result["supported_words"]
        rejected = result["findings"]
        assert [entry["code"] for entry in rejected] == ["pdf.visual.invisible"] * len(covered)
        assert [words[entry["word_index"]]["page"] for entry in rejected] == list(range(1, len(covered) + 1))
        assert [entry["glyph_index"] for entry in rejected] == list(covered)
        assert all(words[entry["word_index"]]["luminance_range"] > 32 for entry in rejected)
