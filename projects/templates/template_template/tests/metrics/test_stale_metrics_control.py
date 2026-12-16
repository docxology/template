"""Stale-metrics negative control for template_template.

Verifies that the generated metrics JSON (when present in output/) matches
the live repo state, and that the metrics dict contains the expected keys
with non-stale values. This closes the TODO item: "Add negative controls
for stale generated metrics."
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from template_template.metrics.metrics import build_manuscript_metrics_dict

from helpers import PROJECT_DIR, REPO_ROOT


def test_metrics_dict_has_expected_keys() -> None:
    """The metrics dict must contain the canonical set of keys."""
    metrics = build_manuscript_metrics_dict(REPO_ROOT)
    expected_keys = {
        "coverage_floor_infrastructure",
        "coverage_floor_project",
        "figure_font_floor_pt",
        "figure_dpi",
    }
    assert expected_keys.issubset(metrics.keys()), f"Missing keys: {expected_keys - set(metrics.keys())}"


def test_metrics_dict_counts_are_positive() -> None:
    """Core live-count metrics must be positive integers, not stale zeros."""
    metrics = build_manuscript_metrics_dict(REPO_ROOT)
    # Only check counts that must always be positive in a healthy repo
    always_positive_keys = [
        "module_count",
        "project_count",
        "pipeline_stage_count",
        "python_file_count",
    ]
    for key in always_positive_keys:
        if key in metrics:
            value = metrics[key]
            if isinstance(value, int):
                assert value > 0, f"Stale zero count for {key}: {value}"


def test_generated_metrics_json_matches_live_repo_when_present() -> None:
    """If output/data/metrics.json exists, it must match the live metrics dict.

    This is the stale-metrics negative control: if the generated file
    drifts from the live repo state, the test fails.
    """
    metrics_path = PROJECT_DIR / "output" / "data" / "metrics.json"
    if not metrics_path.is_file():
        # No generated metrics file — nothing to check for staleness
        return

    generated = json.loads(metrics_path.read_text(encoding="utf-8"))
    live = build_manuscript_metrics_dict(REPO_ROOT)

    # Check that key policy values match
    policy_keys = [
        "coverage_floor_infrastructure",
        "coverage_floor_project",
        "figure_font_floor_pt",
        "figure_dpi",
    ]
    for key in policy_keys:
        if key in generated and key in live:
            assert generated[key] == live[key], f"Stale metric {key}: generated={generated[key]}, live={live[key]}"


def test_generated_snapshot_states_the_live_platform_version() -> None:
    """Negative control: a release bump cannot leave the snapshot naming the old platform.

    The committed metrics and panel manifests are generated artifacts, so no test
    rebuilds them; without this control an old snapshot kept claiming the previous
    release through the whole of the 4.3.0 bump. The version is the one field that
    must always track the installed distribution, so it is compared here while
    freely varying counts are left to the regeneration step.
    """
    version = build_manuscript_metrics_dict(REPO_ROOT)["infrastructure_version"]
    metrics_path = PROJECT_DIR / "output" / "data" / "metrics.json"
    assert json.loads(metrics_path.read_text(encoding="utf-8"))["infrastructure_version"] == version, (
        f"stale metrics snapshot: regenerate it for platform {version}"
    )
    panels_path = PROJECT_DIR / "output" / "figures" / "architecture_overview.panels.json"
    if not panels_path.is_file():
        return
    panels = json.loads(panels_path.read_text(encoding="utf-8"))
    stale = [panel["alt"] for panel in panels["panels"] if f", {version}: " not in panel["alt"]]
    assert not stale, f"stale panel manifest for platform {version}: {stale[:2]}"


def test_metrics_dict_does_not_contain_private_project_names() -> None:
    """Negative control: private/local project names must not appear in metrics."""
    metrics = build_manuscript_metrics_dict(REPO_ROOT)
    # These are known private lifecycle paths that should never appear
    forbidden_substrings = ["working/", "ongoing/", "archive/", "published/", "active/"]
    metrics_str = json.dumps(metrics)
    for forbidden in forbidden_substrings:
        assert forbidden not in metrics_str, f"Private path segment '{forbidden}' found in metrics"


def test_manuscript_refresh_only_retires_held_unchanged_chapters(tmp_path: Path) -> None:
    import hashlib

    from infrastructure.rendering.manuscript_composition import COMBINED_RELATIVE_PATH, write_manuscript_composition
    from template_template.metrics.inject_metrics import _retired_chapters, render_all_chapters

    source = tmp_path / "manuscript"
    source.mkdir()
    dest = tmp_path / "output/manuscript"
    for name in ("01_intro.md", "02_merge.md", "03_merge.md"):
        (source / name).write_text("# " + name + " ${value}\n", encoding="utf-8")
    chapters = render_all_chapters(source, {"value": "original"}, dest)
    start = dest / "00_00_transmission_begin.md"
    end = dest / "99_zz_transmission_end.md"
    start.write_bytes(b"Start")
    end.write_bytes(b"End")
    notes = dest / "10_private.md"
    notes.write_bytes(b"Preserve")
    inputs = [start, *chapters, notes, end]
    # Own only the two original outputs. The renderer also read a private note.
    owned = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in chapters[1:]}
    combined = tmp_path / COMBINED_RELATIVE_PATH
    combined.parent.mkdir()
    combined.write_bytes(b"\n".join(c.read_bytes() for c in inputs))
    write_manuscript_composition(tmp_path, "templates/template_template", inputs, combined)
    for path in chapters[1:]:
        (source / path.name).unlink()
    assert _retired_chapters(source, dest, owned) == chapters[1:]
    last = chapters[-1]
    original = last.read_bytes()
    last.write_bytes(original.upper())
    with pytest.raises(ValueError, match="differs from its last composition"):
        _retired_chapters(source, dest, owned)
    assert all(path.exists() for path in inputs)
    last.unlink()
    last.symlink_to(notes)
    with pytest.raises((ValueError, OSError)):
        _retired_chapters(source, dest, owned)
    assert last.is_symlink() and chapters[1].is_file()
    last.unlink()
    last.write_bytes(original)
    active = source / chapters[0].name
    active.rename(source / "draft")
    with pytest.raises(ValueError, match="active manuscript"):
        _retired_chapters(source, dest, owned)
    assert last.is_file()
    (source / "draft").rename(active)
    # A fresh, valid composition still cannot authorize an unrelated path or
    # replace the recorded digest of a chapter approved for retirement.
    last.write_bytes(original.upper())
    combined.write_bytes(b"\n".join(c.read_bytes() for c in inputs))
    write_manuscript_composition(tmp_path, "templates/template_template", inputs, combined)
    with pytest.raises(ValueError, match="approved content"):
        _retired_chapters(source, dest, owned)
    for _ in range(2):
        write_manuscript_composition(tmp_path, "templates/template_template", inputs, combined)
        assert render_all_chapters(source, {"value": "new"}, dest) == chapters[:1]
        combined.write_bytes(b"\n".join(c.read_bytes() for c in inputs))
        assert all(p.exists() for p in inputs)
    assert last.read_bytes() == original.upper()
    assert notes.read_bytes() == b"Preserve" and start.read_bytes() == b"Start" and end.read_bytes() == b"End"
    assert b"new" in chapters[0].read_bytes()
