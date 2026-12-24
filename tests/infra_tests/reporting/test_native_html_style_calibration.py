"""Independent Source writer/UA calibration accepts only equivalent probe text."""

from __future__ import annotations

import time
from typing import Any

import pytest

from infrastructure.reporting.native_format_html_source_styles import SOURCE_UA_CALIBRATION_BLOCKER
from infrastructure.reporting.native_format_html_style_calibration import (
    CALIBRATION_SCRIPT,
    PROBE_TEXT,
    _html_text,
    _key,
    apply_source_style_calibration,
)


def _source_and_observed(text: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    style = {
        "authored_color": "#1a1a1a",
        "expected_postscript_name": "LiberationSerif",
        "font_weight": "400",
        "font_style": "normal",
        "original_ancestry": ["Plain"],
    }
    key = _key(style)
    profile_row = {
        "postScriptName": "LiberationSerif",
        "sha256": "0" * 64,
        "byte_length": 4096,
    }
    characters = {
        "source_style_profile": {
            "physical_font_assets": [profile_row],
            "default_style_contract": {"font_family": "serif", "font_px": 14.4},
        },
        "runs": [{"source_style": style}],
        "blockers": [SOURCE_UA_CALIBRATION_BLOCKER],
        "digest": "1" * 64,
    }
    source = {"characters": characters, "digest": "2" * 64}
    observed = {
        "ready": "complete",
        "source_font_buffers": [{"schema_version": "template-source-web-font-buffer-v1", **profile_row}],
        "text": [
            {
                "source_id": key,
                "text": text,
                "font_px": 14.4,
                "font_weight": "400",
                "font_style": "normal",
                "color": "rgb(26, 26, 26)",
                "platform_fonts": [{"postScriptName": "LiberationSerif"}],
            }
        ],
    }
    return source, observed


@pytest.mark.parametrize(
    "observed_text",
    [
        PROBE_TEXT,
        "AV\noffice e\u0301",
        "AV\toffice e\u0301",
        "AV \n office e\u0301",
        "  AV office e\u0301  ",
    ],
)
def test_writer_wrapped_probe_text_is_calibrated_as_one_space(observed_text: str) -> None:
    source, observed = _source_and_observed(observed_text)
    calibrated = apply_source_style_calibration(source, observed, deadline=time.monotonic() + 30)
    assert SOURCE_UA_CALIBRATION_BLOCKER not in calibrated["characters"]["blockers"]
    assert calibrated["independent_style_calibration"]["Source_role_font_px"] == {
        _key(source["characters"]["runs"][0]["source_style"]): 14.4
    }


@pytest.mark.parametrize("observed_text", ["AV office X", "AV office \u00e9", "AVoffice e\u0301", "AV \noffice X"])
def test_substituted_probe_words_still_refuse(observed_text: str) -> None:
    source, observed = _source_and_observed(observed_text)
    with pytest.raises(ValueError, match="text or color differs"):
        apply_source_style_calibration(source, observed, deadline=time.monotonic() + 30)


def test_non_string_observed_text_is_a_text_refusal_not_a_type_error() -> None:
    source, observed = _source_and_observed(None)
    with pytest.raises(ValueError, match="text or color differs"):
        apply_source_style_calibration(source, observed, deadline=time.monotonic() + 30)


def test_calibration_script_uses_exact_computed_font_size_without_float_rounding() -> None:
    assert "element.computedStyleMap().get('font-size')" in CALIBRATION_SCRIPT
    assert "font_px:measured.value" in CALIBRATION_SCRIPT
    assert "parseFloat(style.fontSize)" not in CALIBRATION_SCRIPT


def test_exact_computed_font_size_precision_is_preserved() -> None:
    source, observed = _source_and_observed(PROBE_TEXT)
    # Chromium's Typed OM exposes the exact float32 value produced by an em
    # cascade; parseFloat("21.6px") loses the distinction at layout boundaries.
    exact = 21.599998474121094
    observed["text"][0]["font_px"] = exact
    calibrated = apply_source_style_calibration(source, observed, deadline=time.monotonic() + 30)
    key = _key(source["characters"]["runs"][0]["source_style"])
    assert calibrated["independent_style_calibration"]["Source_role_font_px"] == {key: exact}
    assert calibrated["characters"]["runs"][0]["source_style"]["independent_font_px"] == exact


def test_html_text_collapses_only_html_collapsible_whitespace() -> None:
    assert _html_text(" AV\n office\t\re\u0301\f") == PROBE_TEXT
    # A no-break space is not HTML-collapsible and must remain a difference.
    assert _html_text("AV\u00a0office e\u0301") != PROBE_TEXT
