"""Collect exact formalism references using Pandoc's fenced Div syntax."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path

from infrastructure.rendering._pandoc_filters import FORMALISM_KINDS


def _divs(node: object) -> Iterator[tuple[str, set[str]]]:
    """Walk nested blocks, including quotes and lists, ignoring code and raw HTML."""
    if isinstance(node, list):
        for child in node:
            yield from _divs(child)
    elif isinstance(node, dict):
        value = node.get("c")
        if node.get("t") == "Div" and isinstance(value, list) and value:
            label, classes, _ = value[0]
            if label:
                yield label, set(classes)
        yield from _divs(value)


def formalism_targets(chapters: Mapping[Path, str]) -> dict[str, Path]:
    """Resolve only numbered Divs, with custom kinds shared across chapter files.

    No renderer is invoked. Pandoc reads the source as Markdown and returns its
    syntax tree. Absent or failed parsing never exempts an unknown citation.
    """
    if not any(":::" in text for text in chapters.values()):
        return {}
    pandoc = shutil.which("pandoc")
    if not pandoc:
        return {}
    kinds = {entry.css_class for entry in FORMALISM_KINDS}
    candidates: list[tuple[Path, str, set[str]]] = []
    for path, text in chapters.items():
        if ":::" not in text and "formalism_kinds" not in text:
            continue
        try:
            parsed = subprocess.run(
                [pandoc, "--from=markdown", "--to=json"],
                input=text,
                text=True,
                encoding="utf-8",
                capture_output=True,
                check=True,
                timeout=30,
            )
            doc = json.loads(parsed.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        custom = doc["meta"].get("formalism_kinds", {})
        if custom.get("t") == "MetaMap":
            kinds.update(custom["c"])
        candidates.extend((path, label, classes) for label, classes in _divs(doc["blocks"]))
    return {
        label: path
        for path, label, classes in candidates
        if classes & kinds and not classes & {"unnumbered", "theorem-box"}
    }
