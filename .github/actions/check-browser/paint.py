"""Exercise actual Pandoc, Chrome, HarfBuzz, and a signed paint mutation on a hosted runner."""

from __future__ import annotations

import importlib.util
import json
import os
import py_compile
import shutil
import time
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.rendering._web_assets import MATHJAX_URL, harden_mathjax_script, local_mathjax_urls
from infrastructure.rendering._web_font_assets import FONT_BODIES
from infrastructure.rendering._web_postprocess import add_full_resolution_figure_links, enhance_accessibility
from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast
from infrastructure.reporting import native_format_browser_driver as driver
from infrastructure.reporting import native_format_html_style_calibration as styles
from infrastructure.reporting.native_format_browser_oracles import OBSERVER_SCRIPT, inspect_browser_dom
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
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
from infrastructure.reporting.native_format_html_shaped_scene import _advance_matches
from infrastructure.reporting.native_format_html_source_styles import compile_source_html_styles
from infrastructure.reporting.native_format_html_text_edition import resolve_text_edition
from infrastructure.reporting.native_format_html_math_paint import stage_equation_assets
from infrastructure.reporting.native_format_html_reference_lines import line_markup, observed_segments
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


@pytest.mark.parametrize("section", [None, 0])
def test_decorative_reuse_has_no_caption_control(tmp_path: Path, section: int | None) -> None:
    from infrastructure.rendering._web_source_context import source_context_tokens
    from infrastructure.reporting.native_html_registry import held_registry

    scope = "templates/template_active_inference"
    registry = tmp_path / "projects" / scope / "output/figures/figure_registry.json"
    registry.parent.mkdir(parents=True)
    registry.write_text('[{"label":"fig:sample","filename":"sample.png","alt_text":"Scored sample"}]')
    bodies = (b"![](../figures/sample.png){width=90%}",)
    start, end = source_context_tokens(bodies)[0]
    image = {"t": "Image", "c": [["", [], [["width", "90%"]]], [], ["../figures/sample.png", ""]]}
    nodes = [
        {"t": "RawBlock", "c": ["html", f"<!--{start}-->"]},
        {"t": "Para", "c": [image]},
        {"t": "RawBlock", "c": ["html", f"<!--{end}-->"]},
    ]
    raw = json.dumps({"pandoc-api-version": [1, 23, 1], "blocks": nodes, "meta": {}}).encode()
    page = project_source_context_ast(raw, bodies, section)
    edition = resolve_text_edition(raw, bodies, section, page)
    record = held_registry(SnapshotReader(tmp_path), scope)
    runs = compile_source_character_runs(page, edition=edition, html_registry=record)
    assert not runs["figure_controls"] and not runs["runs"] and not runs["blockers"]
    assert compile_source_character_runs(page, edition=edition)["blockers"]


def test_viewports_use_source_even_when_a_bytecode_cache_exists(tmp_path: Path) -> None:
    observer = tmp_path / "observer.py"
    observer.write_bytes(b"value = 1\n")
    cache = Path(importlib.util.cache_from_source(str(observer)))
    py_compile.compile(str(observer), doraise=True)
    previous = cache.read_bytes()
    stamp = observer.stat().st_mtime_ns
    observer.write_bytes(b"value = 2\n")
    os.utime(observer, ns=(stamp, stamp))
    source = observer.read_bytes()
    first = driver._source_module(observer, source)
    second = driver._source_module(observer, source)
    assert first is not second and first["value"] == second["value"] == 2
    assert cache.read_bytes() == previous


def test_contiguous_ranges_keep_source_words_and_utf16_offsets() -> None:
    import html
    import json

    words = [
        {
            "source_id": name,
            "character": text,
            "reference_line": 0,
            "reference_css": "font-family:Example",
            "box": [0, 4, 12, 18],
            "shaped_run": {"glyphs": [1] * len(text), "trailing_context": space},
        }
        for name, text, space in (("one", "𝑥 ", " "), ("two", "<2", ""))
    ]
    markup = line_markup(words)
    assert "<span>𝑥 &lt;2</span><i></i></span>" in markup
    assert json.loads(html.unescape(markup.split('data-source-line="')[1].split('"')[0])) == [
        ["one", 3, " "],
        ["two", 2, ""],
    ]
    line = {"text": "𝑥 <2", "segments": [{"text": "𝑥 "}, {"text": "<2"}]}
    assert [row[3] for row in observed_segments(words, [line])] == [4, 4]
    for broken in ([], [{**line, "text": "𝑥 >2"}], [{**line, "segments": []}], [line, line]):
        with pytest.raises(ValueError):
            list(observed_segments(words, broken))


def test_range_endpoint_quantization() -> None:
    # The E in the gallery shapes to 8.79609375 px, measured by
    # Chrome at 564/64 on both the original and the independent page.
    assert _advance_matches(8.8125, 8.79609375, 1)
    assert not _advance_matches(8.8125 + 1 / 64, 8.79609375, 1)
    assert not _advance_matches(-8.8125, 8.79609375, 1)
    assert not _advance_matches(1 / 64, 0, 0)
    assert not _advance_matches(20 + 4 / 64, 20, 3)


def _show_difference(expected: bytes, observed: bytes, box: list[float]) -> None:
    x, y, width, height = box
    with Image.open(BytesIO(expected)) as reference, Image.open(BytesIO(observed)) as candidate:
        left, top = max(int(x) - 2, 0), max(int(y) - 2, 0)
        right, bottom = min(int(x + width) + 3, reference.width), min(int(y + height) + 3, reference.height)
        seen = 0
        for j in range(top, bottom):
            for i in range(left, right):
                a, b = reference.getpixel((i, j)), candidate.getpixel((i, j))
                assert isinstance(a, tuple) and isinstance(b, tuple)
                if any(abs(u - v) > 2 for u, v in zip(a[:3], b[:3], strict=True)):
                    print("RGB mismatch", i, j, a, b)
                    seen += 1
                    if seen == 3:
                        return


@pytest.mark.timeout(180, method="thread")
@pytest.mark.parametrize("subject", ["words", "equations", "illustrated", "gallery"])
def test_signed_native_paint(tmp_path: Path, subject: str) -> None:
    equation = subject == "equations"
    illustrated = subject == "illustrated"
    gallery = subject == "gallery"
    deadline = time.monotonic() + 168
    pandoc = shutil.which("pandoc")
    assert pandoc
    chrome = Path(os.environ["CHROME_EXECUTABLE_PATH"])
    source = tmp_path / "score.md"
    text = "Score **−2** for AV and office.\n" + ("\nResult $x=-2$.\n\n$$y=3^2$$\n" if equation else "")
    if illustrated:
        text += "\n> A short quotation.\n\n~~~python\ndef score():\n    return 2  # original value\n~~~\n"
        text += "\n![Score chart.](plot.png)\n"
    if gallery:
        text += "\n# Glossary {#entries}\n\n~~Removed~~ H~2~O, E = mc^2^ and a note[^one].\n"
        text += "\n[^one]: Signed offset −2.\n\n- [x] Prepare\n- [ ] Review\n"
        text += "\nParameter\n:   Check the [**glossary**](#entries) and `value = -2`.\n"
        text += "\n+----------------+----------------+\n| A              | B              |\n"
        text += "+================+================+\n| a              | b              |\n"
        text += "+----------------+----------------+\n"
    source.write_text(text, encoding="utf-8")
    root = Path.cwd().resolve()
    reader = SnapshotReader(root)
    base = root / "output/readiness/testing" / subject
    base.mkdir(parents=True, exist_ok=False)

    def convert(*args: str) -> bytes:
        process = run_bounded_subprocess([pandoc, *args], cwd=tmp_path, env=build_bounded_env(), timeout=20)
        assert not process.custody_refused and not process.timed_out
        assert process.returncode == process.original_returncode == 0
        return process.stdout.encode()

    def capture(name: str, page: bytes, observer: str):
        folder = base / name
        folder.mkdir()
        html = folder / "index.html"
        html.write_bytes(page)
        if name in {"candidate", "altered", "retargeted", "restyled", "blocked"}:
            enhance_accessibility(html)
            if name == "restyled" and gallery:
                markup = html.read_bytes()
                assert markup.count(b'class="footnote-back"') == 1
                html.write_bytes(markup.replace(b'class="footnote-back"', b'class="footnote-back" inert'))
            if illustrated:
                Image.new("RGB", (175, 44), "steelblue").save(folder / "plot.png")
                add_full_resolution_figure_links(html)
                if name == "retargeted":
                    body = html.read_bytes()
                    assert body.count(b'href="plot.png"') == 1
                    html.write_bytes(body.replace(b'href="plot.png"', b'href="wrong.png"'))
        if equation and name != "calibration":
            if name != "reference":
                harden_mathjax_script(html)
                html.write_text(local_mathjax_urls(html.read_text(encoding="utf-8")), encoding="utf-8")
            assert stage_equation_assets(html.read_bytes(), reader, folder, deadline=deadline)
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
    bodies = (source.read_bytes(),)
    context = tmp_path / "context.md"
    context.write_text(compose_web_source_context(bodies), encoding="utf-8")
    raw = convert(str(context), "--from=markdown", "--to=json")
    original = project_source_context_ast(raw, bodies)
    edition = resolve_text_edition(raw, bodies, None, original)
    contract = {"characters": compile_source_character_runs(original, source_styles=profile, edition=edition)}
    contract["digest"] = canonical_digest(contract)
    calibration = tmp_path / "style.md"
    calibration.write_bytes(styles.source_style_markup(contract, deadline=deadline))
    page = styles._page(contract, convert(*styles._args(calibration)), deadline=deadline)
    calibration_dom, _ = capture("calibration", page, styles.CALIBRATION_SCRIPT)
    checked = styles.apply_source_style_calibration(contract, calibration_dom, deadline=deadline)
    characters = checked["characters"]
    writer = ("--standalone", "--to=html5", "--metadata=pagetitle:Score") + (
        (f"--mathjax={MATHJAX_URL}",) if equation else ()
    )
    if gallery:
        writer += ("--toc", "--number-sections")
    template = convert(str(source), *writer)
    observer = (
        extend_browser_observer_script(OBSERVER_SCRIPT).removeprefix("\n<script>\n").removesuffix("\n</script>\n")
    )
    dom, pixels = capture("candidate", styles._page(contract, template, deadline=deadline), observer)
    if illustrated:
        assert len(characters["figure_controls"]) == dom["figure_control_count"] == 1
        retargeted, _ = capture("retargeted", styles._page(contract, template, deadline=deadline), observer)
        with pytest.raises(ValueError, match="full-size figure controls"):
            platform_font_request(characters, retargeted, deadline=deadline)
    if gallery:
        semantic = semantic_content_contract_from_ast("manuscript:html", (("score.md", bodies[0]),), original)
        inspected = inspect_browser_dom(dom, semantic)
        assert inspected["status"] == "pass", inspected["findings"][:3]
        (marker,) = dom["footnote_refs"][0]["text_indices"]
        assert dom["text"][marker]["footnote_ref"] and marker in inspected["source_text_indices"]
        restyled = template.replace(b"<sub>", b"<sup>").replace(b"</sub>", b"</sup>")
        restyled = restyled.replace(b'href="#fn1"', b'href="#fn9"')
        invalid, _ = capture("restyled", styles._page(contract, restyled, deadline=deadline), observer)
        codes = {row["code"] for row in inspect_browser_dom(invalid, semantic)["findings"]}
        assert {"html.footnote.target", "html.footnote.backlink"} <= codes
        bad = platform_font_request(characters, invalid, deadline=deadline)
        assert any(row["code"] == "html.glyph.source-authored-style" for row in bad["findings"])
        blocked = template.replace(b"<label>", b'<label style="pointer-events:none">', 1)
        inert, _ = capture("blocked", styles._page(contract, blocked, deadline=deadline), observer)
        assert [task["complete"] for task in inert["task_controls"]] == [False, True]
        with pytest.raises(ValueError, match="task control"):
            platform_font_request(characters, inert, deadline=deadline)
    request = platform_font_request(characters, dom, deadline=deadline)
    print("request", len(request["fonts"]), request["findings"][:3], request["blockers"][:3])
    provider = select_html_font_provider(request, deadline=deadline)
    assert provider is not None
    native = provider.probe(request, deadline=deadline)
    witness = derive_probed_font_contours(request, native, deadline=deadline)
    contours = witness["contours"]
    scene, page = build_source_glyph_scene(characters, dom, contours, deadline=deadline)
    assert any(row["shaped_run"]["text"] == "AV " for row in scene["glyphs"])
    if equation:
        assert len(scene["equations"]) == 2, scene["blockers"]
    reference, expected = capture("reference", page, GLYPH_REFERENCE_SCRIPT)
    assert len(reference["text"]) < len(scene["glyphs"])
    for glyph, row, fonts, count in observed_segments(scene["glyphs"], reference["text"]):
        shape = glyph["shaped_run"]
        advance = sum(g["x_advance_units"] for g in shape["glyphs"]) * glyph["font_px"] / shape["units_per_em"]
        print(row["text"], len(shape["glyphs"]), fonts, count, advance, row["box"], glyph["box"])
    print("witness", witness["blockers"][:3], scene["blockers"][:3])
    ink = inspect_source_glyph_ink(scene, contours, reference, expected, pixels, deadline=deadline)
    line = next(row for row in reference["text"] if len(row["segments"]) > 1)
    line["platform_fonts"][0]["glyphCount"] += 1
    rejected = inspect_source_glyph_ink(scene, contours, reference, expected, pixels, deadline=deadline)
    assert any(row["code"] == "html.glyph.source-contextual-face" for row in rejected["findings"])
    line["platform_fonts"][0]["glyphCount"] -= 1
    print("ink", ink["status"], ink["findings"][:12], ink["blockers"][:3])
    for failure in ink["findings"][:6]:
        for sample in ink["glyphs"]:
            if sample["source_id"] == failure.get("source_id"):
                print("delta", sample["source_id"], sample["pixels_over_error_2"], sample["pixels_compared"])
                glyph = next(g for g in scene["glyphs"] if g["source_id"] == sample["source_id"])
                _show_difference(expected, pixels, glyph["box"])
                break
    source.write_text(text.replace("−2", "+2").replace("x=-2", "x=+2").replace("[x]", "[ ]"), encoding="utf-8")
    changed = convert(str(source), *writer)
    altered_dom, altered = capture("altered", styles._page(contract, changed, deadline=deadline), observer)
    negative = inspect_source_glyph_ink(scene, contours, reference, expected, altered, deadline=deadline)
    assert any(row["code"] == "html.glyph.source-contextual-ink" for row in negative["findings"])
    if gallery:
        assert [task["checked"] for task in scene["tasks"]] == [True, False]
        # Keep the surrounding ink check independent of any glyph changes.
        # A body-colored gutter through either heading must still be caught.
        header = next(g for g in scene["glyphs"] if g["character"] == "A")
        x, y, _, height = header["box"]
        with Image.open(BytesIO(pixels)) as source_pixels:
            altered_header = source_pixels.convert("RGB")
        altered_header.paste("#f8f8f8", (int(x) - 2, int(y), int(x), int(y + height)))
        gutter = BytesIO()
        altered_header.save(gutter, "PNG")
        gap = inspect_source_glyph_ink(scene, contours, reference, expected, gutter.getvalue(), deadline=deadline)
        assert any(
            row["code"] == "html.glyph.source-contextual-ink" and row["source_id"] == header["source_id"]
            for row in gap["findings"]
        )
        with pytest.raises(ValueError, match="task control"):
            platform_font_request(characters, altered_dom, deadline=deadline)
        assert any(row["code"] == "html.task.source-ink" for row in negative["findings"])
    if equation:
        assert len(ink["equations"]) == 2
        assert any(row["code"] == "html.math.source-ink" for row in negative["findings"])
    assert reader.unchanged()
    assert not request["findings"] and not request["blockers"] and not witness["blockers"]
    assert ink["status"] == "pass", ink["findings"][:3]
    assert "unavailable" not in dom["paint_runtime"]
