"""Closed source-only cross-deck numbers and portable Beamer writer reconstruction."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering._slides_crossref import (
    bind_displayed_archive_figure_numbers,
    bind_displayed_equation_numbers,
    resolve_cross_deck_references,
    tex_prose_content,
    transform_tex_prose,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SECTION = re.compile(
    r"(?P<escaped_join>\\textasciitilde\{\})?(?P<authored_open>\()?"
    r"\\(?P<command>eqref|ref)\{(?P<label>sec:[^{}]+)\}"
)


def source_slide_level(source: bytes, profile: str) -> int:
    """Match SlidesRenderer's source-line policy using exactly the held bytes."""
    if profile == "accessible":
        return 2
    headings = re.finditer(r"^(#{1,6})[ \t]+", source.decode(), flags=re.MULTILINE)
    return max(2, min(4, max((len(m[1]) for m in headings), default=2)))


def source_writer_document(ast: bytes) -> bytes:
    """Keep citeproc's resolved content when crossref would re-emit raw bibliography keys."""
    from infrastructure.reporting.native_slide_source import CROSSREF_PREFIXES

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            result = []
            for item in node:
                if (
                    isinstance(item, dict)
                    and item.get("t") == "Cite"
                    and not any(key["citationId"].startswith(CROSSREF_PREFIXES) for key in item["c"][0])
                ):
                    result.extend(walk(item["c"][1]))
                else:
                    result.append(walk(item))
            return result
        if isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        return node

    document = json.loads(ast)
    document["blocks"] = walk(document["blocks"])
    return (json.dumps(document, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _declared_numbers(tex: str, aux: bytes, *, local: bool) -> tuple[set[str], dict[str, str]]:
    """Read literal writer labels only. Unnumbered Beamer headings need no AUX entry."""
    from infrastructure.reporting.native_format_pdf_source_labels import (
        MAX_BYTES,
        MAX_LABELS,
        reconstruct_source_reference_labels,
    )
    from infrastructure.reporting.native_pdf_crossref_roles import _AUX, _DECLARATION

    if not tex or not aux or max(len(tex.encode()), len(aux)) > MAX_BYTES or b"\0" in aux or "\0" in tex:
        raise ValueError("slide reference labels require bounded source-only TeX and AUX bytes")
    names = _DECLARATION.findall(tex_prose_content(tex))
    declared = set(names)
    if len(names) != len(declared) or len(names) > MAX_LABELS:
        raise ValueError("slide reference declarations are duplicated or unbounded")
    entries = []
    seen = set()
    for line in aux.decode().splitlines():
        line = line.strip()
        match = _AUX.match(line)
        if not match:
            continue
        name = match[1]
        if name not in declared or name in seen:
            raise ValueError("slide source AUX contains an undeclared or repeated reference label")
        seen.add(name)
        entries.append(line)
    # Beamer may omit a header's local AUX entry. Exclude only that known
    # nonnumeric role and retain the strict literal parser on all typed pairs.
    headings = {key for key in declared if local and key.startswith("sec:")}
    if declared - seen - headings:
        raise ValueError("slide source AUX omits a declared numeric reference label")
    if not entries:
        return declared, {}
    projected = reconstruct_source_reference_labels(
        "\n".join(rf"\label{{{key}}}" for key in names if key in seen).encode(),
        "\n".join(entries).encode(),
        requested_labels=tuple(sorted(seen - headings)),
        allowed_unnumbered_labels=tuple(sorted(seen & headings)),
    )
    return declared, dict(projected["label_numbers"])


def reference_slide_numbers(
    binding: dict[str, str] | None, reader: SnapshotReader, *, scope: str, run_id: str, deadline: float
) -> dict[str, str]:
    """Reopen the independently compiled unmarked manuscript, never a candidate AUX."""
    remaining(deadline)
    if binding is None:
        raise ValueError("manuscript slides lack their independent whole PDF reference")
    reference = _file(binding, reader).json_object()
    if (
        reference.get("schema_version") != "template-native-whole-source-pdf-reference-v3"
        or reference.get("source_scope") != scope
        or reference.get("run_id") != run_id
        or reference.get("component_status") != "pass"
    ):
        raise ValueError("whole PDF slide labels lack the exact completed Source reference")
    native = reference["references"]["uninstrumented"]
    source = _file(reference["projection"]["source_tex"], reader)
    if _file(native["tex"], reader).content != source.content:
        raise ValueError("slide reference TeX differs from the independent manuscript projection")
    _, numbers = _declared_numbers(source.content.decode(), _file(native["aux"], reader).content, local=False)
    remaining(deadline)
    return numbers


def cohort_slide_numbers(
    whole: tuple[dict[str, Any], dict[str, Any]] | None,
    reader: SnapshotReader,
    *,
    scope: str,
    run_id: str,
    deadline: float,
) -> dict[str, str]:
    """Use the enclosing worker's checked original or independently replayed cohort."""
    if whole is None or not any(row["id"].endswith(":slides") for row in whole[0]["artifacts"]):
        return {}
    cohort = whole[0]
    rows = [row for row in cohort["artifacts"] if row["id"] == "manuscript:pdf"]
    if (
        len(rows) != 1
        or rows[0]["role"] != "complete-manuscript-source-reference"
        or cohort["scope"] != scope
        or cohort.get("original_run_id", cohort.get("run_id")) != run_id
    ):
        raise ValueError("slide references require the exact whole manuscript cohort")
    return reference_slide_numbers(rows[0]["whole_reference"], reader, scope=scope, run_id=run_id, deadline=deadline)


def resolve_source_slide_references(tex: str, config: Any, numbers: dict[str, str] | None) -> str:
    """Reproduce current source SDK semantics using admitted source-only numbers.

    The enclosing whole-source scientific reference supplies this exact map;
    candidate AUX paths and recorded status summaries provide no authority.
    """
    numbers = {} if numbers is None else numbers
    if len(numbers) > 10000 or any(
        not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.\-]*", v) for k, v in numbers.items()
    ):
        raise ValueError("slide source reference number map is not a finite original literal map")
    accessible = config.slides_profile == "accessible"
    if accessible:
        tex = bind_displayed_equation_numbers(tex, numbers)
    else:
        tex = bind_displayed_archive_figure_numbers(tex, numbers, strict=True)

    def sections(segment: str) -> str:
        def replace(match: re.Match[str]) -> str:
            label = match["label"]
            number = numbers.get(label)
            if accessible and number is not None:
                paired = match["authored_open"] and segment[match.end() :].startswith(")")
                number = number if match["command"] == "ref" or paired else f"({number})"
                return ("~" if match["escaped_join"] else "") + (match["authored_open"] or "") + number
            if accessible:
                raise ValueError(f"independent whole-source section number required for {label}")
            return match[0]

        return SECTION.sub(replace, segment)

    tex = transform_tex_prose(tex, sections)
    tex, _, unresolved = resolve_cross_deck_references(
        tex, numbers, resolve_local=accessible, resolve_local_prefixes=() if accessible else ("fig:",)
    )
    if unresolved:
        raise ValueError("independent whole-source numeric reference map is incomplete")

    def fallback(segment: str) -> str:
        def replace(match: re.Match[str]) -> str:
            join = "~" if match["escaped_join"] else ""
            opening = match["authored_open"] or ""
            if accessible:
                raise ValueError("accessible source reference remained unresolved")
            label = match["label"].replace("_", r"\_")
            return join + opening + rf"\texttt{{{label}}}"

        return SECTION.sub(replace, segment)

    return transform_tex_prose(tex, fallback)


def normalize_writer_path(tex: bytes, manuscript: Path, figures: Path) -> bytes:
    """Only admitted source resource roots may relocate during portable replay."""
    text = tex.decode()
    for path, token in ((manuscript, "<SOURCE-MANUSCRIPT>"), (figures, "<SOURCE-FIGURES>")):
        text = text.replace(path.as_posix(), token)
    return text.encode()


def source_slide_reference_displays(
    tex: str,
    source_aux: Path,
    contract: Any,
    numbers: dict[str, str] | None,
    supplied: dict[str, str] | None,
    *,
    archive_section_labels: tuple[str, ...] = (),
) -> dict[str, str]:
    """Bind original reference identities to genuine source-only native labels.

    Archive section fallbacks and local deck counters reproduce current SDK
    behavior. Only the newly compiled source AUX may supply local counters.
    Whole-manuscript source-only numbers supply foreign labels.
    """
    from infrastructure.reporting.native_slide_source import CROSSREF_PREFIXES

    local, native = _declared_numbers(tex, source_aux.read_bytes(), local=True)
    archive = contract.profile == "archive"
    result = dict(supplied or {})
    for row in contract.occurrences:
        if row.kind != "reference":
            continue
        targets = json.loads(row.target) if row.source_start is None else [row.target]
        for label in targets:
            if not label.startswith(CROSSREF_PREFIXES) and row.source_start is None:
                continue
            if archive and label.startswith("sec:") and label in local:
                if label not in archive_section_labels:
                    raise ValueError("archive section reference has no corresponding source heading")
                result[label] = label
            else:
                use_local = archive and label in local and not label.startswith("fig:")
                number = native.get(label) if use_local else (numbers or {}).get(label)
                if number is None:
                    raise ValueError(f"original source-only slide reference number required for {label}")
                result[label] = number
    return result


def archive_source_section_labels(ast: bytes) -> tuple[str, ...]:
    """Exact current Pandoc Header identifier census for archive fallback policy."""
    labels = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("t") == "Header":
                label = value["c"][1][0]
                if isinstance(label, str) and label.startswith("sec:"):
                    labels.append(label)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(json.loads(ast))
    if len(labels) != len(set(labels)):
        raise ValueError("original archive source repeats a section-label declaration")
    return tuple(labels)
