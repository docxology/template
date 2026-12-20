"""Join supervised Mermaid writes to independently verified, visible consumers.

The stage has already checked the ordered source roster, request, SDK, process,
font bytes and exact output. A written PNG alone says nothing about placement.
Only retain document observations whose *entire* native and asset checks passed.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import PurePosixPath
from typing import Any

from infrastructure.reporting.native_mermaid_production_tool import RUNTIME_ADMISSION
from infrastructure.reporting.native_oracle_selected_lineage import selected_assets

_RUNTIME, _PLACEMENT = RUNTIME_ADMISSION
_RUNTIME_FIELDS = {"application", "browser", "image_digest", "runtime_sha256"}
_PORTABLE = {"manuscript:docx", "manuscript:epub"}
Row = dict[str, Any]
Bindings = list[tuple[str, str]]


def production_obligations(output: Row) -> list[str]:
    """Keep the placement requirement open until the corresponding native pages exist."""
    evidence = output.get("paint_runtime")
    if not isinstance(evidence, dict) or "unavailable" in evidence:
        return [_RUNTIME, _PLACEMENT]
    if set(evidence) != _RUNTIME_FIELDS or not all(
        isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) for value in evidence.values()
    ):
        raise ValueError("incomplete Mermaid production runtime identity")
    if type(output.get("glyphs")) is not int or output["glyphs"] <= 0 or not output.get("used_default_faces"):
        raise ValueError("Mermaid production lacks glyphs from the held physical faces")
    return [_PLACEMENT]


def native_bindings(artifact: str, facts: Row, observer: Row, pdf: Row | None) -> Bindings:
    """Preserve the checked writer order including separately bound repeated images."""
    if artifact in _PORTABLE:
        # Office reconstructs the diagram in a separate source-only directory.
        # Match its actual DSL and opaque decoded pixels, never the scratch path.
        source = observer["office_complete_source"]["reference"]["source"]
        reference = (source.get("mermaid") or {}).get("reference", {})
        return [
            (item["source"]["sha256"], item["pixel_parity"]["native_paint"]["rgb_sha256"])
            for item in reference.get("occurrences", [])
        ]
    selected = selected_assets(facts, artifact, observer, pdf)
    return [(binding["path"], binding["sha256"]) for _, binding in selected or []]


def _complete(commands: list[Row], documents: dict[str, Bindings], required: set[str]) -> bool:
    """Verify every produced occurrence in its intended edition on this run alone."""
    groups: dict[str, Bindings] = {"pdf": [], "web": [], "standalone": [], "portable": []}
    runtimes = set()
    for row in commands:
        output = row["native_output"]
        if production_obligations(output) != [_PLACEMENT]:
            return False
        runtimes.add(output["paint_runtime"]["runtime_sha256"])
        consumer = row["consumer"]
        digest = row["output"]["sha256"]
        if output["consumer"] != consumer or output["pixels"]["png_sha256"] != digest or output["png_sha256"] != digest:
            raise ValueError("Mermaid output differs from the authenticated writer return")
        if consumer == "portable":
            groups[consumer].append((row["raw_source"]["sha256"], output["pixels"]["rgb_sha256"]))
        else:
            groups[consumer].append((row["project_path"], digest))
    return len(runtimes) == 1 and consumers_match(groups, documents, required)


def consumers_match(groups: dict[str, Bindings], documents: dict[str, Bindings], required: set[str]) -> bool:
    """Require the bound production outputs in every applicable, verified edition."""
    for role, artifact in (("pdf", "manuscript:pdf"), ("web", "manuscript:html")):
        expected = groups[role]
        if not expected:
            continue
        # HTML's closure is sorted by path. Writer ordinals are zero padded.
        # Its independent DOM and resampling readers verify visual order.
        actual = [pair for pair in documents.get(artifact, []) if "mermaid_inline" in PurePosixPath(pair[0]).parts]
        if artifact not in required or actual != expected or len(set(expected)) != len(expected):
            return False
    portable = required & _PORTABLE
    if groups["portable"] and (not portable or any(documents.get(key) != groups["portable"] for key in portable)):
        return False
    if groups["standalone"]:
        # A pitch diagram may occur on several pages and in several editions.
        # The individual projection checks already bind every page to its YAML.
        # Require full coverage of the generator in each independent medium.
        for kind in ("pdf", "pptx"):
            editions = {key for key in required if key.startswith("pitch:") and key.endswith(":" + kind)}
            if not editions or not editions.issubset(documents):
                return False
            actual_counts = Counter(pair for key in editions for pair in documents[key])
            if Counter(groups["standalone"]) - actual_counts:
                return False
    return True


def placement_edges(
    renderer: Row,
    edges: tuple[str, ...],
    verified: list[dict[str, Bindings]],
    artifacts: list[str],
) -> tuple[str, ...]:
    """Resolve just the outstanding document obligation for all observed runs."""
    by_run = renderer.get("mermaid_commands", {})
    if not any(by_run.values()):
        return edges
    roles = ("original",) if len(verified) == 1 else ("original", "current")
    if set(by_run) != set(roles) or _PLACEMENT not in edges:
        raise ValueError("Mermaid producer or placement obligation omitted from the native run")
    if not all(_complete(by_run[role], pages, set(artifacts)) for role, pages in zip(roles, verified, strict=True)):
        return edges
    return tuple(reason for reason in edges if reason != _PLACEMENT)
