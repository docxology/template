"""Exercise the real Pandoc, CSS, large science assets and independent Chromium repaint."""

from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import hashlib
import time
import os
import shutil
import subprocess

from PIL import Image
import pytest

from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, portable_mermaid_figure_markdown
from infrastructure.rendering._web_postprocess import add_full_resolution_figure_links
from infrastructure.reporting import native_format_browser_driver as driver
from infrastructure.reporting.native_format_browser_figures import _decoded_pixels, inspect_browser_figures
from infrastructure.reporting.native_format_browser_oracles import OBSERVER_SCRIPT
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_html_browser_extensions import extend_browser_observer_script
from infrastructure.reporting.native_format_html_glyph_reference import GLYPH_REFERENCE_SCRIPT
from infrastructure.reporting.native_format_html_image_alt import compile_original_image_alt, inspect_original_image_alt
from infrastructure.reporting.native_format_html_image_layout import natural_aspect
from infrastructure.reporting.native_format_html_image_order import ordered_browser_images
from infrastructure.reporting.native_format_html_responsive import (
    _source_image_paint_bounds,
    compare_paint,
    reference_image,
)
from infrastructure.reporting.native_format_semantic_source import semantic_lua_filters
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _documents(tmp_path):
    base = tmp_path / "output/readiness"
    web = base / "web"
    web.mkdir(parents=True)
    templates = Path("projects/templates")
    diagram = "mermaid_inline/web/inline_mermaid_0003_80a863d1871e.png"
    for scope, file in [
        ("advanced_literature_review", "topic_term_bars.png"),
        ("template", "module_inventory.png"),
        ("textbook", "gallery/gallery_bar.png"),
        ("search_project", diagram),
    ]:
        target = base / "figures" / file
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(templates / ("template_" + scope) / "output/figures" / file, target)
    source = (base / "figures" / diagram).with_suffix(".mmd").name
    literal = (templates / "template_search_project/output/figures/mermaid_inline/web" / source).read_text()
    block = _MERMAID_BLOCK_RE.fullmatch(
        "```mermaid\n" + literal + "\n```\n<!-- alt: Search steps -->\n*Visible caption*"
    )
    assert block
    markdown = (
        "![Terms](../figures/topic_term_bars.png){width=90%}\n\n"
        "![Gallery](../figures/gallery/gallery_bar.png){width=48%}\n\n"
        "![Narrow](../figures/gallery/gallery_bar.png){width=60%}\n\n"
        '![Modules](../figures/module_inventory.png){height="210mm" style="height: auto !important;"}\n\n'
        + portable_mermaid_figure_markdown(block, diagram.removeprefix("mermaid_inline/"))
    ).encode()
    pandoc = shutil.which("pandoc")
    assert pandoc

    def render(kind, *args):
        return subprocess.run(
            [pandoc, "-f", "markdown", "-t", kind, *args], input=markdown, check=True, capture_output=True, timeout=35
        ).stdout

    options = [f"--lua-filter={f}" for f in semantic_lua_filters(has_crossref=False)]
    original = render("json")
    projection = render("json", *options)
    alternatives = compile_original_image_alt(original, projection)
    assert not alternatives["findings"] and not alternatives["blockers"]
    for changed in (
        projection.replace(b'"48%"', b'"47%"', 1),
        projection.replace(b'"Visible"', b'"Different"', 1),
        projection.replace(b'"Search"', b'"Hidden"', 1),
    ):
        assert compile_original_image_alt(original, changed)["findings"]
    assert alternatives["images"][-1]["expected_alt"] == "Search steps"
    assert alternatives["images"][-1]["mermaid_caption"][0]["c"] == "Visible"
    from infrastructure.reporting.native_format_html_figure_controls import full_size_control
    from infrastructure.reporting.native_format_html_image_alt import web_mermaid_captions

    (caption,) = web_mermaid_captions(projection).values()
    image = [None, [{"t": "Str", "c": "Search steps"}], ["../figures/" + diagram, ""]]
    link = full_size_control(image, None, caption=caption)
    assert link["name"] == "Open full-size figure, Visible caption"
    assert full_size_control(image, None)["name"] != link["name"]
    contract = semantic_content_contract_from_ast("web:figures", (("figures.md", markdown),), projection)
    page = web / "index.html"
    css = Path("infrastructure/rendering/ide_style.css").read_bytes()
    doc = render("html5", "--standalone", "--metadata=title:Figures", *options)
    assert doc.count(b"</head>") == 1 and b"background-color: #fdfdfd" in doc
    page.write_bytes(doc.replace(b"</head>", b"<style>" + css + b"</style></head>"))
    add_full_resolution_figure_links(page)
    assert b'aria-label="Open full-size figure, Visible caption"' in page.read_bytes()
    return page, contract, alternatives, css


def test_large_png_last_pixel_and_source_declarations(tmp_path: Path) -> None:
    page, contract, alternatives, _ = _documents(tmp_path)
    assert len(contract.browser_images()) == len(alternatives["images"]) == 5
    with Image.open(page.parent / alternatives["images"][0]["native_target"]) as original:
        assert original.width * original.height > 4_000_000
        rgba = original.convert("RGBA")
        before, after, _, same = _decoded_pixels(rgba, original)
        assert same and before == after == hashlib.sha256(rgba.tobytes()).hexdigest()
        final = rgba.width - 1, rgba.height - 1
        changed = rgba.copy()
        changed.putpixel(final, (100, 10, 100, 33))
        assert not _decoded_pixels(rgba, changed)[-1]


def test_module_inventory_constrained_auto_height() -> None:
    path = Path("projects/templates/template_template/output/figures/module_inventory.png")
    with Image.open(path) as source:
        assert source.size == (2800, 4464)
        # Chromium at the 1280px viewport lays this out from a 1080px cap,
        # then rounds back from the constrained height to a fractional width.
        width, height = 1079.984375, 1721.828125
        assert natural_aspect(width, height, *source.size, auto_limit=1080)
        assert natural_aspect(1080, height, *source.size, auto_limit=1080)
        assert not natural_aspect(width, height, *source.size, auto_limit=None)
        assert not natural_aspect(width, height, *source.size, auto_limit=1079)
        assert not natural_aspect(width - 1 / 64, height, *source.size, auto_limit=1080)
        assert not natural_aspect(width, height + 1 / 64, *source.size, auto_limit=1080)


class _ImageTags(HTMLParser):
    def __init__(self, page: str):
        super().__init__()
        self.tags = []
        self.images = []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.tags.append(self.get_starttag_text())
            fields = dict(attrs)
            self.images.append({"src": fields["src"], "alt": fields.get("alt"), "alt_present": "alt" in fields})


def test_ordered_images_including_unwrapped_mermaid_and_repeated_gallery(tmp_path: Path) -> None:
    page, contract, alternatives, _ = _documents(tmp_path)
    markup = page.read_text()
    actual = _ImageTags(markup)
    assert inspect_original_image_alt(alternatives, {"images": actual.images})["status"] == "pass"
    terms, gallery, narrow, modules, diagram = actual.tags
    assert actual.images[1]["src"] == actual.images[2]["src"] and gallery != narrow
    for changed in (
        markup.replace("</body>", diagram + "</body>"),
        markup.replace(diagram, ""),
        markup.replace(terms, modules),
        markup.replace(terms, "SWAP").replace(modules, terms).replace("SWAP", modules),
        markup.replace(gallery, "SWAP").replace(narrow, gallery).replace("SWAP", narrow),
    ):
        images = _ImageTags(changed).images
        assert inspect_original_image_alt(alternatives, {"images": images})["status"] == "fail"
        findings = []
        ordered_browser_images(contract, images, findings)
        assert findings
    # A page with no source images must still reject its first unclaimed copy.
    pandoc = shutil.which("pandoc")
    assert pandoc
    empty = subprocess.run(
        [pandoc, "-f", "markdown", "-t", "json"], input=b"Text", capture_output=True, check=True, timeout=35
    ).stdout
    plain = semantic_content_contract_from_ast("web:plain", (("plain.md", b"Text"),), empty)
    extra = {"images": _ImageTags(diagram).images}
    assert inspect_original_image_alt(compile_original_image_alt(empty, empty), extra)["status"] == "fail"
    result = inspect_browser_figures(extra, b"", plain, None, SnapshotReader(tmp_path))
    assert [row["code"] for row in result["findings"]] == ["html.figure.source-count"]


def _capture(page, observer, viewport, deadline, profile):
    script = profile.with_suffix(".js")
    script.write_text(observer, encoding="utf-8")
    output = profile.with_suffix(".json")
    capture = driver.observe(
        Path(os.environ["CHROME_EXECUTABLE_PATH"]),
        page,
        profile,
        viewport,
        output,
        deadline=deadline,
        observer_script=script,
        asset_root=page.parent.parent,
    )
    return capture["dom"], output.with_suffix(".png").read_bytes()


@pytest.mark.timeout(180, method="thread")
@pytest.mark.parametrize("viewport", [390, 1280])
def test_declared_and_contained_image_paint(tmp_path: Path, viewport: int) -> None:
    deadline = time.monotonic() + 170
    page, contract, alternatives, css = _documents(tmp_path)
    # Match the production reference layer using the exact stylesheet embedded above.
    image_paint_css = _source_image_paint_bounds(css.decode("utf-8"))
    reader = SnapshotReader(tmp_path)
    artifact = reader.read(page.relative_to(tmp_path).as_posix())
    observer = (
        extend_browser_observer_script(OBSERVER_SCRIPT).removeprefix("\n<script>\n").removesuffix("\n</script>\n")
    )
    dom, pixels = _capture(page, observer, viewport, deadline, tmp_path / "candidate")
    assert inspect_original_image_alt(alternatives, dom)["status"] == "pass"
    tags, placements = [], {}
    for index, (row, native) in enumerate(zip(alternatives["images"], dom["images"], strict=True)):
        asset = reader.read((page.parent / native["src"]).resolve().relative_to(tmp_path).as_posix())

        def repaint(image, web=True, row=row, index=index, asset=asset):
            return reference_image(
                row,
                image,
                index,
                asset,
                "#f8f8f8",
                viewport,
                web_comparison=web,
                image_paint_css=image_paint_css,
                dom=dom,
                candidate_pixels=pixels,
            )

        figure = repaint(native)
        assert figure, (native["src"], native["box"], native["layout"])
        tag, placements[index] = figure
        tags.append(tag)
        assert repaint({**native, "layout": {**native["layout"], "style": "width:87.0%"}}) is None
        assert repaint({**native, "width": native["width"] + 1}) is None
        x, y, width, height = native["box"]
        for bad in ([x + 1, y, width, height], [x, y, width + 1, height], [x, y, width, height + 1]):
            assert repaint({**native, "box": bad}) is None
        if row.get("mermaid_caption"):
            assert repaint(native, False) is None
            assert repaint({**native, "layout": {**native["layout"], "object_position": "0% 0%"}}) is None
            assert placements[index]["layout"]["content_box"][2] < width
            assert native["alt"] == "Search steps"

    reference = page.with_name("reference.html")
    reference.write_bytes(
        f'<!doctype html><body style="margin:0;background:#f8f8f8;height:{dom["height"]}px">'.encode()
        + b"".join(tags)
        + b"</body>"
    )
    reference_dom, source = _capture(reference, GLYPH_REFERENCE_SCRIPT, viewport, deadline, tmp_path / "reference")
    calibrated = compare_paint(placements, reference_dom, source, pixels, deadline=deadline)
    figures = inspect_browser_figures(
        dom, pixels, contract, artifact, reader, fidelity={"resampling": {"figures": list(calibrated.values())}}
    )
    assert not figures["findings"] and not figures["blockers"], (figures["findings"], figures["blockers"])
    assert len(figures["figures"]) == len(placements) == 5
    extra = {**dom, "images": [*dom["images"], dom["images"][-1]]}
    assert inspect_original_image_alt(alternatives, extra)["status"] == "fail"
    findings = []
    ordered_browser_images(contract, extra["images"], findings)
    assert any(row["code"] == "html.figure.source-count" for row in findings)
    with Image.open(BytesIO(pixels)) as altered:
        x, y, *_ = calibrated[4]["kernel"]["box_px"]
        altered.putpixel((x + 3, y + 3), (200, 0, 100))
        changed = BytesIO()
        altered.save(changed, "PNG")
    damaged = compare_paint(placements, reference_dom, source, changed.getvalue(), deadline=deadline)
    assert damaged[4]["kernel"]["pixels_over_error_2"] == 1
