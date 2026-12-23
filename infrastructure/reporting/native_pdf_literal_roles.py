"""Exact Source Code/Link roles in existing complete PDF native observations."""

from __future__ import annotations

import math
from typing import Any
from urllib.parse import urlsplit

from infrastructure.project.public_reference_git import remaining
from infrastructure.reporting.native_format_pdf_semantic_plan import PDFSemanticPlan
from infrastructure.reporting.native_pdf_annotations import intersects, visible
from infrastructure.reporting.native_pdf_glossary_links import exact_link_boxes, observed_heading


def _box(row: dict[str, Any]) -> list[float]:
    box = row["box_pt"]
    if (
        type(box) is not list
        or len(box) != 4
        or any(type(value) not in (int, float) or not math.isfinite(value) for value in box)
        or box[0] >= box[2]
        or box[1] >= box[3]
    ):
        raise ValueError("PDF literal role has no finite positive actual native box")
    return box


def _index(component: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[int, dict[str, Any]]]:
    matches = {row["block_id"]: row for row in component["matches"]}
    words = {row["word_index"]: row for row in component["supported_words"]}
    if len(matches) != len(component["matches"]) or len(words) != len(component["supported_words"]):
        raise ValueError("PDF literal role complete native census repeated an identity")
    return matches, words


def _words(
    indexed: tuple[dict[str, dict[str, Any]], dict[int, dict[str, Any]]],
    member: dict[str, Any],
    span: dict[str, Any],
    *,
    glossary: bool = False,
) -> list[dict[str, Any]]:
    matches, words = indexed
    match = matches.get(member["block_id"])
    if match is None:
        return []
    token_words = match["token_word_indices"]
    first, last = span["token_span"]
    if (
        type(first) is not int
        or type(last) is not int
        or not 0 <= first < last <= len(token_words)
        or len(token_words) != match["token_span"][1] - match["token_span"][0]
    ):
        raise ValueError("PDF literal role escaped its exact complete Source token partition")
    indices = sorted(set(token_words[first:last]))
    if glossary and last - first != 1:
        return []
    if any(index not in words for index in indices):
        return []
    selected_words = []
    for index in indices:
        word = words[index]
        boxes = word.get("token_boxes_pt")
        if span["kind"] in {"Link", "Cite"} and boxes:
            # Poppler/PDFMiner can return "(label)." as one word. The
            # annotation must cover every link glyph, while punctuation
            # outside the Source token interval belongs to surrounding prose.
            owners = [i for i, value in enumerate(token_words) if value == index]
            if len(owners) == len(boxes):
                parts = [box for box, i in zip(boxes, owners, strict=True) if first <= i < last]
                if parts and len(parts) != len(boxes):
                    box = [
                        min(part[0] for part in parts),
                        min(part[1] for part in parts),
                        max(part[2] for part in parts),
                        max(part[3] for part in parts),
                    ]
                    word = {**word, "box_pt": box}
        selected_words.append(word)
        if glossary and "continued_word_index" in word:
            # Only the first owner names the dehyphenated token. Verify
            # both real link annotations, excluding trailing punctuation.
            continuation = words.get(index + 1)
            if word["continued_word_index"] != index + 1 or continuation is None:
                return []
            if boxes := continuation.get("token_boxes_pt"):
                continuation = {**continuation, "box_pt": boxes[0]}
            selected_words.append(continuation)
    return selected_words


def _same_position(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return left["page"] == right["page"] and all(
        abs(a - b) <= 0.05 for a, b in zip(_box(left), _box(right), strict=True)
    )


def _uri_matches(observed: str, source: str) -> bool:
    if observed == source:
        return True
    # Hyperref emits relative file links as GoToR actions and appends .pdf when
    # the source target has no file extension (including a trailing slash).
    parsed = urlsplit(source)
    return not parsed.scheme and not parsed.netloc and not source.startswith("#") and observed == source + ".pdf"


def _annotations(
    words: list[dict[str, Any]],
    links: list[dict[str, Any]],
    uri: str,
    overhangs: set[tuple[int, int]],
    *,
    deadline: float,
) -> list[dict[str, Any]]:
    selected = []
    for word in words:
        remaining(deadline)
        box = _box(word)
        candidates = []
        for link in links:
            remaining(deadline)
            if link["page"] != word["page"]:
                continue
            annotation = _box(link)
            if not intersects(box, annotation):
                continue
            # Hyperref's top padding on the next line can touch the bottom
            # of a descender. Ignore a glancing corner overlap from a different
            # nearby link; a genuine same-line overhang must cover at least
            # half of the smaller box horizontally and remains separately
            # owned by another verified Source link below this one.
            height = box[3] - box[1]
            horizontal = min(box[2], annotation[2]) - max(box[0], annotation[0])
            if annotation[1] >= box[3] - 0.15 * height and annotation[3] >= box[3] + height:
                if horizontal >= 0.5 * min(box[2] - box[0], annotation[2] - annotation[0]):
                    overhangs.add((link["page"], link["annotation_index"]))
                continue
            if (
                not visible(link)
                or annotation[0] > box[0] + 1
                or annotation[1] > box[1] + 1
                or annotation[2] < box[2] - 1
                or annotation[3] < box[3] - 1
            ):
                return []
            candidates.append(link)
        # Source identity + exact actual containing annotation chooses the
        # endpoint. A nearby annotation or repeated ambiguous box cannot.
        if len(candidates) != 1 or not _uri_matches(candidates[0]["uri"], uri):
            return []
        if candidates[0] not in selected:
            selected.append(candidates[0])
    return selected


def inspect_pdf_literal_roles(
    plan: PDFSemanticPlan,
    literal: dict[str, Any],
    reference_literal: dict[str, Any] | None,
    whole_page_parity: dict[str, Any] | None,
    *,
    deadline: float,
) -> dict[str, Any]:
    """Use exact complete Source partitions and existing whole-page witnesses.

    Whole source/reference custody, original/current controls and independent
    scientific roles remain the enclosing caller's obligations. No status bit
    replaces complete words, annotation identities or actual native parity.
    """
    remaining(deadline)
    observations, findings, blockers = [], [], []
    overhangs: dict[str, set[tuple[int, int]]] = {}
    spans_by_identity: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for member in plan.literal_members:
        remaining(deadline)
        if member["context"] != "footnote":
            for span in member["occurrence_token_spans"]:
                spans_by_identity.setdefault(span["identity"], []).append((member, span))
    native_index = _index(literal)
    source_index = _index(reference_literal) if reference_literal is not None else None
    text_by_id = {block.id: block.tokens for block in plan.text}
    qualified = bool(
        reference_literal is not None
        and whole_page_parity is not None
        and not literal["findings"]
        and not literal["blockers"]
        and not reference_literal["findings"]
        and not reference_literal["blockers"]
        and not whole_page_parity["findings"]
        and whole_page_parity["pages"]
        and all(
            page["glyphs_match"] and page["vectors_match"] and page["pixels_match"]
            for page in whole_page_parity["pages"]
        )
    )
    for occurrence in plan.occurrences:
        remaining(deadline)
        kind, identity = occurrence["kind"], occurrence["identity"]
        crossref = occurrence.get("crossref") if kind == "Cite" else None
        glossary = occurrence.get("glossary") if kind == "Link" else None
        destination = crossref or glossary
        if kind not in {"Code", "CodeBlock", "Link"} and crossref is None:
            continue
        spans = [(member, span) for member, span in spans_by_identity.get(identity, []) if span["kind"] == kind]
        if len(spans) != 1:
            blockers.append(f"{identity}: Source {kind} lacks one exact separable literal token interval")
            continue
        member, span = spans[0]
        if glossary is not None:
            first, last = span["token_span"]
            if text_by_id.get(member["block_id"], ())[first:last] != (glossary["word"],):
                blockers.append(f"{identity}: Source glossary label differs from the selected literal")
                continue
        actual = _words(native_index, member, span, glossary=glossary is not None)
        expected = _words(source_index, member, span, glossary=glossary is not None) if source_index is not None else []
        if not actual or not expected or reference_literal is None:
            blockers.append(f"{identity}: Source {kind} lacks complete actual/reference native words")
            continue
        same = len(actual) == len(expected) and all(
            _same_position(left, right)
            and left["fonts"] == right["fonts"]
            and left["min_font_pt"] == right["min_font_pt"]
            and "roi_px" in left
            and "roi_px" in right
            for left, right in zip(actual, expected, strict=True)
        )
        if not same:
            findings.append({"code": "pdf.literal.role.position", "identity": identity})
        annotations, source_annotations = [], []
        target = None
        if kind == "Link" or crossref is not None:
            uri = "#" + destination["destination"] if destination is not None else occurrence["content"][2][0]
            if not isinstance(uri, str) or not uri or (uri.startswith("#") and destination is None):
                blockers.append(f"{identity}: Source Link destination requires an explicit native destination witness")
                continue
            adjacent = overhangs.setdefault(identity, set())
            annotations = _annotations(actual, literal["links"], uri, adjacent, deadline=deadline)
            source_annotations = _annotations(expected, reference_literal["links"], uri, adjacent, deadline=deadline)
            if (
                not annotations
                or len(annotations) != len(source_annotations)
                or any(
                    left["uri"] != right["uri"]
                    or left.get("flags", 0) != right.get("flags", 0)
                    or not _same_position(left, right)
                    or destination is not None
                    and (
                        not left.get("target_page")
                        or left["target_page"] != right.get("target_page")
                        or not left.get("target_xyz")
                        or left["target_xyz"] != right.get("target_xyz")
                    )
                    for left, right in zip(annotations, source_annotations, strict=True)
                )
            ):
                findings.append({"code": "pdf.link.target", "identity": identity})
                continue
            if glossary is not None and source_index is not None:
                target = observed_heading(glossary, literal["pages"], native_index, annotations[0])
                expected_target = observed_heading(
                    glossary, reference_literal["pages"], source_index, source_annotations[0]
                )
                if (
                    not target
                    or target != expected_target
                    or not exact_link_boxes(actual, annotations)
                    or not exact_link_boxes(expected, source_annotations)
                ):
                    findings.append({"code": "pdf.link.target", "identity": identity})
                    continue
        if not qualified:
            blockers.append(
                f"{identity}: Source {kind} requires complete original native glyph/font/vector/pixel parity"
            )
        if qualified and same:
            observations.append(
                {
                    "identity": identity,
                    "kind": kind,
                    "block_id": member["block_id"],
                    "source_token_span": span["token_span"],
                    "words": actual,
                    "source_words": expected,
                    "annotations": annotations,
                    "source_annotations": source_annotations,
                    **({"glossary_target": target} if target else {}),
                }
            )
    owned = {(link["page"], link["annotation_index"]) for row in observations for link in row["annotations"]}
    invalid = {identity for identity, pending in overhangs.items() if qualified and not pending <= owned}
    if invalid:
        findings.extend({"code": "pdf.link.target", "identity": identity} for identity in sorted(invalid))
        observations = [row for row in observations if row["identity"] not in invalid]
    remaining(deadline)
    return {"observations": observations, "findings": findings, "blockers": blockers}
