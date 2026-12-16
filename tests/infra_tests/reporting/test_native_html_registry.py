"""Real registry and writer inputs, semantic replay, and native image pixels."""

from __future__ import annotations

import base64
import json
from io import BytesIO
from pathlib import Path

import pytest

from infrastructure.rendering._web_postprocess import replace_figure_alts
from infrastructure.reporting.native_format_browser_figures import inspect_browser_figures
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_html_image_alt import compile_original_image_alt, inspect_original_image_alt
from infrastructure.reporting.native_format_semantic_original import inspect_original_source
from infrastructure.reporting.native_html_registry import held_registry, registered_images
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

SCOPE = "templates/template_registered_report"
OUTPUT = f"projects/{SCOPE}/output"
TARGET = "figures/plots/series.png"
DEPLOYED = "../" + TARGET
ALT = "The measured signal rises by four units."
LABEL = "fig:series"
ROW = {"label": LABEL, "filename": "plots/series.png", "metadata": {"alt_text": ALT}}


def _registry(root: Path, payload: object) -> Path:
    path = root / OUTPUT / "figures/figure_registry.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))
    return path


def _ast(*, target: str = TARGET, label: str = LABEL, number: str = "", caption: str = "Signal") -> bytes:
    text = [{"t": "Str", "c": caption}, {"t": "Space"}, {"t": "Code", "c": [["", [], []], "series(t)"]}]
    if number:
        text[:0] = [{"t": "Str", "c": "Figure"}, {"t": "Space"}, {"t": "Str", "c": number}, {"t": "Space"}]
    image = {"t": "Image", "c": [["", [], []], text, [target, ""]]}
    figure = {
        "t": "Figure",
        "c": [[label, [], []], [None, [{"t": "Plain", "c": text}]], [{"t": "Plain", "c": [image]}]],
    }
    return json.dumps({"pandoc-api-version": [1, 23, 1], "meta": {}, "blocks": [figure]}).encode()


@pytest.mark.parametrize("payload", [{"figures": [ROW]}, [ROW], {LABEL: ROW}])
def test_registry_binds_the_writer_target_and_alt_separately_from_the_visible_caption(
    tmp_path: Path, payload: object
) -> None:
    registry_path = _registry(tmp_path, payload)
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    assert registry is not None
    body = replace_figure_alts(
        f'<figure id="{LABEL}"><img src="{TARGET}" alt="Signal" /></figure>', registry_path=registry_path
    )
    assert f'src="{DEPLOYED}"' in body and f'alt="{ALT}"' in body
    authored, projected = _ast(), _ast(number="7:")
    sources = (("source.md", b"Signal"),)
    contract = semantic_content_contract_from_ast("manuscript:html", sources, projected, html_registry=registry)
    assert not contract.blockers
    assert contract.image_sources[0][1] == TARGET
    assert contract.browser_images()[0][1:] == (DEPLOYED, ALT)
    assert contract.to_dict()["registered_images"][0]["registry_sha256"] == registry.sha256
    survival = inspect_original_source("manuscript:html", sources, authored, contract, html_registry=registry)
    assert survival["status"] == "pass"
    source = compile_original_image_alt(authored, projected, html_registry=registry)
    assert not source["blockers"] and not source["findings"]
    dom = {
        "images": [
            {
                "src": DEPLOYED,
                "alt": ALT,
                "alt_present": True,
                "figure_id": LABEL,
                "image_id": "",
                "accessible_override": False,
                "aria_details": None,
            }
        ]
    }
    assert not inspect_original_image_alt(source, dom)["findings"]
    dom["images"][0]["alt"] = "Signal"
    assert inspect_original_image_alt(source, dom)["findings"]


@pytest.mark.parametrize("change", ["target", "alt", "pixels", "none"])
def test_actual_registry_pixels_come_from_the_deployed_figure_directory(tmp_path: Path, change: str) -> None:
    from PIL import Image

    def png(color: str) -> bytes:
        with BytesIO() as stream:
            Image.new("RGB", (8, 8), color).save(stream, format="PNG")
            return stream.getvalue()

    _registry(tmp_path, {"figures": [ROW]})
    path = tmp_path / OUTPUT / TARGET
    path.parent.mkdir()
    original = png("red")
    path.write_bytes(original)
    page = tmp_path / OUTPUT / "web/index.html"
    page.parent.mkdir()
    page.write_text("<!doctype html>")
    reader = SnapshotReader(tmp_path)
    contract = semantic_content_contract_from_ast(
        "manuscript:html", (("source.md", b"Signal"),), _ast(), html_registry=held_registry(reader, SCOPE)
    )
    decoded = png("green") if change == "pixels" else original
    image = {
        "src": TARGET if change == "target" else DEPLOYED,
        "alt": "replaced" if change == "alt" else ALT,
        "alt_present": True,
        "figure_id": LABEL,
        "image_id": "",
        "accessible_override": False,
        "aria_details": None,
        "decoded_png": "data:image/png;base64," + base64.b64encode(decoded).decode("ascii"),
        "box": [0, 0, 8, 8],
        "presentation": {
            "filter": "none",
            "transform": "none",
            "mix_blend_mode": "normal",
            "object_fit": "fill",
            "opacity": "1",
        },
    }
    findings = inspect_browser_figures(
        {"images": [image]}, original, contract, reader.read(page.relative_to(tmp_path).as_posix()), reader
    )
    assert path in reader.snapshots and reader.unchanged()
    assert not findings["blockers"]
    if change == "none":
        assert not findings["findings"] and len(findings["figures"]) == 1
    else:
        assert "html.figure." + ("source" if change == "target" else change) in {
            row["code"] for row in findings["findings"]
        }


@pytest.mark.parametrize(
    "change",
    ["label", "filename", "traversal", "override", "alias", "blank", "duplicate", "empty", "ambiguous", "second"],
)
def test_registry_rejects_mismatched_or_ambiguous_occurrences(tmp_path: Path, change: str) -> None:
    rows = [ROW]
    doc = json.loads(_ast())
    figure = doc["blocks"][0]["c"]
    image = figure[2][0]["c"][0]["c"]
    if change == "label":
        figure[0][0] = "fig:other"
    elif change == "filename":
        image[2][0] = "figures/other/series.png"
    elif change == "traversal":
        image[2][0] = "figures/%2e%2e/series.png"
    elif change == "override":
        image[0][2].append(["alt", "Override"])
    elif change == "alias":
        image[1][0]["c"] = "different"
    elif change == "blank":
        figure[1][1][0]["c"] = image[1] = [{"t": "Space"}, {"t": "Str", "c": ""}]
    elif change == "duplicate":
        rows.append(ROW)
    elif change == "empty":
        rows = [{**ROW, "metadata": {"alt_text": " "}}]
    elif change == "ambiguous":
        rows.append({**ROW, "label": "fig:other"})
    else:
        figure[2][0]["c"].append(figure[2][0]["c"][0])
    _registry(tmp_path, {"figures": rows})
    with pytest.raises(ValueError):
        registered_images(json.dumps(doc).encode(), held_registry(SnapshotReader(tmp_path), SCOPE))


def test_registration_preserves_authored_caption_checks_and_unregistered_paths(tmp_path: Path) -> None:
    assert held_registry(SnapshotReader(tmp_path), SCOPE) is None
    unregistered = compile_original_image_alt(_ast(), _ast())
    assert unregistered["images"][0]["native_target"] == TARGET and unregistered["blockers"]
    _registry(tmp_path, {"figures": [ROW]})
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    for changed in (_ast(number="0:"), _ast(number="3:", caption="Other"), _ast(number="7."), _ast(target=DEPLOYED)):
        assert compile_original_image_alt(_ast(), changed, html_registry=registry)["findings"]


def test_registry_refuses_duplicate_keys_and_replaced_or_aliased_files(tmp_path: Path) -> None:
    path = _registry(tmp_path, {"figures": [ROW]})
    reader = SnapshotReader(tmp_path)
    assert held_registry(reader, SCOPE)
    path.write_text('{"figures":[],"figures":[]}')
    with pytest.raises(ValueError):
        registered_images(_ast(), held_registry(SnapshotReader(tmp_path), SCOPE))
    with pytest.raises(ValueError):
        held_registry(reader, SCOPE)
    path.unlink()
    with pytest.raises(ValueError):
        held_registry(reader, SCOPE)
    target = tmp_path / "other.json"
    target.write_text("[]")
    path.symlink_to(target)
    with pytest.raises(ValueError):
        held_registry(SnapshotReader(tmp_path), SCOPE)


def test_explicit_decorative_reuse_needs_a_unique_record_and_a_present_empty_alt(tmp_path: Path) -> None:
    path = _registry(tmp_path, {"figures": [ROW]})
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    source = json.loads(_ast())
    image = source["blocks"][0]["c"][2][0]["c"][0]
    image["c"][1] = []
    image["c"][0][2] = [["width", "90%"]]
    source["blocks"] = [{"t": "Para", "c": [image]}]
    ast = json.dumps(source).encode()
    rendered = replace_figure_alts(f'<p><img src="{TARGET}" /></p>', registry_path=path)
    assert 'alt=""' in rendered and f'src="{DEPLOYED}"' in rendered
    witness = compile_original_image_alt(ast, ast, html_registry=registry)
    assert not witness["blockers"] and not witness["findings"]
    record = witness["images"][0]["registry"]
    assert record["role"] == "decorative-reuse"
    from infrastructure.reporting.native_html_registry import matches_image_context

    assert not matches_image_context(
        record,
        {
            "image_id": "",
            "figure_id": None,
            "accessible_override": False,
            "aria_details": "fig-series-long-description",
        },
    )
    dom = {
        "images": [
            {
                "src": DEPLOYED,
                "alt_present": True,
                "alt": "",
                "figure_id": None,
                "image_id": "",
                "accessible_override": False,
                "aria_details": None,
            }
        ]
    }
    assert inspect_original_image_alt(witness, dom)["status"] == "pass"
    for key, value in (("figure_id", LABEL), ("image_id", LABEL), ("accessible_override", True)):
        changed = {"images": [{**dom["images"][0], key: value}]}
        assert inspect_original_image_alt(witness, changed)["status"] == "fail"
    for present, value in ((False, None), (True, ALT)):
        dom["images"][0].update(alt_present=present, alt=value)
        assert inspect_original_image_alt(witness, dom)["status"] == "fail"
    image["c"][0][0] = LABEL
    with pytest.raises(ValueError):
        registered_images(json.dumps(source).encode(), registry)


def test_duplicate_image_targets_retain_distinct_accessibility_roles(tmp_path: Path) -> None:
    _registry(tmp_path, {"figures": [ROW]})
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    doc = json.loads(_ast())
    reuse = {"t": "Image", "c": [["", [], []], [], [TARGET, ""]]}
    doc["blocks"].append({"t": "Para", "c": [reuse]})
    ast = json.dumps(doc).encode()
    witness = compile_original_image_alt(ast, ast, html_registry=registry)
    image = {
        "src": DEPLOYED,
        "alt_present": True,
        "alt": ALT,
        "figure_id": LABEL,
        "image_id": "",
        "accessible_override": False,
        "aria_details": None,
    }
    reuse_image = {**image, "figure_id": None, "alt": ""}
    dom = {"images": [image, reuse_image]}
    assert inspect_original_image_alt(witness, dom)["status"] == "pass"
    image["figure_id"], reuse_image["figure_id"] = None, LABEL
    assert len(inspect_original_image_alt(witness, dom)["findings"]) == 2


def test_repeated_labeled_figures_and_extra_dom_copies_are_refused(tmp_path: Path) -> None:
    _registry(tmp_path, [ROW])
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    document = json.loads(_ast())
    document["blocks"] *= 2
    with pytest.raises(ValueError, match="label occurs more than once"):
        registered_images(json.dumps(document).encode(), registry)
    source = compile_original_image_alt(_ast(), _ast(), html_registry=registry)
    image = {
        "src": DEPLOYED,
        "resolved_src": "https://example.test/series.png",
        "alt": ALT,
        "alt_present": True,
        "image_id": "",
        "figure_id": LABEL,
        "accessible_override": False,
        "aria_details": None,
    }
    for extra in (DEPLOYED, "../figures/plots/./series.png"):
        result = inspect_original_image_alt(source, {"images": [image, {**image, "src": extra, "alt": ""}]})
        assert result["findings"] == [{"code": "html.figure.registry-count"}]


def test_registry_requires_a_unique_long_description_on_its_labeled_owner(tmp_path: Path) -> None:
    path = _registry(tmp_path, [{**ROW, "long_description": "A long description of the measurement."}])
    registry = held_registry(SnapshotReader(tmp_path), SCOPE)
    body = replace_figure_alts(f'<figure id="{LABEL}"><img src="{TARGET}" alt="Signal" /></figure>', registry_path=path)
    assert 'aria-details="fig-series-long-description"' in body
    source = compile_original_image_alt(_ast(), _ast(), html_registry=registry)
    image = {
        "src": DEPLOYED,
        "alt": ALT,
        "alt_present": True,
        "image_id": "",
        "figure_id": LABEL,
        "accessible_override": False,
        "aria_details": "fig-series-long-description",
        "details_label": LABEL,
    }
    assert not inspect_original_image_alt(source, {"images": [image]})["findings"]
    for defect in ({"aria_details": None}, {"details_label": "other"}, {"accessible_override": True}):
        assert inspect_original_image_alt(source, {"images": [{**image, **defect}]})["findings"]
