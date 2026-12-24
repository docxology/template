"""Direct real-file controls for failure-safe figure writes."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pytest

from visualizations.figure_io import save_figure_png


def test_semantic_readers_do_not_load_a_plotting_backend() -> None:
    """A fresh validator should not trigger global font discovery."""
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            "import sys; sys.path.insert(0, 'src'); "
            "from gates.documentation_contract import check_documentation_contract; "
            "from manuscript.sheaf.semantic import semantic_gluing_issues; "
            "from roadmap_tracks.sheaf_track_validation import validate_sheaf_track_artifacts; "
            "from visualizations.figure_io import image_render_metrics; "
            "assert 'matplotlib' not in sys.modules",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        timeout=30,
    )


def test_visualization_package_preserves_its_figure_exports() -> None:
    import visualizations
    from visualizations import figures

    for name in visualizations.__all__:
        assert name in dir(visualizations)
        assert getattr(visualizations, name) is getattr(figures, name)
    with pytest.raises(AttributeError):
        getattr(visualizations, "missing_figure")


def test_save_figure_png_removes_atomic_work_file_when_save_fails(tmp_path: Path) -> None:
    """A real matplotlib failure must not leave a hidden pseudo-artifact."""
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1])
    output = tmp_path / "figures" / "line.png"

    with pytest.raises(ValueError, match="dpi must be positive"):
        save_figure_png(fig, output, dpi=0)

    assert not output.exists()
    assert not list(output.parent.glob(".line.*.png"))
    assert not plt.fignum_exists(fig.number)
