"""Metadata line wrapping preserves both the raw DOM and page evidence."""

from __future__ import annotations

from typing import Any

from infrastructure.reporting.native_format_html_metadata import compile_html_config_metadata, inspect_html_metadata


def test_interword_html_writer_wraps_retain_occurrences_and_geometry() -> None:
    source = compile_html_config_metadata("config.yaml", b"paper:\n  title: Two words\n  subtitle: New evidence\n")
    box = {"box": [1, 1, 80, 14], "white_space": "normal", "direct_text": True}
    title = {**box, "text": "Two\nwords", "text_indices": [0]}
    subtitle = {**box, "text": "New\nevidence", "text_indices": [1]}
    fields: dict[str, Any] = {
        "lang": "en",
        "title": ["Two\nwords"],
        "description": ["New evidence"],
        "title_block": [title],
        "subtitle": [subtitle],
    }
    dom = {"config_metadata": fields, "text": [title, subtitle], "width": 100, "height": 100}
    observation = inspect_html_metadata(dom, source)
    assert not observation["findings"]
    assert observation["source_text_indices"] == [0, 1]
    assert observation["placements"][0]["text"] == "Two\nwords"
    for changed in ("Twowords", "Two\n\nwords", "Two\u00a0words", "Two\nother"):
        fields["title"] = [changed]
        assert inspect_html_metadata(dom, source)["findings"]
    fields["title"] = ["Two words"]
    fields["description"] = ["New\nevidence"]
    assert inspect_html_metadata(dom, source)["findings"]
    fields["description"] = ["New evidence"]
    title.update(direct_text=False)
    assert inspect_html_metadata(dom, source)["findings"]
    title.update(white_space="pre", direct_text=True)
    assert inspect_html_metadata(dom, source)["findings"]
    title.update(white_space="normal", hidden=True)
    assert inspect_html_metadata(dom, source)["findings"]
