"""Close script and footnote roles only with owned glyphs and actual reference parity."""

from __future__ import annotations

from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_pdf_semantic_plan import PDFSemanticPlan
from infrastructure.reporting.native_pdf_annotations import intersects, visible
from infrastructure.reporting.native_pdf_script_glyphs import Script

_Row = dict[str, Any]


def _matches(component: _Row) -> dict[str, _Row]:
    entries = {m["block_id"]: m for m in component["matches"]}
    if len(entries) != len(component["matches"]):
        raise ValueError("PDF script ownership repeats a literal block")
    return entries


def _mark(word: _Row, requested: Script) -> _Row | None:
    role = word.get("inline_role")
    if (
        not role
        or role["kind"] != requested.role
        or role["word"] != requested.word
        or role["number"] != requested.digits
        or len(role["ink"]) != len(requested.digits)
        or "roi_px" not in word
    ):
        return None
    shift = role["script_baseline_pt"] - role["baseline_pt"]
    if (shift if requested.role != "Subscript" else -shift) <= 0:
        return None
    return {"page": word["page"], "box_pt": role["script_box_pt"]}


def _footnote(note: _Row, callout: _Row, words: list[_Row], native: _Row, reference: _Row) -> _Row | None:
    """Require a raised callout whose unique GoTo lands on its own raised label and text."""
    mark = _mark(callout, Script("Callout", note["before"], note["number"], ""))
    label = _mark(words[0], Script("NoteLabel", "", note["number"], note["first"]))
    if not mark or not label or any(w["page"] != callout["page"] or "roi_px" not in w for w in words):
        return None
    uri = "#Hfootnote." + note["number"]

    def candidates(component: _Row) -> list[_Row]:
        return [
            link
            for link in component["links"]
            if link["uri"] == uri or link["page"] == callout["page"] and intersects(mark["box_pt"], link["box_pt"])
        ]

    links = candidates(native)
    if len(links) != 1 or links != candidates(reference):
        return None
    link = links[0]
    page = callout["page"]
    x0, top, x1, bottom = link["box_pt"]
    left, upper, right, lower = mark["box_pt"]
    if (
        link["uri"] != uri
        or not visible(link)
        or link["page"] != page
        or link.get("target_page") != page
        or not (x0 - 0.5 <= left < right <= x1 + 0.5 and top - 0.5 <= upper < lower <= bottom + 0.5)
    ):
        return None
    x, y, _ = link["target_xyz"]
    base = words[0]["inline_role"]
    height = native["pages"][page - 1]["media_box_pt"][3]
    if (
        x is None
        or y is None
        or abs(x - base["base_box_pt"][0]) > 1
        or not 0 <= base["base_box_pt"][1] - (height - y) <= base["size_pt"]
        or any(w["box_pt"][1] <= callout["box_pt"][3] for w in words)
        or base["size_pt"] >= callout["inline_role"]["size_pt"]
    ):
        return None
    return {
        "role": "footnote-callout-and-label",
        "targets": [mark, label],
        "annotation": link,
        "body_block": note["body"],
        "note_block": note["note"],
        "callout_word": callout["word_index"],
        "note_words": [w["word_index"] for w in words],
    }


def inline_positions(
    plan: PDFSemanticPlan,
    literal: _Row,
    reference: _Row | None,
    notes: _Row | None,
    reference_notes: _Row | None,
    parity: _Row | None,
    *,
    deadline: float,
) -> list[_Row]:
    """Bind every role to its exact Source cursor in both complete native parses."""
    requests = [row for row in plan.occurrences if row.get("script") or row.get("footnote")]
    if not requests or reference is None or parity is None:
        return []
    remaining(deadline)
    if (
        parity["findings"]
        or not parity["pages"]
        or parity["input_sha256"] != literal["pdf_sha256"]
        or parity["reference_sha256"] != reference["pdf_sha256"]
        or literal["contract_digest"] != plan.text_contract().digest
        or reference["contract_digest"] != literal["contract_digest"]
        or len(parity["pages"]) != len(literal["pages"])
        or len(parity["pages"]) != len(reference["pages"])
        or any(
            row["page"] != i + 1
            or not all(row[k] for k in ("glyphs_match", "pixels_match", "vectors_match", "links_match"))
            or row["raster_sha256"] != literal["raster_sha256"][i]
            or row["reference_raster_sha256"] != reference["raster_sha256"][i]
            for i, row in enumerate(parity["pages"])
        )
    ):
        return []
    matches = _matches(literal)
    expected = _matches(reference)
    native_words, source_words = literal["supported_words"], reference["supported_words"]
    notes_by_id = {}
    if (
        notes is not None
        and reference_notes is not None
        and (
            notes["contract_digest"] == reference_notes["contract_digest"] == plan.text_contract(notes=True).digest
            and notes["pdf_sha256"] == literal["pdf_sha256"]
            and reference_notes["pdf_sha256"] == reference["pdf_sha256"]
            and notes["matches"] == reference_notes["matches"]
        )
    ):
        notes_by_id = _matches(notes)
    positions = []
    owners: set[int] = set()
    for row in requests:
        remaining(deadline)
        script, note = row.get("script"), row.get("footnote")
        key = row["script" if script else "footnote"]["body"]
        matched = matches.get(key)
        if not matched or matched != expected.get(key):
            continue
        indices = matched["token_word_indices"]
        position = script["token"] if script else len(indices) - 1
        if not 0 <= position < len(indices):
            continue
        index = indices[position]
        selected = native_words[index]
        if selected["word_index"] != index or selected != source_words[index]:
            continue
        if script:
            spec = Script(row["kind"], script["before"], script["number"], script["after"])
            target = _mark(selected, spec)
            if not target:
                continue
            observed = {"role": row["kind"], "targets": [target], "body_block": key, "token": position, "word": index}
            used = {index}
        elif note and note["note"] in notes_by_id:
            owned = notes_by_id[note["note"]]["word_indices"]
            if (
                not owned
                or index >= owned[0]
                or any(native_words[i] != source_words[i] or native_words[i]["word_index"] != i for i in owned)
            ):
                continue
            result = _footnote(note, selected, [native_words[i] for i in owned], literal, reference)
            if not result:
                continue
            observed = result
            used = {index, *owned}
        else:
            continue
        if owners.intersection(used):
            raise ValueError("PDF script or footnote reuses another Source role's native glyphs")
        owners.update(used)
        positions.append({"identity": row["identity"], **observed})
    return positions
