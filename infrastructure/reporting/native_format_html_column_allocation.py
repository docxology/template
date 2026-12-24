"""Independent original-column allocation for a finite CSS fixed-table form."""

from __future__ import annotations

import math
from typing import Any

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_html_source_metadata import remaining_seconds

ALLOCATION_SCHEMA = "template-native-html-original-column-allocation-v1"
ALLOCATION_SCRIPT = r"""
 const zeroTableEdges=e=>{const s=getComputedStyle(e);return {
  borders:[s.borderLeftWidth,s.borderRightWidth,s.borderTopWidth,s.borderBottomWidth].map(parseFloat),
  padding:[s.paddingLeft,s.paddingRight,s.paddingTop,s.paddingBottom].map(parseFloat),
  min_width:s.minWidth,max_width:s.maxWidth,box_sizing:s.boxSizing,display:s.display,
  transform:s.transform,writing_mode:s.writingMode,direction:s.direction};};
 for(const [ti,t] of [...document.querySelectorAll('table')].entries()){
  const s=getComputedStyle(t),parent=t.parentElement;
  tables[ti].allocation={...zeroTableEdges(t),table_layout:s.tableLayout,
   border_collapse:s.borderCollapse,border_spacing:s.borderSpacing,width:s.width,declared:t.style.width};
  if(parent.matches('div.table-scroll')){
   const p=zeroTableEdges(parent);
   tables[ti].allocation.container={box:finiteBox(parent),client:parent.clientWidth,outer:parent.offsetWidth,
    plain:p.display==='block'&&p.transform==='none'&&p.writing_mode==='horizontal-tb'&&p.direction==='ltr'&&
     parent.scrollLeft===0&&p.padding.concat(p.borders).every(n=>n===0)};
  }
  for(const [ri,r] of [...t.rows].entries())for(const [ci,c] of [...r.cells].entries())
   tables[ti].rows[ri].cells[ci].allocation=zeroTableEdges(c);
 }
"""


def _box(value: Any) -> tuple[float, float, float, float]:
    if (
        not isinstance(value, list)
        or len(value) != 4
        or any(type(v) not in {int, float} or not math.isfinite(v) for v in value)
    ):
        raise ValueError("table allocation requires complete finite native box geometry")
    return float(value[0]), float(value[1]), float(value[2]), float(value[3])


def compile_column_allocation(
    original: dict[str, Any], projected: dict[str, Any], *, deadline: float
) -> dict[str, Any]:
    """Preserve original AST fractions; permit no writer-selected replacement.

    Caller authenticates both ASTs through original-source parsing and survival
    replay. Equal automatic columns share the fixed width. For explicit
    columns Pandoc emits integer percentages truncated toward zero. Native
    layout distributes the remaining width proportionally among those columns.
    """
    remaining_seconds(deadline)
    identity = original["source_id"]
    specifications = original["column_specs"]
    blockers = []
    findings = []
    fractions = [row["width"] for row in specifications]
    percent = None
    if projected["column_specs"] != specifications:
        findings.append({"code": "html.table.original-column-specs", "source_id": identity})
    implicit = 1 <= len(fractions) <= 128 and all(value is None for value in fractions)
    if implicit:
        fractions = [1 / len(fractions)] * len(fractions)
    elif (
        not fractions
        or len(fractions) > 128
        or any(type(v) not in {int, float} or not math.isfinite(v) or not 0 < v <= 1 for v in fractions)
    ):
        blockers.append(f"{identity}: mixed/default/unknown original column fractions need a separate allocation model")
    elif sum(fractions) > 1 + 1e-12 or any(math.floor(v * 100) == 0 for v in fractions):
        blockers.append(f"{identity}: overfull or zero-width original allocation")
    else:
        # Pandoc grid tables can consume less than a line. The writer truncates
        # the total width and each column separately, before browser layout.
        if sum(fractions) < 1 - 1e-12:
            percent = math.floor(sum(fractions) * 100)
        written = [math.floor(v * 100) for v in fractions]
        fractions = [v / sum(written) for v in written]
    if any(cell["col_span"] != 1 or cell["row_span"] != 1 for row in original["rows"] for cell in row["cells"]):
        blockers.append(f"{identity}: original column/row spans require a separate fixed allocation model")
    result = {
        "schema_version": ALLOCATION_SCHEMA,
        "source_id": identity,
        "original_column_specs": specifications,
        "projected_column_specs": projected["column_specs"],
        "fractions": fractions,
        "implicit": implicit,
        "table_percent": percent,
        "row_count": len(original["rows"]),
        "findings": findings,
        "blockers": blockers,
    }
    result = {**result, "digest": canonical_digest(result)}
    remaining_seconds(deadline)
    return result


def _edges_supported(style: dict[str, Any], display: str) -> bool:
    return (
        style.get("borders") == [0, 0, 0, 0]
        and (
            style.get("padding") == [0, 0, 0, 0]
            or display == "table-cell"
            and style.get("box_sizing") == "border-box"
            and style.get("padding") in ([8, 8, 8, 8], [5, 5, 4, 4])
        )
        and style.get("transform") == "none"
        and style.get("writing_mode") == "horizontal-tb"
        and style.get("direction") == "ltr"
        and style.get("display") == display
        and style.get("min_width") == "0px"
        and style.get("max_width") == "none"
    )


def _partial_width(style: dict[str, Any], percent: int, x: float, width: float) -> bool:
    """Derive the table extent from its independent parent content box.

    A stable scrollbar gutter occupies part of the zero-edge container.
    clientWidth and offsetWidth are integers. Subtract their difference
    from the fractional layout width to keep the 1/64 px comparison.
    """
    container = style.get("container")
    if style.get("declared") != f"{percent}%" or not isinstance(container, dict) or container.get("plain") is not True:
        return False
    left, _, extent, _ = _box(container["box"])
    outer, client = container["outer"], container["client"]
    if not (
        type(client) is int
        and type(outer) is int
        and 0 < client <= outer
        and abs(outer - extent) <= 0.5
        and abs(left - x) <= 1 / 64
    ):
        return False
    available = extent - (outer - client)
    return abs(width - available * percent / 100) <= 1 / 64


def inspect_column_allocation(source: dict[str, Any], actual: dict[str, Any], *, deadline: float) -> dict[str, Any]:
    """Predict each column/cell boundary from original fractions and table extent.

    A matching style declaration or bbox contrast is never this proof. Native
    auto/intrinsic sizing, borders, unmodeled padding, spans or transforms remain
    unsupported even when aggregate ratios happen to match.
    """
    remaining_seconds(deadline)
    if source.get("schema_version") != ALLOCATION_SCHEMA or source.get("digest") != canonical_digest(
        {key: value for key, value in source.items() if key != "digest"}
    ):
        raise ValueError("original source column allocation contract changed")
    findings = list(source["findings"])
    blockers = list(source["blockers"])
    identity = source["source_id"]
    style = actual.get("allocation")
    if not isinstance(style, dict):
        raise ValueError("actual native table omitted fixed-layout presentation")
    if (
        not _edges_supported(style, "table")
        or style.get("table_layout") != "fixed"
        or style.get("border_collapse") != "separate"
        or style.get("border_spacing") not in {"0px", "0px 0px"}
    ):
        blockers.append(
            f"{identity}: native auto/intrinsic/border/padding table algorithm is outside the fixed zero-edge model"
        )
    columns = actual.get("colgroup")
    if not isinstance(columns, list):
        raise ValueError("native table omitted complete column geometry")
    expected = []
    if not blockers:
        x, _, width, _ = _box(actual["box"])
        percent = source.get("table_percent")
        if percent is not None and not _partial_width(style, percent, x, width):
            findings.append({"code": "html.table.partial-width", "source_id": identity})
        if len(actual["rows"]) != source["row_count"]:
            findings.append({"code": "html.table.row-count", "source_id": identity})
        if width <= 0 or len(columns) != (0 if source["implicit"] else len(source["fractions"])):
            findings.append({"code": "html.table.column-allocation-count", "source_id": identity})
        else:
            explicit_widths: list[float] = []
            if not source["implicit"]:
                # Blink's fixed table layout first truncates each declared
                # percentage of the table's LayoutUnit width, then distributes
                # the remaining LayoutUnits proportionally to the declared
                # percentages (truncating each share); the final column takes
                # the exact remaining extent. Treating the normalized fraction
                # as directly quantized drifts by one LayoutUnit per early
                # rounded column and misplaces later columns.
                declared_percent = [math.floor(spec["width"] * 100) for spec in source["original_column_specs"]]
                total_percent = sum(declared_percent)
                total_units = round(width * 64)
                base_units = [math.floor(total_units * percent / 100 + 1e-9) for percent in declared_percent]
                remaining_units = total_units - sum(base_units)
                extra_units = [
                    math.floor(remaining_units * percent / total_percent + 1e-9) for percent in declared_percent
                ]
                column_units = [base + extra for base, extra in zip(base_units, extra_units, strict=True)]
                column_units[-1] = total_units - sum(column_units[:-1])
                explicit_widths = [units / 64 for units in column_units]
            cursor = x
            for index, fraction in enumerate(source["fractions"]):
                allocated = width * fraction
                if index + 1 == len(source["fractions"]):
                    quantized = x + width - cursor
                elif explicit_widths:
                    quantized = explicit_widths[index]
                else:
                    quantized = math.floor(allocated * 64 + 1e-9) / 64
                # Browser layout quantization is the sole finite tolerance, not
                # an image error mean or adjustable percentage acceptance band.
                if not source["implicit"]:
                    declared = math.floor(source["original_column_specs"][index]["width"] * 100)
                    if columns[index].get("style_width") != f"{declared}%":
                        findings.append({"code": "html.table.column-width", "source_id": identity, "column": index})
                    left, _, measured, _ = _box(columns[index]["box"])
                    if abs(left - cursor) > 1 / 64 or abs(measured - quantized) > 1 / 64:
                        findings.append(
                            {"code": "html.table.column-allocation", "source_id": identity, "column": index}
                        )
                expected.append(
                    {"column": index, "left_px": cursor, "width_px": quantized, "source_fraction": fraction}
                )
                cursor += quantized
            if not actual["rows"]:
                findings.append({"code": "html.table.missing-rows", "source_id": identity})
            for row_index, row in enumerate(actual["rows"]):
                remaining_seconds(deadline)
                if len(row["cells"]) != len(expected):
                    findings.append(
                        {"code": "html.table.cell-allocation-count", "source_id": identity, "row": row_index}
                    )
                    continue
                for index, cell in enumerate(row["cells"]):
                    cell_style = cell.get("allocation")
                    if (
                        not isinstance(cell_style, dict)
                        or not _edges_supported(cell_style, "table-cell")
                        or cell["col_span"] != 1
                        or cell["row_span"] != 1
                    ):
                        blockers.append(f"{identity}: native spanned/styled cell needs its own allocation model")
                        continue
                    left, _, measured, _ = _box(cell["box"])
                    if (
                        abs(left - expected[index]["left_px"]) > 1 / 64
                        or abs(measured - expected[index]["width_px"]) > 1 / 64
                    ):
                        findings.append(
                            {
                                "code": "html.table.cell-allocation",
                                "source_id": identity,
                                "row": row_index,
                                "column": index,
                            }
                        )
    remaining_seconds(deadline)
    return {
        "source_digest": source["digest"],
        "expected_columns": expected,
        "findings": findings,
        "blockers": blockers,
        "status": "fail" if findings else "blocked" if blockers else "pass",
    }


def replay_column_allocation(
    original: dict[str, Any], projected: dict[str, Any], actual: dict[str, Any], raw: dict[str, Any], *, deadline: float
) -> dict[str, Any]:
    """Derive reader expectations from independently reparsed original AST."""
    result = inspect_column_allocation(
        compile_column_allocation(original, projected, deadline=deadline), actual, deadline=deadline
    )
    if raw != result:
        raise ValueError("independent original AST column allocation replay differs")
    remaining_seconds(deadline)
    return result
