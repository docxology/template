"""Real-file census and missing-witness boundaries; no native owner is minted."""

from __future__ import annotations

import hashlib
import json
import time
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_oracle_axis_facts import (
    _component,
    _pages,
    _pdf,
    _pdf_current,
    _pdf_witness,
    _office_mermaid_reference,
    checked_current_pdf_reference,
    ordered_source_inputs,
)


def test_ordered_inputs_keep_exact_file_bytes_order_and_changed_digest(tmp_path: Path) -> None:
    first = tmp_path / "01_intro.md"
    second = tmp_path / "02_methods.md"
    first.write_bytes("α\r\nRepeated α\r\n".encode())
    second.write_bytes(b"methods\r\n")
    rows = [{"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in (first, second)]
    held = ordered_source_inputs(rows)
    assert held == tuple((row["path"], row["sha256"]) for row in rows)
    assert ordered_source_inputs(list(reversed(rows))) != held
    first.write_bytes(first.read_bytes().replace(b"\r\n", b"\n"))
    changed = [{"path": first.name, "sha256": hashlib.sha256(first.read_bytes()).hexdigest()}, rows[1]]
    assert ordered_source_inputs(changed) != held


@pytest.mark.parametrize(
    "value",
    [
        None,
        [],
        [{"path": "a.md", "sha256": "0" * 64}, {"path": "a.md", "sha256": "1" * 64}],
        [{"path": "/a.md", "sha256": "0" * 64}],
        [{"path": "../a.md", "sha256": "0" * 64}],
        [{"path": "a/../b.md", "sha256": "0" * 64}],
        [{"path": "a.md", "sha256": "G" * 64}],
        [{"path": "a.md", "sha256": "0" * 63}],
    ],
)
def test_missing_duplicate_escaping_or_invalid_census_refuses(value: object) -> None:
    assert ordered_source_inputs(value) is None


def test_declared_pass_or_empty_aggregate_supplies_no_component_witness() -> None:
    label = "actual Source witness"
    required = ("source_ast_sha256", "occurrences")
    for unproven in ({}, {"status": "pass"}, {"status": "pass", "findings": [], "blockers": []}):
        assert _component(unproven, label, required) == (label + ": complete actual component witness is unavailable",)
    with pytest.raises(ValueError, match="still has findings"):
        _component({"findings": ["changed byte"]}, label, required)


def test_all_page_comparison_needs_nonempty_ordered_roster_and_preserves_failures() -> None:
    label = "actual pages"
    empty = {"findings": [], "blockers": [], "reference_pages": [], "candidate_pages": []}
    assert _pages(empty, label) == (label + ": every actual native page is required",)
    pages = [{"page": 1, "sha256": "0" * 64}, {"page": 2, "sha256": "1" * 64}]
    data = {"findings": [], "blockers": ["unresolved font use"], "reference_pages": pages, "candidate_pages": pages}
    assert _pages(data, label) == ("unresolved font use",)
    with pytest.raises(ValueError, match="changed/omitted/reordered"):
        _pages({**data, "candidate_pages": list(reversed(pages))}, label)
    with pytest.raises(ValueError, match="still has findings"):
        _pages({**data, "findings": ["actual unequal page"]}, label)


def _plan_and_witness(tmp_path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    source = tmp_path / "plain.md"
    source.write_bytes("Plain α\r\n".encode())
    plan = {
        "schema_version": "template-native-pdf-semantic-source-plan-v1",
        "artifact_id": "manuscript:pdf",
        "source_ast_sha256": "0" * 64,
        "sources": [[source.name, hashlib.sha256(source.read_bytes()).hexdigest()]],
        "text": [],
        "notes": [],
        "occurrences": [],
        "tables": [],
        "literal_members": [],
        "blockers": [],
    }
    witness = {
        "source_plan_digest": canonical_digest(plan),
        "literal": {},
        "tables": {},
        "figures": {},
        "pagebreaks": {},
        "notes": None,
        "citations": None,
        "equations": None,
        "findings": [],
        "blockers": [],
    }
    return plan, witness


def test_optional_pdf_none_needs_complete_unchanged_source_absence(tmp_path: Path) -> None:
    plan, witness = _plan_and_witness(tmp_path)
    assert _pdf_witness(witness, plan, "actual PDF") == ()
    assert _pdf_witness(witness, {}, "actual PDF") == (
        "actual PDF: complete exact Source semantic plan is unavailable",
    )
    assert _pdf_witness({key: value for key, value in witness.items() if key != "citations"}, plan, "actual PDF") == (
        "actual PDF: selected/required citations witness is unavailable",
    )
    with pytest.raises(ValueError, match="changed its complete Source semantic plan"):
        _pdf_witness(witness, {**plan, "notes": [{"text": "new selected note"}]}, "actual PDF")


@pytest.mark.parametrize("kind", ["Cite", "Math", "RawInline"])
def test_selected_pdf_node_needs_its_actual_witness_and_keeps_blockers(tmp_path: Path, kind: str) -> None:
    plan, witness = _plan_and_witness(tmp_path)
    row: dict[str, Any] = {"kind": kind}
    if kind == "RawInline":
        row["raw_citation_reference_ids"] = ["raw-citation-1"]
    plan["occurrences"] = [row]
    plan["blockers"] = ["actual selected semantic position is unresolved"]
    witness["source_plan_digest"] = canonical_digest(plan)
    reasons = _pdf_witness(witness, plan, "actual PDF")
    assert "actual selected semantic position is unresolved" in reasons
    assert any("selected/required " + ("equations" if kind == "Math" else "citations") in reason for reason in reasons)


def test_current_pdf_absent_parity_cannot_use_original_reference_reproduction(tmp_path: Path) -> None:
    plan, witness = _plan_and_witness(tmp_path)
    current = {
        "scientific_pdf_source": {"semantic_plan": plan, "witness": witness},
        "current_reproduction": {"candidate_current_every_page_parity": {"pages": [{"page": 1}], "findings": []}},
    }
    axes = _pdf_current(current)
    assert axes[0] == ()
    assert "PDF fresh Current Core output full-page glyph/vector/ink parity is unavailable" in axes[1]
    assert any("independent Source reference" in reason for reason in axes[2])


def test_selected_office_mermaid_keeps_its_distinct_reference_role_residuals() -> None:
    remaining = [
        "actual Source-only Node/Chrome library custody is unresolved",
        "actual unclipped Source SVG ink is unresolved",
    ]
    observer = {
        "office_complete_source": {
            "reference": {"source": {"mermaid": {"reference": {"remaining_admission": remaining}}}}
        }
    }
    assert _office_mermaid_reference(observer) == tuple(remaining)
    assert _office_mermaid_reference({}) == (
        "Office selected Source-only Mermaid reference obligations are unavailable",
    )
    with pytest.raises(ValueError, match="explicit residual roster"):
        _office_mermaid_reference(
            {
                "office_complete_source": {
                    "reference": {"source": {"mermaid": {"reference": {"remaining_admission": [None]}}}}
                }
            }
        )


@pytest.mark.parametrize(
    "failure", ["none", "empty-pages", "missing-reference", "finding", "source-drift", "unresolved"]
)
def test_current_whole_pdf_adjunct_requires_real_complete_fields_and_keeps_residuals(
    tmp_path: Path, failure: str
) -> None:
    # This tests only the DATA interpreter; it cannot create a native owner or
    # claim that the producer/reference/OS qualification has actually executed.
    plan, base = _plan_and_witness(tmp_path)
    complete = {
        **base,
        "whole_page_parity": {"findings": [], "pages": [{"page": 1}]},
        "source_reference_literal": {
            "findings": [],
            "pdf_sha256": "1" * 64,
            "raster_sha256": ["2" * 64],
            "contract_digest": "3" * 64,
            "pages": [{"page": 1}],
            "matches": [],
        },
        "source_reference_figures": {"findings": [], "figures": []},
    }
    blockers = []
    if failure == "empty-pages":
        complete["whole_page_parity"]["pages"] = []
    elif failure == "missing-reference":
        complete["source_reference_literal"] = None
    elif failure == "finding":
        complete["whole_page_parity"]["findings"] = [{"code": "pdf.reference.glyphs"}]
    elif failure == "source-drift":
        complete["source_plan_digest"] = "f" * 64
    elif failure == "unresolved":
        blockers = ["actual selected source figure input remains unresolved"]
    current = {
        "scientific_pdf_source": {"semantic_plan": plan, "witness": base},
        "current_whole_pdf": {
            "source_predicates": {
                "source_plan": plan,
                "assets": {},
                "witness": complete,
                "findings": [],
                "blockers": [],
            },
            "blockers": blockers,
        },
    }
    if failure in {"finding", "source-drift"}:
        with pytest.raises(ValueError):
            _pdf_current(current)
        return
    axes = _pdf_current(current)
    if failure == "none":
        assert axes == ((), (), ())
    elif failure == "empty-pages":
        assert any("full-page glyph/vector/ink parity is unavailable" in row for row in axes[1])
    elif failure == "missing-reference":
        assert any("independent Source reference literal" in row for row in axes[2])
    else:
        assert all(blockers[0] in axis for axis in axes)


def test_current_whole_pdf_refusal_retains_base_witness_without_original_parity(tmp_path: Path) -> None:
    plan, witness = _plan_and_witness(tmp_path)
    current = {
        "scientific_pdf_source": {"semantic_plan": plan, "witness": witness},
        "current_whole_pdf": {"source_predicates": None, "blockers": ["selected Mermaid inputs unresolved"]},
        "current_reproduction": {"candidate_current_every_page_parity": {"pages": [{"page": 1}], "findings": []}},
    }
    axes = _pdf_current(current)
    assert all("selected Mermaid inputs unresolved" in axis for axis in axes)
    assert any("full-page glyph/vector/ink parity is unavailable" in row for row in axes[1])


def test_current_whole_pdf_preserves_aggregate_only_control_residuals(tmp_path: Path) -> None:
    # Complete interpreter fields are DATA, not native Source/process authority.
    plan, base = _plan_and_witness(tmp_path)
    witness = {
        **base,
        "whole_page_parity": {"findings": [], "pages": [{"page": 1}]},
        "source_reference_literal": {
            "findings": [],
            "pdf_sha256": "1" * 64,
            "raster_sha256": ["2" * 64],
            "contract_digest": "3" * 64,
            "pages": [{"page": 1}],
            "matches": [],
        },
        "source_reference_figures": {"findings": [], "figures": []},
    }
    remaining = [
        "fixed SDK original whole-PDF child supervisor and actual signed OS results",
        "independently current complete Source/native control predicate replay",
    ]
    current = {
        "scientific_pdf_source": {"semantic_plan": plan, "witness": base},
        "current_whole_pdf": {
            "source_predicates": {
                "source_plan": plan,
                "assets": {},
                "witness": witness,
                "findings": [],
                "blockers": remaining,
                "control_requirements": {"remaining": remaining},
            },
            "blockers": [],
        },
    }
    axes = _pdf_current(current)
    assert axes == (tuple(remaining), tuple(remaining), tuple(remaining))
    current["current_whole_pdf"]["source_predicates"]["blockers"] = None
    with pytest.raises(ValueError, match="explicit residuals"):
        _pdf_current(current)


@pytest.mark.parametrize("paired", (False, True))
def test_pdf_filter_operand_is_the_held_parent_launcher(tmp_path: Path, paired: bool) -> None:
    from infrastructure.reporting.native_crossref_pair import PARENT_SCHEMA
    from infrastructure.reporting.native_pdf_whole_reference_replay import _projection_launcher
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    def retain(name: str, content: bytes) -> dict[str, str]:
        target = tmp_path / "tests/launcher" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return {"path": target.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(content).hexdigest()}

    # Test only launcher path selection. No JSON grants process authority.
    launcher = retain("parent", b"held parent bytes")
    slot = retain("slot", b"held slot bytes")
    if paired:
        child = {"launcher": slot, "pair_invocation": {"launcher": launcher}}
        envelope: dict[str, Any] = {
            "schema_version": PARENT_SCHEMA,
            "scope": "templates/template_code_project",
            "run_id": "sample",
            "filter": retain("leg.json", json.dumps(child).encode()),
            "parent_loader_qualification": {},
        }
    else:
        envelope = {"launcher": launcher}
    binding = retain("observation.json", json.dumps(envelope).encode())
    label = Path("/transported/original")
    args = ["--to=latex", "--filter", str(label / "tests/launcher/parent")]
    projection = {"crossref_filter": binding, "pandoc_arguments": args}
    reader = SnapshotReader(tmp_path)
    assert _projection_launcher(projection, reader, label) == args[-1]
    for altered in (args[:-1], [*args[:-1], str(label / "tests/launcher/slot")], [*args, *args[-2:]]):
        with pytest.raises(ValueError, match="whole PDF projection"):
            _projection_launcher({**projection, "pandoc_arguments": altered}, reader, label)
    (tmp_path / "tests/launcher/parent").write_bytes(b"changed")
    with pytest.raises(ValueError, match="bytes differ"):
        _projection_launcher(projection, SnapshotReader(tmp_path), label)


def _replayed_pdf_row(tmp_path: Path, *, identical: bool = False) -> dict[str, Any]:
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    from pypdf import PdfWriter

    from infrastructure.reporting.native_format_pdf_reference_parity import inspect_pdf_reference_parity

    # Metadata distinguishes bytes without changing any native page or pixel.
    def reference(name: str) -> tuple[bytes, tuple[bytes, ...]]:
        document = BytesIO()
        writer = PdfWriter()
        writer.add_metadata({"/Title": name})
        rasters = []
        for page in range(2):
            writer.add_blank_page(width=72, height=72)
            pixels = BytesIO()
            info = PngInfo()
            info.add_text("identity", f"{name}-{page}")
            Image.new("RGB", (150, 150), "white").save(pixels, format="PNG", pnginfo=info)
            rasters.append(pixels.getvalue())
        writer.write(document)
        return document.getvalue(), tuple(rasters)

    def comparison(left: tuple[bytes, tuple[bytes, ...]], right: tuple[bytes, tuple[bytes, ...]]) -> dict[str, Any]:
        return inspect_pdf_reference_parity(left[0], right[0], left[1], right[1], deadline=time.monotonic() + 30)

    def bindings(name: str, item: tuple[bytes, tuple[bytes, ...]]) -> dict[str, Any]:
        return {
            "pdf": {"path": f"{name}/oracle.pdf", "sha256": hashlib.sha256(item[0]).hexdigest()},
            "rasters": [
                {"path": f"{name}/page-{i}.png", "sha256": hashlib.sha256(body).hexdigest()}
                for i, body in enumerate(item[1], 1)
            ],
        }

    candidate = reference("candidate")
    old_plain = candidate if identical else reference("original plain")
    old_instrumented = candidate if identical else reference("original instrumented")
    new_plain = candidate if identical else reference("fresh plain")
    new_instrumented = candidate if identical else reference("fresh instrumented")
    plan, witness = _plan_and_witness(tmp_path)
    predicates = {"source_plan": plan, "witness": witness, "assets": {}, "findings": [], "blockers": ["control"]}
    return {
        "source_predicates": predicates,
        "whole_reference": {"path": "held"},
        "every_page_parity": comparison(candidate, old_plain),
        "current_reproduction": {
            "candidate_current_every_page_parity": comparison(candidate, new_plain),
            "original_instrumentation_noninterference": comparison(old_instrumented, old_plain),
            "every_page_reproduction": {
                "uninstrumented": comparison(old_plain, new_plain),
                "instrumented": comparison(old_instrumented, new_instrumented),
            },
            "current_reference": {
                "instrumentation_noninterference": comparison(new_instrumented, new_plain),
                "references": {
                    "uninstrumented": bindings("uninstrumented", new_plain),
                    "instrumented": bindings("instrumented", new_instrumented),
                },
            },
        },
    }


def test_fresh_core_pdf_requires_its_own_marked_and_plain_page_comparison(tmp_path: Path) -> None:
    fresh = _replayed_pdf_row(tmp_path)["current_reproduction"]["current_reference"]
    fresh["component_status"] = "pass"
    assert checked_current_pdf_reference(fresh) == fresh["references"]["uninstrumented"]
    assert checked_current_pdf_reference({"component_status": "blocked", "blockers": ["missing inputs"]}) is None
    for change in (
        {"component_status": "fail"},
        {"instrumentation_noninterference": None},
        {"references": {"uninstrumented": fresh["references"]["uninstrumented"]}},
    ):
        with pytest.raises(ValueError, match="instrumentation"):
            checked_current_pdf_reference({**fresh, **change})
    parity = fresh["instrumentation_noninterference"]
    parity["findings"].append({"code": "pdf.reference.pixels", "page": 2})
    with pytest.raises(ValueError, match="instrumentation"):
        checked_current_pdf_reference(fresh)
    parity["findings"].clear()
    parity["pages"][1]["pixels_match"] = False
    with pytest.raises(ValueError, match="ordered native pages"):
        checked_current_pdf_reference(fresh)
    parity["pages"][1]["pixels_match"] = True
    fresh["references"]["instrumented"]["rasters"].reverse()
    with pytest.raises(ValueError, match="ordered raster bindings"):
        checked_current_pdf_reference(fresh)


def test_pdf_axis_uses_both_real_page_comparisons_and_preserves_residuals(tmp_path: Path) -> None:
    row = _replayed_pdf_row(tmp_path)
    current = row["current_reproduction"]
    pair = current["every_page_reproduction"]

    def axes(reproductions: object) -> tuple[tuple[str, ...], ...]:
        return _pdf({**row, "current_reproduction": {**current, "every_page_reproduction": reproductions}})

    assert _pdf(_replayed_pdf_row(tmp_path, identical=True)) == (("control",),) * 3
    assert axes(pair) == (("control",),) * 3
    assert axes(pair["instrumented"])[2] != ("control",)
    assert axes({**pair, "third": pair["instrumented"]})[2] != ("control",)
    other = {**pair["uninstrumented"], "input_sha256": "a" * 64}
    with pytest.raises(ValueError, match="whole PDF reproduction changed"):
        axes({**pair, "uninstrumented": other})
    for name, result in pair.items():
        assert axes({name: result})[2] != ("control",)
        assert axes({**pair, name: {**result, "pages": []}})[2] != ("control",)
        assert axes({**pair, name: {**result, "blockers": ["unresolved"]}})[2] == ("control", "unresolved")
        with pytest.raises(ValueError, match="still has findings"):
            axes({**pair, name: {**result, "findings": [{"code": "pdf.reference.pixels"}]}})
        for pages in (result["pages"][:1], list(reversed(result["pages"]))):
            with pytest.raises(ValueError, match="whole PDF reproduction changed"):
                axes({**pair, name: {**result, "pages": pages}})


def test_replayed_pdf_axis_rejects_swapped_roles_and_forged_digests(tmp_path: Path) -> None:
    row = _replayed_pdf_row(tmp_path)
    current = row["current_reproduction"]
    pair = current["every_page_reproduction"]
    fresh = current["current_reference"]
    references = fresh["references"]
    for roles in (pair, references):
        roles["uninstrumented"], roles["instrumented"] = roles["instrumented"], roles["uninstrumented"]
        with pytest.raises(ValueError, match="whole PDF reproduction changed"):
            _pdf(row)
        roles["uninstrumented"], roles["instrumented"] = roles["instrumented"], roles["uninstrumented"]

    def reject_change(record: dict[str, Any], field: str) -> None:
        saved = record[field]
        record[field] = "a" * 64
        with pytest.raises(ValueError, match="whole PDF reproduction changed"):
            _pdf(row)
        record[field] = saved

    for observation in (
        row["every_page_parity"],
        current["candidate_current_every_page_parity"],
        current["original_instrumentation_noninterference"],
        fresh["instrumentation_noninterference"],
        *pair.values(),
    ):
        reject_change(observation, "input_sha256")
        reject_change(observation, "reference_sha256")
        reject_change(observation["pages"][1], "raster_sha256")
        reject_change(observation["pages"][1], "reference_raster_sha256")
        observation["pages"][1]["pixels_match"] = False
        with pytest.raises(ValueError, match="whole PDF reproduction changed"):
            _pdf(row)
        observation["pages"][1]["pixels_match"] = True
    for binding in references.values():
        reject_change(binding["pdf"], "sha256")
        reject_change(binding["rasters"][1], "sha256")
        binding["rasters"].reverse()
        with pytest.raises(ValueError, match="whole PDF reproduction changed"):
            _pdf(row)
        binding["rasters"].reverse()
    assert _pdf(row) == (("control",),) * 3


def test_replayed_pdf_axis_requires_both_instrumentation_checks_and_candidate_parity(tmp_path: Path) -> None:
    row = _replayed_pdf_row(tmp_path)
    for field in (
        "original_instrumentation_noninterference",
        "candidate_current_every_page_parity",
        "instrumentation_noninterference",
        "references",
    ):
        altered = deepcopy(row)
        current = altered["current_reproduction"]
        parent = current if field in current else current["current_reference"]
        del parent[field]
        assert _pdf(altered)[2] != ("control",)
        current["every_page_reproduction"]["instrumented"]["blockers"] = ["unresolved"]
        assert "unresolved" in _pdf(altered)[2]
