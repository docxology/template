"""Tests for registry-backed figures."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from matplotlib import pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from infrastructure.validation.content.figure_validator import validate_figure_registry
from template_sia.figures import write_all_figures
from template_sia.figures.figure_registry import FIGURE_SPECS, build_metric_figure_alt_texts, write_figure_registry
from template_sia.figures.sia_generation_heatmap import write_sia_generation_heatmap
from template_sia.figures.sia_improvement_delta import write_sia_improvement_delta
from template_sia.figures.sia_loop_diagram import _loop_figure
from template_sia.figures.sia_metrics import _fmt, write_sia_metric_progression
from template_sia.loop.loop import run_sia_loop_project

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Markdown sections that reference each figure (single source of truth for captions).
_MANUSCRIPT_SECTIONS = (
    PROJECT_ROOT / "manuscript" / "02_methodology.md",
    PROJECT_ROOT / "manuscript" / "03_results.md",
)

Copy = Callable[[Path], Path]


def _make_minimal_project(
    tmp_path: Path,
    copy_project_sandbox: Copy,
    *,
    generations: list[dict[str, Any]],
) -> Path:
    """Create a sandbox project with a hand-crafted run_summary.json."""
    project = tmp_path / "proj"
    copy_project_sandbox(project)
    if (project / "output").exists():
        shutil.rmtree(project / "output")
    summary_dir = project / "output" / "runs" / "run_1"
    summary_dir.mkdir(parents=True)
    payload = {
        "run_id": 1,
        "live": False,
        "max_generations": len(generations),
        "task_dir": str(project / "tasks" / "mini_classify"),
        "generations": generations,
    }
    (summary_dir / "run_summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return project


def test_loop_labels_and_arrowheads_clear_the_nodes() -> None:
    """Measure real artist bounds at the publication resolution."""
    fig = _loop_figure()
    try:
        fig.set_dpi(160)
        fig.canvas.draw()
        ax = fig.axes[0]
        nodes = [p.get_window_extent() for p in ax.patches if isinstance(p, FancyBboxPatch)]
        arrows = [p.get_window_extent() for p in ax.patches if isinstance(p, FancyArrowPatch)]
        labels = {t.get_text(): t.get_window_extent() for t in ax.texts}
        assert len(nodes) == len(arrows) == 3
        for i, caption in enumerate(("gen n", "results.json")):
            left, right = nodes[i].x1, nodes[i + 1].x0
            text, arrow = labels[caption], arrows[i]
            assert left < text.x0 < text.x1 < right
            assert abs((text.x0 + text.x1) - (left + right)) < 2
            assert left < arrow.x0 < arrow.x1 < right
            assert arrow.y1 < text.y0
        assert arrows[2].y1 < min(node.y0 for node in nodes)
        assert arrows[2].y0 > labels["generation  n  →  n+1"].y1
    finally:
        plt.close(fig)


def test_figures_are_deterministic_pngs(tmp_path: Path, copy_project_sandbox: Copy):
    project = copy_project_sandbox(tmp_path / "proj")
    run_sia_loop_project(project, live=False)
    first = write_all_figures(project)
    first_pngs = [path for path in first if path.suffix == ".png"]
    hashes_first = [hashlib.sha256(path.read_bytes()).hexdigest() for path in first_pngs]
    second = write_all_figures(project)
    second_pngs = [path for path in second if path.suffix == ".png"]
    hashes_second = [hashlib.sha256(path.read_bytes()).hexdigest() for path in second_pngs]
    assert hashes_first == hashes_second
    for path in first_pngs:
        assert path.is_file()
        assert path.stat().st_size > 0
        assert path.suffix == ".png"
    assert project / "output" / "figures" / "figure_registry.json" in first


def test_figure_specs_match_manuscript():
    """Each registered caption and filename must appear in the manuscript markdown.

    The figure registry NOTE asks captions to mirror the canonical manuscript
    captions; this enforces that contract so the two cannot silently drift.
    Markdown inline-code backticks are stripped before comparison because the
    manuscript wraps symbol names (e.g. ``write_sia_loop_topology``) in code spans.
    """
    combined = "".join(path.read_text(encoding="utf-8") for path in _MANUSCRIPT_SECTIONS).replace("`", "")
    for spec in FIGURE_SPECS:
        assert spec.filename in combined, f"figure file {spec.filename} not referenced"
        assert spec.caption in combined, f"caption drift for {spec.figure_id}"


def test_figure_registry_validates_manuscript_references(tmp_path: Path, copy_project_sandbox: Copy):
    project = copy_project_sandbox(tmp_path / "proj")
    run_sia_loop_project(project, live=False)
    paths = write_all_figures(project)
    registry = project / "output" / "figures" / "figure_registry.json"

    ok, issues = validate_figure_registry(
        registry,
        project / "manuscript",
        require_accessibility=True,
    )

    assert registry in paths
    assert ok, issues


# ── edge-case figure paths ───────────────────────────────────────────────────


def test_fmt_above_one():
    """_fmt must return a two-decimal float for values > 1.0 (non-percentage range)."""
    assert _fmt(1.5) == "1.50"
    assert _fmt(2.0) == "2.00"


def test_write_sia_generation_heatmap_empty_metrics(tmp_path: Path, copy_project_sandbox: Copy):
    """Empty run_summary (no generations) must produce a placeholder PNG without error."""
    project = _make_minimal_project(tmp_path, copy_project_sandbox, generations=[])
    out = write_sia_generation_heatmap(project)
    assert out.is_file()
    assert out.stat().st_size > 0
    assert out.suffix == ".png"


def test_write_sia_improvement_delta_single_generation(tmp_path: Path, copy_project_sandbox: Copy):
    """A single-generation run has no delta pairs — must produce a placeholder PNG."""
    project = _make_minimal_project(
        tmp_path,
        copy_project_sandbox,
        generations=[
            {
                "generation": 1,
                "evaluation": {"metric_name": "accuracy", "metric_value": 0.5, "n_samples": 6},
            }
        ],
    )
    out = write_sia_improvement_delta(project)
    assert out.is_file()
    assert out.stat().st_size > 0
    assert out.suffix == ".png"


def test_write_sia_metric_progression_single_generation(tmp_path: Path, copy_project_sandbox: Copy):
    """Single-generation run must produce a valid PNG (no shading band, no legend)."""
    project = _make_minimal_project(
        tmp_path,
        copy_project_sandbox,
        generations=[
            {
                "generation": 1,
                "evaluation": {"metric_name": "accuracy", "metric_value": 0.75, "n_samples": 6},
            }
        ],
    )
    out = write_sia_metric_progression(project)
    assert out.is_file()
    assert out.stat().st_size > 0

    # Collection can warm loop imports first; a real cold process must support the public figure API too.
    expected_sha = hashlib.sha256(out.read_bytes()).hexdigest()
    program = """
import json
from pathlib import Path
import sys
source = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(source))
from template_sia.figures import write_sia_metric_progression
from template_sia.figures import sia_metrics
assert Path(sia_metrics.__file__).resolve() == source / 'template_sia/figures/sia_metrics.py'
output = write_sia_metric_progression(Path(sys.argv[2]))
print(json.dumps({'output': str(output), 'provider': str(sia_metrics.__file__)}))
"""
    cold = subprocess.run(
        [sys.executable, "-I", "-B", "-c", program, str(PROJECT_ROOT / "src"), str(project)],
        cwd=tmp_path,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", MPLCONFIGDIR=str(tmp_path / "cold-mpl-cache")),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert cold.returncode == 0, cold.stdout + cold.stderr
    assert Path(json.loads(cold.stdout)["output"]) == out
    assert hashlib.sha256(out.read_bytes()).hexdigest() == expected_sha


def test_write_sia_metric_progression_above_one_values(tmp_path: Path, copy_project_sandbox: Copy):
    """Metrics > 1.0 (e.g. F1 macro or raw counts) must use raw float formatting."""
    project = _make_minimal_project(
        tmp_path,
        copy_project_sandbox,
        generations=[
            {
                "generation": 1,
                "evaluation": {"metric_name": "score", "metric_value": 1.5, "n_samples": 6},
            },
            {
                "generation": 2,
                "evaluation": {"metric_name": "score", "metric_value": 1.8, "n_samples": 6},
            },
        ],
    )
    out = write_sia_metric_progression(project)
    assert out.is_file()
    assert out.stat().st_size > 0


def test_write_sia_metric_progression_empty_metrics(tmp_path: Path, copy_project_sandbox: Copy):
    """Zero-generation run must produce a valid PNG (empty values, no lines drawn)."""
    project = _make_minimal_project(tmp_path, copy_project_sandbox, generations=[])
    out = write_sia_metric_progression(project)
    assert out.is_file()
    assert out.stat().st_size > 0


def test_registry_alt_text_follows_alternate_generation_metrics(tmp_path: Path, copy_project_sandbox: Copy):
    project = _make_minimal_project(
        tmp_path,
        copy_project_sandbox,
        generations=[
            {"generation": 1, "evaluation": {"metric_name": "accuracy", "metric_value": 0.4, "n_samples": 3}},
            {"generation": 2, "evaluation": {"metric_name": "accuracy", "metric_value": 0.7, "n_samples": 6}},
            {"generation": 3, "evaluation": {"metric_name": "accuracy", "metric_value": 0.5, "n_samples": 9}},
        ],
    )

    payload = json.loads(write_figure_registry(project).read_text(encoding="utf-8"))
    alt = {record["label"]: record["metadata"]["alt_text"] for record in payload["figures"]}

    assert "40.0% to 50.0%" in alt["fig:sia-metric-progression"]
    assert "sample counts range from 3 to 9" in alt["fig:sia-generation-heatmap"]
    assert "1 positive, 1 negative, and 0 unchanged" in alt["fig:sia-improvement-delta"]
    assert "cumulative change is +10.0%" in alt["fig:sia-improvement-delta"]
    assert "holds accuracy at 1.0" not in " ".join(alt.values())


def test_registry_alt_text_handles_empty_generation_history(tmp_path: Path, copy_project_sandbox: Copy):
    project = _make_minimal_project(tmp_path, copy_project_sandbox, generations=[])

    payload = json.loads(write_figure_registry(project).read_text(encoding="utf-8"))
    alt = {record["label"]: record["metadata"]["alt_text"] for record in payload["figures"]}

    assert "no generation points" in alt["fig:sia-metric-progression"]
    assert "no metric data" in alt["fig:sia-generation-heatmap"]
    assert "at least two generations" in alt["fig:sia-improvement-delta"]


def test_incomplete_run_does_not_imply_a_trend() -> None:
    alt = build_metric_figure_alt_texts([{"metric_value": None, "n_samples": 3}])
    assert "no trend is inferred" in alt["fig:sia-metric-progression"]
    assert "at least two generations" in alt["fig:sia-improvement-delta"]
