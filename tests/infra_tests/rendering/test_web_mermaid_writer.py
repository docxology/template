"""Actual trusted Web Mermaid writer and compatibility controls."""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import json
import re
from pathlib import Path
import shutil

import pytest

from infrastructure.core.exceptions import RenderingError
from infrastructure.core.files.portability import sanitize_machine_local_paths
from infrastructure.rendering.chrome import resolve_chrome_executable
from infrastructure.rendering.config import RenderingConfig
from infrastructure.rendering.web_renderer import WebRenderer

_GRAPH = "graph TD\nA --> B"
_TARGET = f"../figures/mermaid_inline/web/inline_mermaid_0002_{sha256(_GRAPH.encode()).hexdigest()[:12]}.png"
_DIAGRAM = f"```mermaid\n{_GRAPH}\n```"
_DEMO = f"````markdown\n{_DIAGRAM}\n````"


@pytest.fixture
def web_project(tmp_path: Path) -> tuple[list[Path], Path, RenderingConfig]:
    pandoc = shutil.which("pandoc")
    if pandoc is None:
        pytest.skip("requires the real Pandoc HTML writer")
    manuscript = tmp_path / "manuscript"
    manuscript.mkdir()
    sample, authored = (manuscript / name for name in ("01_demo.md", "02_diagram.md"))
    sample.write_text(f"# Tutorial\n\n{_DEMO}\n", encoding="utf-8")
    authored.write_text(
        f"# Diagram\n\n{_DIAGRAM}\n<!-- alt: Source connected to reader. -->\n\n*Reader diagram.*\n"
        "\nA literal path /home/example/reader is part of the source.\n",
        encoding="utf-8",
    )
    return (
        [sample, authored],
        manuscript,
        RenderingConfig(
            pandoc_path=pandoc,
            enable_pdf=False,
            enable_slides=False,
            enable_html=True,
            web_dir=str(tmp_path / "output/web"),
            figures_dir=str(tmp_path / "output/figures"),
            output_dir=str(tmp_path / "output"),
        ),
    )


def test_trusted_web_projects_a_fresh_actual_native_raster(
    web_project: tuple[list[Path], Path, RenderingConfig],
) -> None:
    if shutil.which("mmdc") is None or shutil.which("node") is None:
        pytest.skip("requires the actual Mermaid and Node runtime")
    chrome = resolve_chrome_executable()
    if chrome is None:
        pytest.skip("requires an actual Chrome runtime")
    sources, manuscript, config = web_project
    (manuscript / ".puppeteer.json").write_text(json.dumps({"executablePath": str(chrome)}), encoding="utf-8")
    renderer = WebRenderer(config)

    actual = renderer.render_combined(sources, manuscript, "web-figure")
    canonical = actual.parent / "_combined_manuscript.md"
    writer = actual.parent.parent / ".pipeline/web_mermaid_writer.md"
    figure = actual.parent / _TARGET
    assert figure.is_file()
    png = figure.read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(list(figure.parent.glob("*.png"))) == 1
    cache = json.loads(figure.with_suffix(".mermaid-cache.json").read_bytes())
    process = json.loads(figure.with_suffix(".mermaid-process.json").read_bytes())
    assert cache["png_sha256"] == sha256(png).hexdigest()
    assert process["original_exit_code"] == 0
    assert process["input_sha256_before"] == process["input_sha256_after"]
    assert _DEMO in canonical.read_text() and _DIAGRAM in canonical.read_text()
    assert _DEMO in writer.read_text() and writer.read_text().count(_TARGET) == 1

    exact_writer = writer.read_bytes()
    assert b"/home/example/reader" in exact_writer
    sanitize_machine_local_paths(actual.parent.parent)
    assert writer.read_bytes() == exact_writer

    demo, owner = (renderer._output_file_for_source(source) for source in sources)
    for page in (actual, owner):
        body = page.read_text()
        assert f'src="{_TARGET}"' in body and 'alt="Source connected to reader."' in body
        assert "<figcaption>Reader diagram.</figcaption>" in body
    assert _TARGET not in demo.read_text()

    # A same-name artifact from an earlier render has no authority.
    figure.write_bytes(b"old non-PNG")
    renderer.render_combined(sources, manuscript, "web-figure")
    assert figure.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_trusted_web_without_mermaid_cli_leaves_the_author_source(
    web_project: tuple[list[Path], Path, RenderingConfig], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sources, manuscript, config = web_project
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    raster_dir = Path(config.figures_dir, "mermaid_inline", "web")
    raster_dir.mkdir(parents=True)
    stale = raster_dir / Path(_TARGET).name
    stale.write_bytes(b"old raster")
    result = WebRenderer(config).render_combined(sources, manuscript, "web-fallback")
    assert not stale.exists()
    assert not (result.parent.parent / ".pipeline/web_mermaid_writer.md").exists()
    assert re.search(r'class="[^"]*\bmermaid\b[^"]*"', result.read_text())
    assert _TARGET not in result.read_text()


def test_trusted_web_refuses_a_linked_raster_namespace(
    web_project: tuple[list[Path], Path, RenderingConfig], tmp_path: Path
) -> None:
    sources, manuscript, config = web_project
    unrelated = tmp_path / "untouched"
    unrelated.mkdir()
    tracked = unrelated / "existing.txt"
    tracked.write_text("unchanged", encoding="utf-8")
    output = Path(config.figures_dir, "mermaid_inline")
    output.mkdir(parents=True)
    (output / "web").symlink_to(unrelated, target_is_directory=True)

    with pytest.raises((OSError, ValueError, RenderingError)):
        WebRenderer(config).render_combined(sources, manuscript, "web-path-control")

    assert tracked.read_text() == "unchanged"
    assert {path.name for path in unrelated.iterdir()} == {"existing.txt"}


def test_untrusted_web_keeps_its_existing_source_only_path(
    web_project: tuple[list[Path], Path, RenderingConfig], tmp_path: Path
) -> None:
    sources, manuscript, config = web_project
    # The pre-existing untrusted policy refuses even a raw author alt comment.
    sources[1].write_text(f"# Diagram\n\n{_DIAGRAM}\n", encoding="utf-8")
    untrusted = replace(config, security_profile="untrusted", untrusted_temp_root=str(tmp_path))
    result = WebRenderer(untrusted).render_combined(sources, manuscript, "web-untrusted-control")
    assert re.search(r'class="[^"]*\bmermaid\b[^"]*"', result.read_text())
    assert _TARGET not in result.read_text()
    assert not Path(config.figures_dir, "mermaid_inline", "web").exists()
    assert not Path(config.output_dir, ".pipeline/web_mermaid_writer.md").exists()
