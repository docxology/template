"""Bind every DOM image to its source ordinal, including repeated files."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from infrastructure.reporting.native_html_registry import matches_image_context, registry_census

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_content_contracts import SemanticContentContract

_Row = dict[str, Any]
_Expected = tuple[str, str | None, str | None, dict[str, str] | None]


def _ordered_images(
    expected: list[_Expected], images: list[_Row], findings: list[_Row], missing: str
) -> list[_Row | None]:
    """Never search forward for a replacement or admit an unclaimed native copy."""
    registry = registry_census((record for _, _, _, record in expected if record is not None), images)
    findings.extend(registry)
    if len(images) > len(expected) and not registry:
        findings.append({"code": "html.figure.source-count", "expected": len(expected), "observed": len(images)})
    matched: list[_Row | None] = []
    for index, (identity, target, alternative, record) in enumerate(expected):
        if not target or index >= len(images) or images[index]["src"] != target:
            findings.append({"code": missing, "source_id": identity})
            matched.append(None)
            continue
        image = images[index]
        if type(image.get("alt_present")) is not bool or not (
            image.get("alt") is None or isinstance(image.get("alt"), str)
        ):
            raise ValueError("actual browser omitted image alt attribute observation")
        if record is not None and not matches_image_context(record, image):
            findings.append({"code": "html.figure.registry-context", "source_id": identity, "image_index": index})
        if alternative is not None and (not image["alt_present"] or image.get("alt") != alternative):
            findings.append({"code": "html.figure.alt", "source_id": identity, "image_index": index})
        matched.append(image)
    return matched


def ordered_source_images(
    rows: list[_Row], images: list[_Row], findings: list[_Row], *, missing: str = "html.figure.alt-source"
) -> list[tuple[_Row, _Row | None]]:
    """Keep each original alternative, layout and resampling obligation at its exact index."""
    expected: list[_Expected] = [
        (row["source_id"], row["native_target"], row["expected_alt"], row.get("registry")) for row in rows
    ]
    return list(zip(rows, _ordered_images(expected, images, findings, missing), strict=True))


def ordered_browser_images(
    contract: SemanticContentContract, images: list[_Row], findings: list[_Row]
) -> list[tuple[str, str, _Row | None]]:
    """Keep all projected sources, including missing images that still require source custody."""
    registered = {record["source_id"]: record for record in contract.registered_images}
    rows = contract.browser_images()
    expected: list[_Expected] = [
        (identity, target, alt if alt or identity in registered else None, registered.get(identity))
        for identity, target, alt in rows
    ]
    matched = _ordered_images(expected, images, findings, "html.figure.source")
    return [(identity, target, image) for (identity, target, _), image in zip(rows, matched, strict=True)]
