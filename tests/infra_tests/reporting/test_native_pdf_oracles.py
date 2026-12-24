"""Actual valid-PDF semantic, geometry and localized visibility controls."""

from __future__ import annotations

import base64
import copy
import io
import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.core.implementation_custody import bytecode_audit_bootstrap
from infrastructure.project.public_acceptance_evidence import read_json, write_json, runtime_identity
from infrastructure.core.pipeline.fingerprints import paths_digest
from infrastructure.reporting.native_format_portable_custody import producer_custody, validate_producer_custody
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record, parse_native_bytes
from infrastructure.reporting.native_format_acceptance_contracts import (
    create_private_native_directory,
    native_environment,
)
from infrastructure.reporting.native_format_acceptance_validation import _pdf_controls
from infrastructure.reporting.native_format_acceptance_evidence import _tool
from infrastructure.reporting.native_format_acceptance_worker import _pdf_oracle_control
from infrastructure.reporting.native_format_content_contracts import (
    ContentBlock,
    NativeContentContract,
    content_contract_from_bytes,
    semantic_content_contract_from_ast,
    text_tokens,
)
from infrastructure.reporting.native_format_pdf_oracles import (
    PDF_CONTROL_CODES,
    _font_floor_violates,
    _match_across_page_break,
    _match_joined_fragment,
    _match_words,
    inspect_pdf_content,
    pdf_control_bytes,
    pdf_control_contract,
    require_pdf_control_result,
)
from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

REPO = Path(__file__).resolve().parents[3]
# Strict replay authenticates every retained native tool receipt against the
# externally admitted Source and original launch custodian. Receipt DATA and a
# bare SnapshotReader never hold them, so replay refuses before opening the first
# signed fixture child. Checks before that point are asserted for their own
# reason; shared checks after it are exercised as candidate DATA only.
UNADMITTED = "externally admitted source and original launch custody"


def test_hyphenated_word_with_leading_punctuation_matches_source_tokens() -> None:
    tokens = ("Reproducible", "research", ".", "[", "Gandrud", ",", "2018", "]")
    contract = NativeContentContract(
        "invented:citation-wrap",
        (("invented.md", "0" * 64),),
        (ContentBlock("blocks/0/c/text/0", "body", 0, tokens),),
        (),
    )
    words = []
    for text, top in (
        ("Reproducible", 0.0),
        ("research", 0.0),
        (".", 0.0),
        ("[Gan-", 0.0),
        ("drud,", 20.0),
        ("2018", 20.0),
        ("]", 20.0),
    ):
        words.append(
            {
                "text": text,
                "tokens": text_tokens(text),
                "page": 1,
                "box": [10.0, top, 50.0, top + 10.0],
            }
        )
    matches, findings, token_count, required, _, _ = _match_words(words, contract, None, time.monotonic() + 10)
    assert findings == []
    assert token_count == len(tokens)
    assert required == set(range(len(words)))
    assert matches == [
        {
            "block_id": "blocks/0/c/text/0",
            "token_span": [0, len(tokens)],
            "word_indices": [0, 1, 2, 3, 4, 5, 6],
            "token_word_indices": [0, 1, 2, 3, 4, 4, 5, 6][: len(tokens)],
        }
    ]


def _invented_pdf(pages: list[list[tuple[str, float]]]) -> bytes:
    """Fixed one-font PDF pages; each row is (text, font size) in painting order."""
    from pypdf import PdfWriter
    from pypdf.generic import ContentStream, DictionaryObject, NameObject

    writer = PdfWriter()
    writer.metadata = None
    for rows in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
                NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        drawing = []
        y = 720.0
        for text, size in rows:
            escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            drawing.append(f"BT /F1 {size:g} Tf 1 0 0 1 72 {y:g} Tm ({escaped}) Tj ET")
            y -= size + 6
        content = ContentStream(None, writer)
        content.set_data(("\n".join(drawing) + "\n").encode("ascii"))
        page.replace_contents(content)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _invented_rasters(pdf: bytes) -> tuple[bytes, ...]:
    """White 150-dpi pages with a dark inset inside every extracted word box."""
    import pdfplumber
    from PIL import Image, ImageDraw

    scale = 150 / 72
    rasters = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            media = tuple(float(item) for item in page.mediabox)
            image = Image.new("L", (round(media[2] * scale), round(media[3] * scale)), 255)
            draw = ImageDraw.Draw(image)
            for word in page.extract_words(use_text_flow=True, expand_ligatures=False, x_tolerance=1.4):
                x0, top, x1, bottom = (float(word[key]) for key in ("x0", "top", "x1", "bottom"))
                left, right = x0 * scale + (x1 - x0) * scale * 0.15, x1 * scale - (x1 - x0) * scale * 0.15
                upper, lower = (
                    top * scale + (bottom - top) * scale * 0.15,
                    bottom * scale - (bottom - top) * scale * 0.15,
                )
                if right > left and lower > upper:
                    draw.rectangle([left, upper, right, lower], fill=0)
            output = io.BytesIO()
            image.save(output, format="PNG")
            rasters.append(output.getvalue())
    return tuple(rasters)


pytestmark = pytest.mark.timeout(600)


def test_actual_pdf_bytes_are_independent_of_epoch_in_separate_processes(tmp_path: Path) -> None:
    """Reproduce the worker/reader clock difference without changing parent state."""
    observed: list[dict[str, bytes]] = []
    deadline = time.monotonic() + 120
    for index, epoch in enumerate((None, "1700000000", "946684800")):
        prefix = tmp_path / f"epoch-{index}-bytecode"
        prefix.mkdir()
        environment = build_bounded_env()
        environment.pop("SOURCE_DATE_EPOCH", None)
        if epoch is not None:
            environment["SOURCE_DATE_EPOCH"] = epoch
        code = bytecode_audit_bootstrap((REPO / "infrastructure",), prefix)
        code += (
            "import base64,json,os,sys\nfrom pathlib import Path\n"
            "sys.path.insert(0,sys.argv[1])\n"
            "from infrastructure.reporting.native_format_pdf_oracles import PDF_CONTROL_CODES,pdf_control_bytes\n"
            "before=os.environ.get('SOURCE_DATE_EPOCH')\n"
            "documents={name:base64.b64encode(pdf_control_bytes(name)).decode('ascii') for name in PDF_CONTROL_CODES}\n"
            "_audit_scope['verify_executed_source_code'](Path(sys.argv[1])/'infrastructure',Path(sys.pycache_prefix))\n"
            "print(json.dumps({'epoch_before':before,'epoch_after':os.environ.get('SOURCE_DATE_EPOCH'),"
            "'documents':documents},sort_keys=True))\n"
        )
        result = run_bounded_subprocess(
            (sys.executable, "-I", "-X", f"pycache_prefix={prefix}", "-c", code, str(REPO)),
            cwd=tmp_path,
            env=environment,
            timeout=min(40, deadline - time.monotonic()),
        )
        assert result.returncode == result.original_returncode == 0, result.stderr
        assert result.timed_out is result.custody_refused is False
        payload = json.loads(result.stdout)
        assert payload["epoch_before"] == payload["epoch_after"] == epoch
        assert set(payload["documents"]) == set(PDF_CONTROL_CODES)
        documents = {name: base64.b64decode(raw, validate=True) for name, raw in payload["documents"].items()}
        for raw in documents.values():
            assert parse_native_bytes("pdf", raw)["pages"] == 1
        assert len(set(documents.values())) == len(PDF_CONTROL_CODES)
        observed.append(documents)
    assert observed[0] == observed[1] == observed[2]
    assert observed[0] == {name: pdf_control_bytes(name) for name in PDF_CONTROL_CODES}


@pytest.fixture(scope="module")
def actual_pdf_controls(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """All five actual children share one finite source-independent fixture clock."""
    root = tmp_path_factory.mktemp("actual-native-pdf")
    directory = root / "output/readiness/controls"
    create_private_native_directory(root, directory)
    nonce = "c" * 32
    deadline = time.monotonic() + 450
    env = native_environment(REPO, Path(sys.executable), directory)
    runtime = runtime_identity()
    source_digest = paths_digest((REPO / "infrastructure",), source=True)
    custody = validate_producer_custody(producer_custody(root, runtime, source_digest), runtime, source_digest)
    versions = {
        name: native_tool_record(
            root, directory, name, ["-v"], env=env, deadline=deadline, run_id=nonce, purpose=f"version-{name}"
        )
        for name in ("pdftoppm", "pdffonts")
    }
    controls = [_pdf_oracle_control(root, directory, nonce, name, env, deadline) for name in PDF_CONTROL_CODES]
    # The positive baseline must have completed before the mutated valid inputs.
    assert controls[0]["expected_exit_code"] == controls[0]["observed_exit_code"] == 0
    return {
        "root": root,
        "directory": directory,
        "nonce": nonce,
        "deadline": deadline,
        "controls": controls,
        "versions": versions,
        "runtime": runtime,
        "custody": custody,
    }


def test_source_tokens_preserve_signs_numeric_units_and_punctuation() -> None:
    assert text_tokens("offset -3.25 mV; +4% ≠ 5.0 ms") == (
        "offset",
        "-",
        "3",
        ".",
        "25",
        "mV",
        ";",
        "+",
        "4",
        "%",
        "≠",
        "5",
        ".",
        "0",
        "ms",
    )
    assert text_tokens("e\u0301  ﬁ") == ("é", "fi")
    assert text_tokens("-3.25 mV") != text_tokens("3.25 mv")


def test_source_contract_keeps_order_occurrences_and_current_hashes() -> None:
    raw = b"# Observation\n\nOffset -3.25 mV.\n\n- Offset -3.25 mV.\n"
    first = content_contract_from_bytes("manuscript:pdf", (("01.md", raw),))
    changed = content_contract_from_bytes("manuscript:pdf", (("01.md", raw.replace(b"-3.25", b"-8.25")),))
    assert [block.id for block in first.blocks] == ["01.md:1", "01.md:3", "01.md:5"]
    assert [block.kind for block in first.blocks] == ["heading", "body", "body"]
    assert first.blocks[1].tokens == first.blocks[2].tokens
    assert first.digest != changed.digest and first.sources != changed.sources
    assert first.blockers == ()


def test_math_markup_and_zero_collection_stay_explicitly_blocked() -> None:
    contract = content_contract_from_bytes("manuscript:pdf", (("math.md", b"$x=-3.25$ [@citation]\n"),))
    assert contract.blocks == ()
    assert any("math/citation" in reason for reason in contract.blockers)
    assert "no supported source-text obligations collected" in contract.blockers
    with pytest.raises(ValueError, match="source-byte budget"):
        content_contract_from_bytes("manuscript:pdf", (("oversized.md", b"a" * (4 * 1024 * 1024 + 1)),))
    metadata = content_contract_from_bytes(
        "manuscript:pdf", (("metadata.md", b"---\ntitle: Private metadata projection\n---\n\nVisible body.\n"),)
    )
    assert len(metadata.blocks) == 1 and metadata.blocks[0].tokens == ("Visible", "body", ".")
    assert any("metadata-frontmatter" in reason for reason in metadata.blockers)


def test_crossref_section_reference_projects_out_of_the_literal_expectation() -> None:
    raw = (
        b"# Introduction\n\nThe remainder of the paper specifies the mechanisms (@sec:methodology), "
        b"reports the matched-budget comparison and the per-mechanism ablation with the numbers our "
        b"scripts actually produce (@sec:results), states the scope and limits of those claims "
        b"(@sec:scope), and documents reproduction (@sec:reproducibility).\n"
    )
    contract = content_contract_from_bytes("manuscript:pdf", (("01.md", raw),))
    assert contract.blockers == ()
    body = [block for block in contract.blocks if block.kind == "body"]
    assert [block.id for block in body] == ["01.md:3", "01.md:3#2", "01.md:3#3", "01.md:3#4", "01.md:3#5"]
    assert body[0].tokens[:2] == ("The", "remainder") and body[0].tokens[-1] == "mechanisms"
    assert body[1].tokens[:3] == (",", "reports", "the")
    assert body[2].tokens[:2] == (",", "states")
    assert body[3].tokens[:3] == (",", "and", "documents")
    assert body[4].tokens == (".",)
    assert all(not any(token.startswith("@") or "(sec" in token for token in block.tokens) for block in body)


def test_empty_bibliography_div_retains_its_blocker_and_only_consumes_the_exact_pair() -> None:
    source = "projects/templates/template_pitch_deck/manuscript/99_references.md"
    raw = (REPO / source).read_bytes()
    pair = b"::: {#refs}\n:::"
    assert pair in raw
    contract = content_contract_from_bytes("manuscript:pdf", ((source, raw),))
    line = raw[: raw.index(pair)].count(b"\n") + 1
    assert f"{source}:{line}: markup/math/citation projection unsupported" in contract.blockers
    assert not any(block.line == line + 1 for block in contract.blocks)
    mixed = b"Before.\n\n" + pair + b"\n\nAfter."
    projected = content_contract_from_bytes("manuscript:pdf", (("example.md", mixed),))
    assert projected.blockers == ("example.md:3: markup/math/citation projection unsupported",)
    assert [(b.line, b.tokens) for b in projected.blocks] == [(1, ("Before", ".")), (6, ("After", "."))]
    for close in (
        b":::",
        b"::: {#other}\n:::",
        b"::: {#refs}\nVisible.\n:::",
        b"::: {#refs}\n::::",
        b" ::: {#refs}\n:::",
        b"Text.\n" + pair,
        pair + b"\nText.",
    ):
        other = content_contract_from_bytes("manuscript:pdf", (("example.md", close),))
        assert any(b.tokens.count(":") >= 3 for b in other.blocks), close
        assert other.sources != projected.sources
        if b"Visible." in close:
            assert any("Visible" in b.tokens for b in other.blocks)


def test_email_at_sign_stays_a_literal_expectation() -> None:
    contract = content_contract_from_bytes("manuscript:pdf", (("contact.md", b"Write to name@example.com today.\n"),))
    assert contract.blockers == ()
    body = [block for block in contract.blocks if block.kind == "body"]
    assert len(body) == 1
    assert "@" in body[0].tokens and "example" in body[0].tokens


def test_page_break_recovery_accepts_a_single_token_suffix() -> None:
    expected = tuple(f"tok{index}" for index in range(33)) + ("wide",)
    tokens = expected[:33] + ("17", "wide")
    owners = list(range(len(tokens)))
    words = [{"page": 2 if index == len(tokens) - 1 else 1} for index in range(len(tokens))]
    assert _match_across_page_break(tokens, owners, words, expected, 0, time.monotonic() + 30) == (
        0,
        list(range(33)) + [34],
    )


def test_wrapped_word_fragment_is_rejoined_only_for_the_expected_stream() -> None:
    expected = text_tokens("The long HandshakeEventuallyResolves token appears here .")
    tokens = text_tokens("The long HandshakeEventuallyResolve s token appears here .")
    owners = list(range(len(tokens)))
    words = [
        {
            "text": token,
            "tokens": (token,),
            "page": 1,
            "box": (24.0, 100.0 + index, 120.0, 110.0 + index),
            "fonts": ("Helvetica",),
            "min_font_pt": 12.0,
        }
        for index, token in enumerate(tokens)
    ]
    # Put the final "s" on a new line at the left margin.
    words[2]["box"] = (122.0, 100.0, 260.0, 110.0)
    words[3]["box"] = (24.0, 112.0, 30.0, 122.0)
    hit = _match_joined_fragment(tokens, owners, words, expected, 0, time.monotonic() + 30)
    assert hit is not None
    index, token_words, end = hit
    assert index == 0 and end == len(tokens) and len(token_words) == len(expected)
    assert token_words[2] == 3


def test_wrapped_word_fragment_rejoins_a_hyphenated_previous_word() -> None:
    expected = text_tokens("Redundant re - probes")
    tokens = text_tokens("Redundant re-pro bes")
    owners = [0, 1, 1, 1, 2]
    words = [
        {
            "text": "Redundant",
            "tokens": ("Redundant",),
            "page": 1,
            "box": (495.894, 584.278, 544.203, 594.241),
            "fonts": ("F",),
            "min_font_pt": 12.0,
        },
        {
            "text": "re-pro",
            "tokens": ("re", "-", "pro"),
            "page": 1,
            "box": (547.520, 584.278, 573.592, 594.241),
            "fonts": ("F",),
            "min_font_pt": 12.0,
        },
        {
            "text": "bes",
            "tokens": ("bes",),
            "page": 1,
            "box": (495.894, 596.233, 509.782, 606.196),
            "fonts": ("F",),
            "min_font_pt": 12.0,
        },
    ]
    hit = _match_joined_fragment(tokens, owners, words, expected, 0, time.monotonic() + 30)
    assert hit is not None
    index, token_words, end = hit
    assert index == 0 and end == len(tokens)
    # The already matched "re"/"-"/"pro" tokens keep the previous word; the
    # merged "probes" token carries the continuation word's geometry.
    assert token_words == [0, 1, 1, 2]


def test_wrapped_header_cell_keeps_its_two_line_band_without_alignment_findings() -> None:
    from infrastructure.reporting.native_format_pdf_semantic_plan import PDFSemanticPlan
    from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_table_geometry

    clean = "blocks/0/c/3/1/0/1/1/4/0/c/text/0"
    optimum = "blocks/0/c/3/1/0/1/2/4/0/c/text/0"
    used = "blocks/0/c/3/1/0/1/3/4/0/c/text/0"

    def cell(identity: str, column: int, text_id: str) -> dict[str, Any]:
        return {
            "identity": identity,
            "column": column,
            "row_span": 1,
            "column_span": 1,
            "text_ids": [text_id],
            "occurrence_ids": [],
        }

    plan = PDFSemanticPlan(
        artifact_id="invented:header",
        source_ast_sha256="0" * 64,
        sources=(("invented.md", "0" * 64),),
        text=(
            ContentBlock(clean, "body", 0, text_tokens("Clean metric")),
            ContentBlock(optimum, "body", 0, text_tokens("Experiments to optimum")),
            ContentBlock(used, "body", 0, text_tokens("Experiments used")),
        ),
        notes=(),
        occurrences=(),
        tables=(
            {
                "identity": "blocks/0",
                "columns": 3,
                "rows": [
                    {
                        "row": 0,
                        "group": "head",
                        "cells": [
                            cell("blocks/0/c/3/1/0/1/1", 0, clean),
                            cell("blocks/0/c/3/1/0/1/2", 1, optimum),
                            cell("blocks/0/c/3/1/0/1/3", 2, used),
                        ],
                    }
                ],
            },
        ),
        blockers=(),
    )
    # Extracted word boxes of the retained receipt: "Clean metric" and
    # "Experiments used" sit on line 2 while "Experiments to o" is line 1 and
    # the wrapped "ptimum" fragment is line 2.
    words = [
        {"word_index": 0, "page": 1, "box_pt": [220.016, 596.233, 244.924, 606.196]},
        {"word_index": 1, "page": 1, "box_pt": [248.243, 596.233, 275.936, 606.196]},
        {"word_index": 2, "page": 1, "box_pt": [311.978, 584.278, 366.720, 594.241]},
        {"word_index": 3, "page": 1, "box_pt": [370.027, 584.278, 378.888, 594.241]},
        {"word_index": 4, "page": 1, "box_pt": [382.198, 584.278, 387.186, 594.241]},
        {"word_index": 5, "page": 1, "box_pt": [311.978, 596.233, 346.297, 606.196]},
        {"word_index": 6, "page": 1, "box_pt": [403.936, 596.233, 458.676, 606.196]},
        {"word_index": 7, "page": 1, "box_pt": [462.002, 596.233, 481.425, 606.196]},
    ]

    def observe(optimum_words: list[int]) -> dict[str, Any]:
        return inspect_pdf_table_geometry(
            plan,
            {
                "matches": [
                    {"block_id": clean, "word_indices": [0, 1]},
                    {"block_id": optimum, "word_indices": optimum_words},
                    {"block_id": used, "word_indices": [6, 7]},
                ],
                "supported_words": words,
            },
            deadline=time.monotonic() + 30,
        )

    # The continuation-owned merged token puts the wrapped cell's box on both
    # baselines, so the legitimate two-line header band has no findings.
    corrected = observe([2, 3, 5])
    assert corrected["findings"] == []
    assert corrected["rows"][0]["cells"][1]["box_pt"] == [311.978, 584.278, 378.888, 606.196]
    # The pre-fix attribution kept the merged token on line 1 only, which is
    # the exact false row-alignment mechanism this recovery must prevent.
    stale = observe([2, 3, 4])
    assert [row["code"] for row in stale["findings"]] == ["pdf.table.row.alignment"] * 2


def test_wrapped_word_reassembly_requires_an_expected_continuation() -> None:
    tokens = text_tokens("The long HandshakeEventuallyResolve s token")
    owners = list(range(len(tokens)))
    words = [
        {
            "text": token,
            "tokens": (token,),
            "page": 1,
            "box": (24.0, 100.0, 120.0, 110.0),
            "fonts": ("F",),
            "min_font_pt": 12.0,
        }
        for token in tokens
    ]
    words[2]["box"] = (122.0, 100.0, 260.0, 110.0)
    words[3]["box"] = (24.0, 112.0, 30.0, 122.0)
    expected = text_tokens("The long HandshakeEventuallyResolves different continuation")
    assert _match_joined_fragment(tokens, owners, words, expected, 0, time.monotonic() + 30) is None


def test_font_floor_uses_base_glyph_size_not_superscript_minimum() -> None:
    assert not _font_floor_violates({"max_font_pt": 9.963, "min_font_pt": 6.974})
    assert _font_floor_violates({"max_font_pt": 8.0, "min_font_pt": 8.0})


def test_floating_caption_matches_without_advancing_the_ordered_cursor() -> None:
    pdf = _invented_pdf([[("Intro", 12.0), ("Body gamma", 12.0), ("Caption alpha", 12.0)]])
    rasters = _invented_rasters(pdf)
    contract = NativeContentContract(
        "invented:caption",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/0", "heading", 0, text_tokens("Intro")),
            ContentBlock("blocks/1", "caption", 0, text_tokens("Caption alpha")),
            ContentBlock("blocks/2", "body", 0, text_tokens("Body gamma")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []
    assert {row["block_id"] for row in oracle["matches"]} == {"blocks/0", "blocks/1", "blocks/2"}


def test_bookend_kind_exempts_small_front_matter_but_not_body_text() -> None:
    pdf = _invented_pdf([[("Bookend tiny table", 8.0), ("Body tiny text", 8.0)]])
    rasters = _invented_rasters(pdf)
    contract = NativeContentContract(
        "invented:bookend",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/0", "bookend", 0, text_tokens("Bookend tiny table")),
            ContentBlock("blocks/1", "body", 0, text_tokens("Body tiny text")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    body = next(row for row in oracle["matches"] if row["block_id"] == "blocks/1")
    assert oracle["findings"] == [
        {"code": "pdf.layout.font", "word_index": index} for index in sorted(body["word_indices"])
    ]


def test_semantic_ast_and_plan_classify_transmission_bookend_blocks() -> None:
    def cell(text: str) -> list[object]:
        return [["", [], []], {"t": "AlignDefault"}, 1, 1, [{"t": "Plain", "c": [{"t": "Str", "c": text}]}]]

    table = {
        "t": "Table",
        "c": [
            ["", [], []],
            [None, [{"t": "Plain", "c": [{"t": "Str", "c": "Caption"}]}]],
            [[{"t": "AlignDefault"}, {"t": "ColWidthDefault"}]] * 1,
            [["", [], []], [[["", [], []], [cell("Header")]]]],
            [],
            [["", [], []], []],
        ],
    }
    document = {
        "pandoc-api-version": [1, 23, 1],
        "meta": {},
        "blocks": [
            {"t": "RawBlock", "c": ["latex", "\\begin{samepage}\n\\scriptsize"]},
            table,
            {"t": "RawBlock", "c": ["latex", "\\end{samepage}"]},
            {"t": "Para", "c": [{"t": "Str", "c": "Body"}]},
        ],
    }
    ast = json.dumps(document).encode()
    sources = (("01.md", b"# Introduction\n\nBody\n"),)
    contract = semantic_content_contract_from_ast("invented:pdf", sources, ast)
    kinds = {block.id: block.kind for block in contract.blocks}
    assert kinds["ast:blocks/3/c:text:0"] == "body"
    table_blocks = [block for block in contract.blocks if block.id.startswith("ast:blocks/1/")]
    assert table_blocks and all(block.kind == "bookend" for block in table_blocks)
    plan = compile_pdf_semantic_plan("invented:pdf", sources, ast)
    assert plan.text[-1].kind == "body"
    assert all(block.kind in {"bookend", "caption"} for block in plan.text[:-1])
    assert any(block.kind == "bookend" and block.tokens == ("Header",) for block in plan.text)


@pytest.mark.parametrize("name", tuple(PDF_CONTROL_CODES))
def test_actual_valid_pdf_reaches_exact_intended_observer(name: str, actual_pdf_controls: dict[str, Any]) -> None:
    fixture = actual_pdf_controls
    control = next(row for row in fixture["controls"] if row["name"] == name)
    from infrastructure.reporting.readiness_artifact_graph import artifact_references
    from infrastructure.reporting.native_format_pdf_oracles import pdf_control_payload

    path = fixture["root"] / control["artifact"]["path"]
    raw = read_json(fixture["root"], path)
    assert raw["content_contract"] == pdf_control_payload()
    links = list(artifact_references(fixture["root"], path, raw, deadline=fixture["deadline"]))
    assert links and all(link.startswith("output/readiness/controls/") for link, _, _ in links)
    for link, digest, size in links:
        held = SnapshotReader(fixture["root"]).read(link)
        assert held.sha256 == digest and size in (None, len(held.content))
    artifact = raw["artifact"]
    reader = SnapshotReader(fixture["root"])
    pdf = reader.read(artifact["path"])
    assert pdf.content == pdf_control_bytes(name)
    assert parse_native_bytes("pdf", pdf.content)["pages"] == 1
    pixels = tuple(reader.read(item["path"]).content for item in artifact["raster"]["rasters"])
    oracle = inspect_pdf_content(pdf.content, pixels, pdf_control_contract(), deadline=time.monotonic() + 30)
    assert raw["pdf_content"] == oracle
    assert {finding["code"] for finding in oracle["findings"]} == (
        {PDF_CONTROL_CODES[name]} if PDF_CONTROL_CODES[name] else set()
    )
    code = require_pdf_control_result(name, oracle)
    process = read_json(fixture["root"], fixture["root"] / control["process_artifact"]["path"])
    assert raw["exit_code"] == process["exit_code"] == process["original_exit_code"] == code
    assert process["timed_out"] is process["custody_refused"] is False
    assert reader.unchanged()


def _replay_controls(fixture: dict[str, Any], controls: list[dict[str, Any]]) -> dict[str, Any]:
    """Run the strict control replay with only retained DATA and a bare reader."""
    reader = SnapshotReader(fixture["root"])
    versions = {
        name: read_json(fixture["root"], fixture["root"] / record["artifact"]["path"])
        for name, record in fixture["versions"].items()
    }
    return _pdf_controls(
        {"pdf_negative_controls": controls},
        reader,
        fixture["directory"],
        fixture["nonce"],
        "templates/template_newspaper",
        {"deadline_monotonic": fixture["deadline"]},
        versions,
        True,
        fixture["custody"],
        deadline=fixture["deadline"],
    )


def _refused_before_custody(fixture: dict[str, Any], controls: list[dict[str, Any]], reason: str) -> None:
    """The replay refuses tampered DATA for its own reason, not for absent custody."""
    with pytest.raises(ValueError, match=reason) as refused:
        _replay_controls(fixture, controls)
    assert not isinstance(refused.value, ProjectionSourceUnsupported)


def test_strict_reader_reconstructs_actual_pdf_controls(actual_pdf_controls: dict[str, Any]) -> None:
    """Reconstruction needs original launch custody; bare DATA never admits it."""
    fixture = actual_pdf_controls
    reader = SnapshotReader(fixture["root"])
    for name, record in fixture["versions"].items():
        with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
            _tool(record["artifact"], reader, fixture["nonce"], name, f"version-{name}", ["-v"])
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        _replay_controls(fixture, fixture["controls"])
    assert reader.unchanged()


def test_strict_reader_refuses_forged_baseline_observer_before_custody(actual_pdf_controls: dict[str, Any]) -> None:
    """Baseline observer DATA is checked before its raster tool receipts need custody."""
    fixture = actual_pdf_controls
    path = fixture["root"] / fixture["controls"][0]["artifact"]["path"]
    original = path.read_bytes()
    payload = read_json(fixture["root"], path)
    forged = copy.deepcopy(payload)
    forged["pdf_content"]["pdf_sha256"] = "0" * 64
    observation = {**payload["artifact"]["observation"], "pages": payload["artifact"]["observation"]["pages"] + 1}
    try:
        # Forged observer bytes under the retained genuine binding.
        write_json(fixture["root"], path, forged)
        _refused_before_custody(fixture, fixture["controls"], "bytes differ from their binding")
        # Rebound forgeries of the run identity and of the parsed PDF facts.
        for change, reason in (
            ({"run_id": "d" * 32}, "contract/run/name changed"),
            ({"artifact": {**payload["artifact"], "observation": observation}}, "did not actually parse successfully"),
        ):
            controls = copy.deepcopy(fixture["controls"])
            controls[0]["artifact"] = write_json(fixture["root"], path, {**payload, **change})
            _refused_before_custody(fixture, controls, reason)
    finally:
        path.write_bytes(original)


def test_missing_baseline_cannot_count(actual_pdf_controls: dict[str, Any]) -> None:
    fixture = actual_pdf_controls
    _refused_before_custody(fixture, fixture["controls"][1:], "absent or duplicated")


@pytest.mark.parametrize("obligation", ["forged-negative-observation", "wrong-process-exit-code"])
def test_pdf_control_tamper_rejection_needs_original_launch_custody(
    obligation: str, actual_pdf_controls: dict[str, Any]
) -> None:
    """Shared pure candidate DATA checks reject changes without granting custody."""
    from infrastructure.reporting.native_format_pdf_control_replay import _validate_pdf_control_candidate_observation
    from infrastructure.reporting.native_format_acceptance_evidence import _process
    from infrastructure.reporting.native_format_acceptance_contracts import WORKER_MODULE
    from infrastructure.reporting.native_format_portable_custody import producer_bootstrap, producer_path

    fixture = actual_pdf_controls
    control = next(item for item in fixture["controls"] if item["name"] == "changed-number")
    reader = SnapshotReader(fixture["root"])
    recorded_file = reader.read(control["artifact"]["path"])
    observed = recorded_file.json_object()
    pdf = reader.read(observed["artifact"]["path"])
    pixels = tuple(reader.read(item["path"]).content for item in observed["artifact"]["raster"]["rasters"])
    independent = inspect_pdf_content(pdf.content, pixels, pdf_control_contract(), deadline=fixture["deadline"])
    _validate_pdf_control_candidate_observation(observed["pdf_content"], independent)
    code = require_pdf_control_result("changed-number", independent)
    process = reader.read(control["process_artifact"]["path"]).json_object()
    args = [
        "--root",
        fixture["custody"]["root"],
        "--pdf-oracle-control",
        "changed-number",
        "--run-id",
        fixture["nonce"],
        "--control-output",
        str(producer_path(fixture["custody"], reader.root, recorded_file.path)),
        "--deadline-monotonic",
        str(fixture["deadline"]),
    ]
    command = producer_bootstrap(fixture["custody"], reader.root, fixture["runtime"], WORKER_MODULE, *args)
    _process(process, fixture["nonce"], command, code)
    controls = copy.deepcopy(fixture["controls"])
    changed_control = next(item for item in controls if item["name"] == "changed-number")
    if obligation == "forged-negative-observation":
        changed = copy.deepcopy(observed)
        changed["pdf_content"]["findings"] = []
        with pytest.raises(ValueError, match="semantic/geometry/pixel observations changed") as refused:
            _validate_pdf_control_candidate_observation(changed["pdf_content"], independent)
        path = recorded_file.path
        saved = path.read_bytes()
        changed_control["artifact"] = write_json(reader.root, path, changed)
    else:
        changed = copy.deepcopy(process)
        changed["original_exit_code"] = 0
        assert code != changed["original_exit_code"]
        with pytest.raises(ValueError, match="bound original outcome") as refused:
            _process(changed, fixture["nonce"], command, code)
        path = reader.root / control["process_artifact"]["path"]
        saved = path.read_bytes()
        changed_control["process_artifact"] = write_json(reader.root, path, changed)
    assert not isinstance(refused.value, ProjectionSourceUnsupported)
    try:
        with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
            _replay_controls(fixture, controls)
    finally:
        path.write_bytes(saved)
    with pytest.raises(ProjectionSourceUnsupported, match=UNADMITTED):
        _replay_controls(fixture, fixture["controls"])


def test_changed_consumed_source_cannot_reuse_positive_observation(actual_pdf_controls: dict[str, Any]) -> None:
    fixture = actual_pdf_controls
    raw = read_json(fixture["root"], fixture["root"] / fixture["controls"][0]["artifact"]["path"])
    reader = SnapshotReader(fixture["root"])
    pdf = reader.read(raw["artifact"]["path"])
    pixels = tuple(reader.read(item["path"]).content for item in raw["artifact"]["raster"]["rasters"])
    changed = content_contract_from_bytes(
        "invented-control:pdf",
        (("invented-public-control.md", b"# Invented public measurement\n\nMeasured offset -8.25 mV.\n"),),
    )
    observation = inspect_pdf_content(pdf.content, pixels, changed, deadline=time.monotonic() + 30)
    assert observation["status"] == "fail"
    assert {item["code"] for item in observation["findings"]} == {"pdf.content.missing"}
    assert observation["contract_digest"] != raw["pdf_content"]["contract_digest"]
    with pytest.raises(TimeoutError, match="finite deadline"):
        inspect_pdf_content(pdf.content, pixels, changed, deadline=time.monotonic() - 1)


def test_infrastructure_refusal_is_not_a_valid_pdf_negative() -> None:
    with pytest.raises(ValueError, match="exact intended diagnostic"):
        require_pdf_control_result(
            "changed-number",
            {"status": "fail", "blockers": [], "findings": [{"code": "infrastructure.launch-refused"}]},
        )


def test_norm_match_tokens_normalizes_inline_superscript_and_operator_glyphs() -> None:
    from infrastructure.reporting.native_format_pdf_oracles import _norm_match_tokens

    assert _norm_match_tokens(("Friedman¹", "578", "⋅", "91")) == ("Friedman1", "578", "·", "91")


def test_table_cell_literal_must_align_with_extracted_word_boundaries() -> None:
    pdf = _invented_pdf([[("Figure-quality report", 12.0), ("Figure registry", 12.0)]])
    rasters = _invented_rasters(pdf)
    cell_id = "blocks/183/c/3/1/0/1/1/4/0/c/text/0"
    contract = NativeContentContract(
        "invented:table-alignment",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/183/body", "body", 0, text_tokens("report")),
            ContentBlock(cell_id, "table:blocks/183:0:0", 0, text_tokens("Figure")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []
    cell = next(row for row in oracle["matches"] if row["block_id"] == cell_id)
    # "Figure-quality" is one extracted word; the cell occurrence is the whole
    # "Figure" word on the next line, not a subtoken of the hyphenated word.
    assert cell["token_span"] == [4, 5]


def test_prose_fragment_may_still_match_inside_an_extracted_word() -> None:
    pdf = _invented_pdf([[("Intro", 12.0), ("value. next", 12.0)]])
    rasters = _invented_rasters(pdf)
    contract = NativeContentContract(
        "invented:prose-fragment",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/0", "heading", 0, text_tokens("Intro")),
            ContentBlock("blocks/1", "body", 0, text_tokens("value")),
            ContentBlock("blocks/2", "body", 0, text_tokens(".")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []
    fragment = next(row for row in oracle["matches"] if row["block_id"] == "blocks/2")
    assert fragment["token_span"] == [2, 3]


@pytest.mark.parametrize(
    ("rows", "expected_words"),
    [
        ([("Intro", 12.0), ("EQUA-", 12.0), ("TOR show", 12.0)], text_tokens("EQUATOR show")),
        ([("Intro", 12.0), ("equa-", 12.0), ("tor show", 12.0)], text_tokens("equator show")),
        # A hyphen pair present in the source is not an artifact of the layout
        # writer and must stay split.
        ([("Intro", 12.0), ("self-", 12.0), ("evident next", 12.0)], text_tokens("self - evident next")),
    ],
)
def test_line_end_hyphen_merge_accepts_alphabetic_continuations(
    rows: list[tuple[str, float]], expected_words: tuple[str, ...]
) -> None:
    pdf = _invented_pdf([rows])
    rasters = _invented_rasters(pdf)
    contract = NativeContentContract(
        "invented:hyphen",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/0", "heading", 0, text_tokens("Intro")),
            ContentBlock("blocks/1", "body", 0, expected_words),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []


def test_page_break_recovery_prefers_the_nearest_continuation() -> None:
    expected = (".", "Hyperdimensional", "computing", "and", "vector", "symbolic", "architectures", "provide")
    # A citation end ("al.") and the paragraph's own sentence period both
    # precede a folio and the next-page continuation; the nearest period is the
    # real paragraph boundary.
    tokens = (
        "linked",
        "data",
        "al",
        ".",
        ".",
        "4",
        "Hyperdimensional",
        "computing",
        "and",
        "vector",
        "symbolic",
        "architectures",
        "provide",
    )
    owners = list(range(len(tokens)))
    words = [{"page": 4 if index < 5 else 5} for index in range(len(tokens))]
    assert _match_across_page_break(tokens, owners, words, expected, 0, time.monotonic() + 30) == (
        4,
        [4, 6, 7, 8, 9, 10, 11, 12],
    )


def test_caption_words_cannot_satisfy_an_ordered_table_cell() -> None:
    pdf = _invented_pdf([[("Threat model rows", 12.0), ("Threat", 12.0), ("Detail", 12.0)]])
    rasters = _invented_rasters(pdf)
    cell_id = "blocks/77/c/3/1/0/1/1/4/0/c/text/0"
    contract = NativeContentContract(
        "invented:caption-claim",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/77/c/1", "caption", 0, text_tokens("Threat model rows")),
            ContentBlock(cell_id, "table:blocks/77:0:0", 0, text_tokens("Threat")),
            ContentBlock("blocks/77/detail", "body", 0, text_tokens("Detail")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []
    cell = next(row for row in oracle["matches"] if row["block_id"] == cell_id)
    assert cell["token_span"] == [3, 4]


def test_caption_only_occurrence_leaves_the_ordered_cell_missing() -> None:
    pdf = _invented_pdf([[("Threat model rows", 12.0)]])
    rasters = _invented_rasters(pdf)
    cell_id = "blocks/77/c/3/1/0/1/1/4/0/c/text/0"
    contract = NativeContentContract(
        "invented:caption-only",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/77/c/1", "caption", 0, text_tokens("Threat model rows")),
            ContentBlock(cell_id, "table:blocks/77:0:0", 0, text_tokens("Threat")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == [{"code": "pdf.content.missing", "block_id": cell_id}]


def test_table_font_floor_accepts_authored_footnotesize_but_not_tiny_text() -> None:
    pdf = _invented_pdf([[("Table cell", 8.0), ("Body tiny text", 8.0), ("Tiny table cell", 5.0)]])
    rasters = _invented_rasters(pdf)
    contract = NativeContentContract(
        "invented:table-floor",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("blocks/77/c/3/1/0/1/1/4/0/c/text/0", "table:blocks/77:0:0", 0, text_tokens("Table cell")),
            ContentBlock("blocks/78", "body", 0, text_tokens("Body tiny text")),
            ContentBlock(
                "blocks/79/c/3/1/0/1/1/4/0/c/text/0", "table:blocks/79:0:0", 0, text_tokens("Tiny table cell")
            ),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, rasters, contract, deadline=time.monotonic() + 30)
    required = {
        row["block_id"]: row["word_indices"]
        for row in oracle["matches"]
        if row["block_id"] in {"blocks/78", "blocks/79/c/3/1/0/1/1/4/0/c/text/0"}
    }
    expected = sorted({index for indices in required.values() for index in indices})
    assert oracle["findings"] == [{"code": "pdf.layout.font", "word_index": index} for index in expected]
    assert oracle["matches"]


def test_bookend_table_geometry_is_skipped_but_body_table_geometry_is_not() -> None:
    from infrastructure.reporting.native_format_pdf_semantic_plan import PDFSemanticPlan
    from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_table_geometry

    def cell(identity: str, text_id: str) -> dict[str, Any]:
        return {
            "identity": identity,
            "column": 0,
            "row_span": 1,
            "column_span": 1,
            "text_ids": [text_id],
            "occurrence_ids": [],
        }

    def table(identity: str, context: str, text_id: str) -> dict[str, Any]:
        return {
            "identity": identity,
            "context": context,
            "columns": 1,
            "rows": [{"row": 0, "group": "body", "cells": [cell(identity + "/cell", text_id)]}],
        }

    plan = PDFSemanticPlan(
        artifact_id="invented:bookend-geometry",
        source_ast_sha256="0" * 64,
        sources=(("invented.md", "0" * 64),),
        text=(),
        notes=(),
        occurrences=(),
        tables=(table("blocks/5", "bookend", "blocks/5/missing"), table("blocks/77", "body", "blocks/77/missing")),
        blockers=(),
    )
    observed = inspect_pdf_table_geometry(
        plan,
        {"matches": [], "supported_words": []},
        deadline=time.monotonic() + 30,
    )
    assert observed["findings"] == [{"code": "pdf.table.cell.missing", "identity": "blocks/77/cell"}]
    assert [row["table_identity"] for row in observed["rows"]] == []


@pytest.mark.parametrize(("left", "rendered"), [("capped (", "capped (13.0)"), ("Figure (", "Figure (sec. 4)")])
def test_table_inline_fragments_may_share_words_with_nonliteral_content(left: str, rendered: str) -> None:
    pdf = _invented_pdf([[(rendered, 12.0), ("After", 12.0), (")", 12.0)]])
    parent = "blocks/109/c/4/0/3/1/1/1/4/0/c/text"
    cell = "table:blocks/109:1:1"
    contract = NativeContentContract(
        "invented:split-table-cell",
        (("invented.md", "0" * 64),),
        (
            ContentBlock(f"{parent}/0", cell, 0, text_tokens(left)),
            ContentBlock(f"{parent}/1", cell, 0, text_tokens(")")),
            ContentBlock("blocks/110", "body", 0, text_tokens("After")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, _invented_rasters(pdf), contract, deadline=time.monotonic() + 30)
    assert oracle["findings"] == []
    assert oracle["matches"][1]["token_span"][1] == len(text_tokens(rendered))


@pytest.mark.parametrize("invalid", ["pre-capped (13.0)", "capped (13.0)-suffix"])
def test_split_table_cell_still_requires_whole_outer_words(invalid: str) -> None:
    pdf = _invented_pdf([[(invalid, 12.0)]])
    parent = "blocks/109/c/4/0/3/1/1/1/4/0/c/text"
    cell = "table:blocks/109:1:1"
    contract = NativeContentContract(
        "invented:invalid-table-edge",
        (("invented.md", "0" * 64),),
        (
            ContentBlock(f"{parent}/0", cell, 0, text_tokens("capped (")),
            ContentBlock(f"{parent}/1", cell, 0, text_tokens(")")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, _invented_rasters(pdf), contract, deadline=time.monotonic() + 30)
    assert oracle["findings"]


def test_nonliteral_gap_does_not_authorize_partial_table_words() -> None:
    pdf = _invented_pdf([[("Figure-quality x word-count", 12.0)]])
    parent = "blocks/109/c/4/0/3/1/1/1/4/0/c/text"
    cell = "table:blocks/109:1:1"
    contract = NativeContentContract(
        "invented:unrelated-inline-content",
        (("invented.md", "0" * 64),),
        (
            ContentBlock(f"{parent}/0", cell, 0, text_tokens("Figure")),
            ContentBlock(f"{parent}/1", cell, 0, text_tokens("count")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, _invented_rasters(pdf), contract, deadline=time.monotonic() + 30)
    assert {finding["block_id"] for finding in oracle["findings"]} == {f"{parent}/0", f"{parent}/1"}


@pytest.mark.parametrize(
    ("next_cell", "next_parent"),
    [("table:blocks/109:1:2", "cell/0"), ("table:blocks/109:1:1", "cell/1")],
)
def test_parentheses_in_separate_cells_or_paragraphs_are_not_a_pair(next_cell: str, next_parent: str) -> None:
    pdf = _invented_pdf([[("capped (13.0)", 12.0)]])
    contract = NativeContentContract(
        "invented:independent-literals",
        (("invented.md", "0" * 64),),
        (
            ContentBlock("cell/0/text/0", "table:blocks/109:1:1", 0, text_tokens("capped (")),
            ContentBlock(f"{next_parent}/text/1", next_cell, 0, text_tokens(")")),
        ),
        (),
    )
    oracle = inspect_pdf_content(pdf, _invented_rasters(pdf), contract, deadline=time.monotonic() + 30)
    assert len(oracle["findings"]) == 2
