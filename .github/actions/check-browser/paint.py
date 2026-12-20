"""Exercise actual Pandoc, Chrome, HarfBuzz, and a signed paint mutation on a hosted runner."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import pytest

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.rendering._web_font_assets import FONT_BODIES
from infrastructure.reporting import native_format_browser_driver as driver
from infrastructure.reporting import native_format_html_style_calibration as styles
from infrastructure.reporting.native_format_browser_oracles import OBSERVER_SCRIPT
from infrastructure.reporting.native_format_html_browser_extensions import extend_browser_observer_script
from infrastructure.reporting.native_format_html_font_provider import select_html_font_provider
from infrastructure.reporting.native_format_html_font_witness import derive_probed_font_contours
from infrastructure.reporting.native_format_html_glyph_contours import compile_source_character_runs
from infrastructure.reporting.native_format_html_glyph_reference import (
    GLYPH_REFERENCE_SCRIPT,
    build_source_glyph_scene,
    inspect_source_glyph_ink,
    platform_font_request,
)
from infrastructure.reporting.native_format_html_source_styles import compile_source_html_styles


@pytest.mark.timeout(180, method="thread")
def test_signed_native_paint(tmp_path: Path) -> None:
    deadline = time.monotonic() + 168
    pandoc = shutil.which("pandoc")
    assert pandoc
    chrome = Path(os.environ["CHROME_EXECUTABLE_PATH"])
    source = tmp_path / "score.md"
    source.write_text("Score **−2** for AV and office.\n", encoding="utf-8")

    def convert(*args: str) -> bytes:
        process = run_bounded_subprocess([pandoc, *args], cwd=tmp_path, env=build_bounded_env(), timeout=20)
        assert not process.custody_refused and not process.timed_out
        assert process.returncode == process.original_returncode == 0
        return process.stdout.encode()

    def capture(name: str, page: bytes, observer: str):
        folder = tmp_path / name
        folder.mkdir()
        html = folder / "index.html"
        html.write_bytes(page)
        output = tmp_path / f"{name}.json"
        script = tmp_path / f"{name}.js"
        script.write_text(observer, encoding="utf-8")
        result = driver.observe(
            chrome,
            html,
            tmp_path / f"profile-{name}",
            390,
            output,
            deadline=deadline,
            observer_script=script,
            asset_root=folder,
            platform_font_observer=Path(driver.__file__).with_name("native_format_html_platform_font_dom.py"),
        )
        print(name, result["dom"]["paint_runtime"])
        return result["dom"], output.with_suffix(".png").read_bytes()

    profile = compile_source_html_styles(
        Path("infrastructure/rendering/ide_style.css").read_bytes(),
        Path("projects/templates/template_template/manuscript/config.yaml").read_bytes(),
    )
    profile.pop("digest")
    profile["physical_font_assets"] = [
        {"postscript_name": name, **{k: face[k] for k in ("family", "weight", "style", "sha256", "bytes")}}
        for name, face in FONT_BODIES.items()
    ]
    profile["font_provider"] = "source-web-font-assets-v1"
    profile["digest"] = canonical_digest(profile)
    original = convert(str(source), "--from=markdown", "--to=json")
    contract = {"characters": compile_source_character_runs(original, source_styles=profile)}
    contract["digest"] = canonical_digest(contract)
    calibration = tmp_path / "style.md"
    calibration.write_bytes(styles.source_style_markup(contract, deadline=deadline))
    page = styles._page(contract, convert(*styles._args(calibration)), deadline=deadline)
    calibration_dom, _ = capture("calibration", page, styles.CALIBRATION_SCRIPT)
    checked = styles.apply_source_style_calibration(contract, calibration_dom, deadline=deadline)
    characters = checked["characters"]
    template = convert(str(source), "--standalone", "--to=html5", "--metadata=pagetitle:Score")
    observer = (
        extend_browser_observer_script(OBSERVER_SCRIPT).removeprefix("\n<script>\n").removesuffix("\n</script>\n")
    )
    dom, pixels = capture("candidate", styles._page(contract, template, deadline=deadline), observer)
    request = platform_font_request(characters, dom, deadline=deadline)
    print("request", len(request["fonts"]), request["findings"][:3], request["blockers"][:3])
    provider = select_html_font_provider(request, deadline=deadline)
    assert provider is not None
    native = provider.probe(request, deadline=deadline)
    witness = derive_probed_font_contours(request, native, deadline=deadline)
    contours = witness["contours"]
    scene, page = build_source_glyph_scene(characters, dom, contours, deadline=deadline)
    assert any(row["shaped_run"]["text"] == "AV " for row in scene["glyphs"])
    reference, expected = capture("reference", page, GLYPH_REFERENCE_SCRIPT)
    for glyph, row in zip(scene["glyphs"], reference["text"], strict=True):
        shape = glyph["shaped_run"]
        advance = sum(g["x_advance_units"] for g in shape["glyphs"]) * glyph["font_px"] / shape["units_per_em"]
        print(row["text"], len(shape["glyphs"]), row["platform_fonts"], advance, row["box"], glyph["box"])
    print("witness", witness["blockers"][:3], scene["blockers"][:3])
    ink = inspect_source_glyph_ink(scene, contours, reference, expected, pixels, deadline=deadline)
    print("ink", ink["status"], ink["findings"][:4], ink["blockers"][:3])
    source.write_text("Score **+2** for AV and office.\n", encoding="utf-8")
    changed = convert(str(source), "--standalone", "--to=html5", "--metadata=pagetitle:Score")
    _, altered = capture("altered", styles._page(contract, changed, deadline=deadline), observer)
    negative = inspect_source_glyph_ink(scene, contours, reference, expected, altered, deadline=deadline)
    assert any(row["code"] == "html.glyph.source-contextual-ink" for row in negative["findings"])
    assert not request["findings"] and not request["blockers"] and not witness["blockers"]
    assert ink["status"] == "pass", ink["findings"][:3]
    assert "unavailable" not in dom["paint_runtime"]
