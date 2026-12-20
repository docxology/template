"""Actual native math/link/image controls from independently parsed sources."""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.reporting.native_format_browser_cdn import PACKAGES
from infrastructure.reporting.native_format_browser_figures import inspect_browser_figures
from infrastructure.reporting.native_format_browser_oracles import inspect_browser_dom, inspect_browser_pixels
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_observer_validation import replay_browser_observation
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.rendering._web_assets import harden_mathjax_script
from tests.infra_tests.reporting._audited_browser_child import audited_browser_artifact

REPO = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def browser_fixture(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Hold the authentic npm archives outside the Python implementation root."""
    root = tmp_path_factory.mktemp("browser-semantics")
    archives = Path("output/readiness/native-dependencies")
    (root / archives).mkdir(parents=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(REPO / name, root / name)
    for filename, _ in PACKAGES.values():
        archive = REPO / archives / filename
        assert archive.is_file(), "prepare the Source-locked browser dependencies before running this module"
        shutil.copyfile(archive, root / archives / filename)
    return root


@pytest.mark.timeout(240)
@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("baseline", None),
        ("changed-math", "html.math.source"),
        ("erased-fraction", "html.math.leaf-invisible"),
        ("changed-citation", "html.link.source"),
        ("distorted-figure", "html.figure.distortion"),
        ("hidden-math", "html.math.invisible"),
        ("opaque-figure", "html.figure.visual"),
    ],
)
def test_actual_native_semantics(browser_fixture: Path, mutation: str, expected: str | None) -> None:
    root = browser_fixture
    with tempfile.TemporaryDirectory(prefix="browser-semantic-control-", dir=root / "output/readiness") as private:
        directory = Path(private)
        source = directory / "source.md"
        source.write_text(
            "# Invented measurement\n\nMeasured value -3.25 mV.\n\n$x^2 + \\frac{1}{2}$\n\n[Reference](https://example.org/reference)\n\n![Invented pixels](figure.png)\n"
        )
        image = Image.new("RGB", (160, 80), "#204090")
        ImageDraw.Draw(image).rectangle((10, 10, 80, 60), fill="#f0b030")
        image.save(directory / "figure.png")
        html = directory / "original.html"
        env = build_bounded_env()
        common = ["pandoc", str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes"]
        parsed = run_bounded_subprocess([*common, "--to=json"], cwd=root, env=env, timeout=30)
        assert parsed.returncode == parsed.original_returncode == 0
        contract = semantic_content_contract_from_ast(
            "invented:html", ((source.relative_to(root).as_posix(), source.read_bytes()),), parsed.stdout.encode()
        )
        rendered = run_bounded_subprocess(
            [
                *common,
                "--standalone",
                "--mathjax=https://cdn.jsdelivr.net/npm/mathjax@4.0.0/tex-chtml.js",
                "-o",
                str(html),
            ],
            cwd=root,
            env=env,
            timeout=30,
        )
        assert rendered.returncode == rendered.original_returncode == 0
        harden_mathjax_script(html)
        content = html.read_text()
        if mutation == "changed-math":
            content = content.replace("x^2", "x^3")
        elif mutation == "erased-fraction":
            content = content.replace(
                "</head>", "<style>mjx-line{border-top-color:transparent!important}</style></head>"
            )
        elif mutation == "changed-citation":
            content = content.replace('href="https://example.org/reference"', 'href="https://example.org/wrong"')
        elif mutation == "distorted-figure":
            content = content.replace("</head>", "<style>img{width:160px;height:20px}</style></head>")
        elif mutation == "hidden-math":
            content = content.replace("</head>", "<style>.math{opacity:0}</style></head>")
        elif mutation == "opaque-figure":
            content = content.replace(
                "</head>",
                "<style>figure{position:relative}figure:after{content:'';position:absolute;inset:0;background:white;z-index:99}</style></head>",
            )
        html.write_text(content)
        reader = SnapshotReader(root)
        original = reader.read(html.relative_to(root).as_posix())
        evidence = directory / "observation"
        evidence.mkdir(mode=0o700)
        deadline = time.monotonic() + 150
        observed = audited_browser_artifact(
            root,
            evidence,
            original.relative,
            sources=(source.relative_to(root).as_posix(),),
            artifact_id="invented:html",
            ast=parsed.stdout.encode(),
            workspace=directory / "audited-child",
            deadline=deadline,
            run_id="b" * 32,
        )
        assert not observed["blockers"], {
            view["dom"]["width"]: view["dom"]["math_leaf_census"] for view in observed["viewports"]
        }
        assert [v["dom"]["width"] for v in observed["viewports"]] == [390, 1280]
        status = "pass" if expected is None else "fail"
        assert observed["status"] == status
        assert observed["findings"] == [item for view in observed["viewports"] for item in view["findings"]]
        for viewport in observed["viewports"]:
            assert not viewport["blockers"]
            assert viewport["status"] == status
            # Recompute the candidate data from the held driver and paint,
            # independently of the child's aggregate and reported findings.
            dom = reader.read(viewport["driver"]["path"]).json_object()["dom"]
            assert dom == viewport["dom"]
            image_bytes = reader.read(viewport["screenshot"]["path"]).content
            layout = inspect_browser_dom(dom, contract)
            pixels = inspect_browser_pixels(dom, image_bytes, layout["source_text_indices"])
            figures = inspect_browser_figures(dom, image_bytes, contract, original, reader)
            assert not (layout["blockers"] or pixels["blockers"] or figures["blockers"])
            assert pixels == viewport["pixels"] and figures == viewport["figures"]
            assert viewport["findings"] == [*layout["findings"], *pixels["findings"], *figures["findings"]]
            if mutation == "distorted-figure":
                assert figures["figures"] == []
                assert any(item["code"] == "html.figure.distortion" for item in figures["findings"])
            if mutation == "erased-fraction":
                assert any(
                    item["code"] == expected and item.get("native_tag") == "mjx-line" for item in pixels["findings"]
                )
            codes = {item["code"] for item in viewport["findings"]}
            assert (not codes) if expected is None else expected in codes, {
                "codes": codes,
                "math": viewport["dom"]["math"],
                "math_regions": viewport["pixels"]["math_regions"],
            }
        # This fixture has genuine process and paint data but no externally
        # admitted Source or original launch capability to confer acceptance.
        with pytest.raises(ProjectionSourceUnsupported, match="externally admitted source and original launch custody"):
            replay_browser_observation(
                root,
                evidence,
                original,
                contract,
                observed,
                SnapshotReader(root),
                run_id="b" * 32,
                custody={"root": str(root), "implementation_root": str(REPO / "infrastructure")},
                runtime={"executable": sys.executable},
                deadline=deadline,
            )
        assert reader.unchanged() and html.read_bytes() == original.content
