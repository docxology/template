"""Measure Source-selected raised and lowered glyphs in actual PDFMiner word runs."""

from __future__ import annotations

import math
import re
from typing import Any, NamedTuple

from infrastructure.reporting.native_format_content_contracts import text_tokens
from infrastructure.reporting.native_format_pdf_reference_parity import font_identity


class Script(NamedTuple):
    role: str
    before: str
    digits: str
    after: str

    @property
    def word(self) -> str:
        return self.before + self.digits + self.after


def bind_script_spans(
    text: str, tokens: tuple[str, ...], owner: str, spans: list[tuple[dict[str, Any], int, int]]
) -> None:
    """Bind the sub-token script to one exact contiguous scientific word."""
    for row, start, end in spans:
        digits = text[start:end]
        prefix = re.search(r"[A-Za-z]{1,48}\Z", text[:start])
        suffix = re.match(r"[A-Za-z]{0,48}", text[end:])
        if (
            not prefix
            or not suffix
            or not re.fullmatch("[0-9]{1,6}", digits)
            or row["content"] != [{"t": "Str", "c": digits}]
        ):
            continue
        before = text_tokens(text[: prefix.start()])
        word = prefix[0] + digits + suffix[0]
        if before + (word,) + text_tokens(text[end + len(suffix[0]) :]) == tokens:
            row["script"] = {
                "body": owner,
                "token": len(before),
                "before": prefix[0],
                "number": digits,
                "after": suffix[0],
            }


def requested_scripts(occurrences: tuple[dict[str, Any], ...]) -> frozenset[Script]:
    """No generic digit splitting. All eligible operands are selected by the admitted AST."""
    roles = set()
    for row in occurrences:
        if script := row.get("script"):
            roles.add(Script(row["kind"], script["before"], script["number"], script["after"]))
        if note := row.get("footnote"):
            roles.add(Script("Callout", note["before"], note["number"], ""))
            roles.add(Script("NoteLabel", "", note["number"], note["first"]))
    return frozenset(roles)


def _bounds(chars: list[dict[str, Any]]) -> list[float]:
    return [float(op(c[key] for c in chars)) for op, key in ((min, "x0"), (min, "top"), (max, "x1"), (max, "bottom"))]


def _run(script: Script, pieces: list[dict[str, Any]]) -> dict[str, Any] | None:
    chars = [c for piece in pieces for c in piece["chars"]]
    if len(chars) != len(script.word) or "".join(c["text"] for c in chars) != script.word:
        return None
    # A real, horizontal PDF text matrix is needed to distinguish baseline
    # movement from differences in glyph ascenders or the font's bounding box.
    if any(
        len(c["text"]) != 1
        or tuple(c["matrix"][:4]) != (1, 0, 0, 1)
        or not all(math.isfinite(x) for x in (*c["matrix"], c["size"], c["x0"], c["x1"], c["top"], c["bottom"]))
        or c["x0"] >= c["x1"]
        or c["top"] >= c["bottom"]
        for c in chars
    ):
        return None
    start = len(script.before)
    end = start + len(script.digits)
    base = chars[:start] + chars[end:]
    raised = chars[start:end]
    for group in (base, raised):
        first = group[0]
        if any(
            abs(c["size"] - first["size"]) > 0.05
            or abs(c["matrix"][5] - first["matrix"][5]) > 0.05
            or c["fontname"] != first["fontname"]
            for c in group
        ):
            return None
    size, small = float(base[0]["size"]), float(raised[0]["size"])
    baseline, script_line = float(base[0]["matrix"][5]), float(raised[0]["matrix"][5])
    delta = (script_line - baseline) * (-1 if script.role == "Subscript" else 1)
    if (
        size < (7.5 if script.role == "NoteLabel" else 9)
        or not 0.55 * size <= small <= 0.85 * size
        or not 0.15 * size <= delta <= 0.55 * size
        or any(not -0.12 * size <= b["x0"] - a["x1"] <= 0.15 * size for a, b in zip(chars, chars[1:]))
    ):
        return None
    left, top, right, bottom = _bounds(chars)
    return {
        "text": script.word,
        "chars": chars,
        "x0": left,
        "top": top,
        "x1": right,
        "bottom": bottom,
        "inline_role": {
            "kind": script.role,
            "word": script.word,
            "number": script.digits,
            "parts": [item["text"] for item in pieces],
            "baseline_pt": baseline,
            "script_baseline_pt": script_line,
            "size_pt": size,
            "script_size_pt": small,
            "base_box_pt": _bounds(base),
            "script_box_pt": _bounds(raised),
            "glyph_boxes_pt": [_bounds([c]) for c in raised],
            "fonts": [font_identity(c["fontname"]) for c in (base[0], raised[0])],
        },
    }


def measured_words(words: list[dict[str, Any]], scripts: frozenset[Script]) -> list[dict[str, Any]]:
    """Join up to three adjacent native pieces only after measuring an exact Source run."""
    patterns: dict[str, list[Script]] = {}
    for script in scripts:
        patterns.setdefault(script.word, []).append(script)
    initial = {word[0] for word in patterns}
    result = []
    i = 0
    while i < len(words):
        options = []
        if words[i]["text"][:1] in initial:
            key = ""
            for end in range(i, min(len(words), i + 3)):
                key += words[end]["text"]
                for pattern in patterns.get(key, []):
                    if observed := _run(pattern, words[i : end + 1]):
                        options.append((observed, end + 1))
        if len(options) == 1:
            observed, i = options[0]
            result.append(observed)
        else:
            result.append(words[i])
            i += 1
    return result


def measured_tokens(word: dict[str, Any]) -> tuple[str, ...]:
    """Preserve both numeric markers, including ones fused to a native word."""
    run = word.get("inline_role")
    if run and run["kind"] in {"Callout", "NoteLabel"}:
        n = run["number"]
        if run["kind"] == "Callout":
            return (*text_tokens(word["text"][: -len(n)]), n)
        return (n, *text_tokens(word["text"][len(n) :]))
    return text_tokens(word["text"])


def measure_ink(gray: Any, boxes: list[list[float]], policy: dict[str, Any]) -> list[dict[str, Any]]:
    """Require visible raster contrast in every individual script glyph."""
    observed = []
    for box in boxes:
        roi = tuple((math.floor if i < 2 else math.ceil)(point * 150 / 72) for i, point in enumerate(box))
        if not (0 <= roi[0] < roi[2] <= gray.width and 0 <= roi[1] < roi[3] <= gray.height):
            return []
        region = gray.crop(roi)
        low, high = region.getextrema()
        threshold = policy["min_word_luminance_range"]
        ink = sum(region.histogram()[: max(0, high - threshold + 1)]) / (region.width * region.height)
        if high - low < threshold or ink < policy["min_word_ink_fraction"]:
            return []
        observed.append({"roi_px": list(roi), "luminance_range": high - low, "ink_fraction": round(ink, 8)})
    return observed
