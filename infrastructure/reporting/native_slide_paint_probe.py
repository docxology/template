"""Bind per-page, per-kind source ordinals without changing production ink."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any


def _identity(kind: str, item: dict[str, Any]) -> tuple[Any, ...]:
    """Position-free identity for one probe object. Real positions stay exact."""
    if kind == "glyph":
        font = re.sub(r"^[A-Z]{6}\+", "", str(item["fontname"]))
        if not item["text"] or item["text"].startswith("(cid:"):
            raise ValueError("slide probe has an unresolved native glyph")
        return (item["text"], font, round(item["size"], 5), item.get("non_stroking_color"))
    if kind == "image":
        return (item["srcsize"], item["bits"], item["width"], item["height"])
    return tuple(
        item.get(key) for key in ("object_type", "linewidth", "fill", "stroke", "stroking_color", "non_stroking_color")
    )


@dataclass
class SlidePaintProbe:
    """The marked TeX is a location probe, never the reference projection.

    TeX specials can alter interword kerning and display skips. Lock the
    complete ordered per-page identity stream, including unmarked theme paint,
    before applying its occurrence ordinals to the *unmodified* native page.
    No search, nearest-neighbour matching, or duplicate elimination is allowed.
    """

    rows: dict[tuple[int, str], tuple[bytes, tuple[int | None, ...]]] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)

    def markers(self, page: int, kind: str, objects: list[Any], *, apply: bool) -> tuple[int | None, ...]:
        self.counts[kind] = self.counts.get(kind, 0) + len(objects)
        if self.counts[kind] > 4_000_000:
            raise ValueError("paired source and slide probe exceed their native object budget")
        digest = hashlib.sha256()
        for obj in objects:
            digest.update(repr(_identity(kind, obj)).encode())
            digest.update(b"\x00")
        key = (page, kind)
        if apply:
            if key not in self.rows or any(obj.get("mcid") is not None for obj in objects):
                raise ValueError("slide paint lacks an independent original and source-marker probe")
            expected, markers = self.rows.pop(key)
            if digest.digest() != expected or len(objects) != len(markers):
                raise ValueError(f"slide probe differs from the ordered source {kind} paint on page {page}")
            return markers
        if key in self.rows:
            raise ValueError("slide paint probe repeated a page")
        markers = tuple(obj.get("mcid") for obj in objects)
        self.rows[key] = (digest.digest(), markers)
        return markers
