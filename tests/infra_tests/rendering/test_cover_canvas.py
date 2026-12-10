"""Real Agg-raster controls for the shared cover canvas; no rendering authority invented.

Every check drives the real deterministic rasteriser and observes actual
PNG/SVG bytes, manifest metrics and fail-closed refusals under ``tmp_path``.
Nothing is mocked. The palette derivation makes spec-level blank output
unreachable (the dark ``deep`` background alone is nonwhite), so the
blank-canvas refusal is exercised through the module's own declared ink
threshold -- the only honest control surface for that gate.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as element_tree
from dataclasses import replace
from pathlib import Path

import matplotlib.image as mpimg
import pytest

from infrastructure.rendering import cover_canvas
from infrastructure.rendering.cover_canvas import (
    MOTIFS,
    CoverManifest,
    CoverPalette,
    CoverSpec,
    render_cover,
)

SCHEMA = "template-cover-canvas-v1"
SIZE = (960, 1280)  # fast to raster, still above the 9 pt typography floor
MANIFEST_KEYS = {
    "schema",
    "png_path",
    "svg_path",
    "generated_by",
    "width_px",
    "height_px",
    "nonwhite_fraction",
    "color_variance",
    "png_bytes",
    "svg_bytes",
}


def _spec(**overrides: object) -> CoverSpec:
    """Build a valid cover spec, applying *overrides* through ``dataclasses.replace``."""
    base = CoverSpec(
        seed=7,
        size=SIZE,
        palette=CoverPalette("#1B2A4A", "#D9A441"),
        motif="ring",
        title="Sheaf Tracks",
        subtitle="A deterministic cover canvas",
        caption="infrastructure/rendering/cover_canvas.py",
    )
    return replace(base, **overrides)


def test_identical_specs_render_byte_identical_rasters(tmp_path: Path) -> None:
    first = render_cover(_spec(), tmp_path / "first")
    second = render_cover(_spec(), tmp_path / "second")
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    assert (first_dir / "cover_art.png").read_bytes() == (second_dir / "cover_art.png").read_bytes()
    assert (first_dir / "cover_art.svg").read_bytes() == (second_dir / "cover_art.svg").read_bytes()
    assert isinstance(first, CoverManifest)
    assert first == second  # frozen-dataclass equality: every measured metric matches too


@pytest.mark.parametrize("motif", MOTIFS)
def test_every_motif_renders_ink_and_a_complete_manifest(tmp_path: Path, motif: str) -> None:
    manifest = render_cover(_spec(motif=motif), tmp_path)
    png_path = tmp_path / "cover_art.png"
    svg_path = tmp_path / "cover_art.svg"
    manifest_path = tmp_path / "cover_art_manifest.json"
    assert png_path.is_file()
    assert svg_path.is_file()
    assert manifest_path.is_file()

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(payload) == MANIFEST_KEYS
    assert payload["schema"] == SCHEMA
    assert payload["generated_by"].endswith("cover_canvas.py::render_cover")
    assert payload["png_path"] == "cover_art.png"
    assert payload["svg_path"] == "cover_art.svg"
    assert (payload["width_px"], payload["height_px"]) == SIZE
    assert payload["nonwhite_fraction"] >= cover_canvas.MIN_INK_FRACTION
    assert payload["nonwhite_fraction"] > 0.0
    assert payload["color_variance"] > 0.0
    assert payload["png_bytes"] == png_path.stat().st_size
    assert payload["svg_bytes"] == svg_path.stat().st_size
    assert manifest.png_bytes == payload["png_bytes"]

    # The SVG is real XML and the PNG is a real raster of the declared size.
    element_tree.fromstring(svg_path.read_text(encoding="utf-8"))
    raster = mpimg.imread(str(png_path))
    assert raster.shape == (SIZE[1], SIZE[0], 4)


@pytest.mark.parametrize(("floor", "size"), [(45.0, SIZE), (9.0, (400, 533))])
def test_typography_floor_refuses_before_writing_anything(tmp_path: Path, floor: float, size: tuple[int, int]) -> None:
    out_dir = tmp_path / "refused"
    with pytest.raises(ValueError, match="floor"):
        render_cover(_spec(size=size, typography_floor_pt=floor), out_dir)
    assert not out_dir.exists()


def test_blank_raster_is_refused_by_the_declared_ink_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The same spec renders fine at the declared threshold, then is refused when
    # the threshold itself is raised past any reachable nonwhite fraction: the
    # gate fires on the declared floor, not on the spec.
    spec = _spec()
    warm = render_cover(spec, tmp_path / "warm")
    assert warm.nonwhite_fraction > cover_canvas.MIN_INK_FRACTION
    monkeypatch.setattr(cover_canvas, "MIN_INK_FRACTION", 1.5)
    with pytest.raises(ValueError, match="blank"):
        render_cover(spec, tmp_path / "cold")
    assert not (tmp_path / "cold").exists()


def test_palette_derivation_is_deterministic_and_total() -> None:
    first = CoverPalette("#1B2A4A", "#D9A441")
    second = CoverPalette("#1B2A4A", "#D9A441")
    assert first.members == second.members
    assert len(first.members) == 5
    assert first.members[0] == "#1B2A4A"  # inputs pass through verbatim
    assert first.members[1] == "#D9A441"
    for member in first.members[2:]:
        assert member.startswith("#") and len(member) == 7
        assert member == member.lower()
        int(member[1:], 16)  # valid hex
    # Derived variants are real transforms of their inputs, not copies.
    assert first.deep != first.base
    assert first.light != first.base
    assert first.highlight != first.accent
    # A different input derives a different family.
    assert CoverPalette("#1B2A4B", "#D9A441").members != first.members


@pytest.mark.parametrize("bad", ["indigo", "#12345", "#1234567", ""])
def test_palette_refuses_non_hex_inputs(bad: str) -> None:
    with pytest.raises(ValueError, match="hex"):
        CoverPalette(bad, "#D9A441")
    with pytest.raises(ValueError, match="hex"):
        CoverPalette("#1B2A4A", bad)


def test_stem_selects_every_artifact_name(tmp_path: Path) -> None:
    manifest = render_cover(_spec(motif="grid"), tmp_path, stem="graphical_abstract")
    assert (tmp_path / "graphical_abstract.png").is_file()
    assert (tmp_path / "graphical_abstract.svg").is_file()
    assert (tmp_path / "graphical_abstract_manifest.json").is_file()
    assert manifest.png_path == "graphical_abstract.png"
    payload = json.loads((tmp_path / "graphical_abstract_manifest.json").read_text(encoding="utf-8"))
    assert payload["schema"] == SCHEMA


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"motif": "spiral"}, "motif"),
        ({"title": "  "}, "title"),
        ({"subtitle": ""}, "subtitle"),
        ({"caption": ""}, "caption"),
        ({"size": (0, 1280)}, "size"),
        ({"typography_floor_pt": -1.0}, "floor"),
    ],
)
def test_invalid_specs_are_refused_without_rendering(
    tmp_path: Path, overrides: dict[str, object], message: str
) -> None:
    out_dir = tmp_path / "refused"
    with pytest.raises(ValueError, match=message):
        render_cover(_spec(**overrides), out_dir)
    assert not out_dir.exists()


def test_unsafe_stem_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="stem"):
        render_cover(_spec(), tmp_path, stem="../escape")
    assert not (tmp_path / "escape").exists()
