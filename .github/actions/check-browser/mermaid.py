"""Renderer diagnostics only. No admission or promotion of native evidence."""

import copy
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

import pytest

from infrastructure.reporting.native_format_browser_runtime import observe_runtime
from infrastructure.reporting.native_mermaid_paint_runtime import (
    APPLICATION_FLAG,
    checked_mermaid_images,
    checked_node_images,
)
from infrastructure.reporting.native_mermaid_source_reference import _source11_live_node_reports
from infrastructure.reporting.native_mermaid_svg_paint import observe_original_svg_paint, validate_original_svg_paint
from infrastructure.rendering import _mermaid_v122 as sdk
from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE, _normalise_mermaid_source
from infrastructure.rendering._mermaid_source_font_default import (
    SCRIPT_NAME,
    PROFILE_NAME,
    default_font_script_bytes,
    default_font_profile_bytes,
)
from infrastructure.reporting.native_mermaid_production_output import replay_production_output
from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams
from infrastructure.reporting.native_format_pdf_source_decode_bounds import SourceImageDecodeBudget
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
from infrastructure.core.subprocess_policy import SubprocessPolicy, run_with_policy


def _check_source_images(tool, chrome):
    reports = _source11_live_node_reports(tool, version="12.2.0")
    observed = checked_node_images(reports, chrome)
    assert "image_digest" in observed, observed
    print("Mermaid browser", observed, flush=True)
    changed = copy.deepcopy(reports)
    changed[1]["browser_images"]["after"]["modules"][chrome["executable"]]["sha256"] = "0" * 64
    assert "unavailable" in checked_node_images(changed, chrome)
    missing = copy.deepcopy(reports)
    for phase in ("before", "after"):
        del missing[1]["browser_images"][phase]["roles"]["renderer"]
    with pytest.raises(ValueError, match="paint runtime"):
        checked_node_images(missing, chrome)
    unsupported = copy.deepcopy(reports)
    for report in unsupported:
        body = next(body for body in report["loaded_library_bodies"] if body["status"] == "observed-regular-body")
        body.update(status="unsupported-loaded-provider")
    assert "unavailable" in checked_node_images(unsupported, chrome)
    changed = copy.deepcopy(reports)
    changed[1]["kernel_mapping"]["inode"] = "1"
    assert "unavailable" in checked_node_images(changed, chrome)


def test_live_independent_svg_paint_libraries(tmp_path: Path) -> None:
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60">'
        b'<text x="20" y="38" font-family="DejaVu Sans">Source glyphs</text></svg>'
    )
    directory = tmp_path / "paint"
    # Reserve the screenshot, its decoded PNG and the separate reader decode.
    budget = SourceImageDecodeBudget(3)
    observed = observe_original_svg_paint(
        Path(os.environ["CHROME_EXECUTABLE_PATH"]),
        svg,
        directory,
        font_files=(Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),),
        decoded_pixel_budget=budget,
        deadline=time.monotonic() + 60,
    )
    chrome = observed["runtime_before"]
    validate_original_svg_paint(
        observed, svg, (directory / "paint.png").read_bytes(), {"chrome": chrome}, decoded_pixel_budget=budget
    )
    assert budget.admitted_occurrences == 3
    images = observed["browser_images"]
    checked = checked_mermaid_images(images, chrome)
    assert "image_digest" in checked, checked
    with pytest.raises(ValueError, match="both observations"):
        checked_mermaid_images({"before": images["before"]}, chrome)


def test_live_mermaid_roles_and_altered_outputs(tmp_path: Path) -> None:
    package = sdk.selected_package("node_modules/.bin/mmdc")
    node = str(Path(shutil.which("node")).resolve(strict=True))
    browser = os.environ["CHROME_EXECUTABLE_PATH"]
    if not browser or not Path(browser).is_file():
        raise RuntimeError("An existing Chrome or Chromium executable is required")
    browser = str(Path(browser).resolve(strict=True))
    base = Path("projects/templates")
    pitch_source = (base / "template_pitch_deck/scripts/15_generate_diagrams.py").read_bytes()
    name, pitch = next(iter(_declared_diagrams(pitch_source).items()))
    text = (base / "template_textbook/manuscript/part_0/orientation.md").read_text()
    raw = _MERMAID_BLOCK_RE.search(text).group("source")
    inline = _normalise_mermaid_source(raw.strip()).encode()
    stem = "inline_mermaid_0001_" + hashlib.sha256(inline).hexdigest()[:12]
    budget = SourceImageDecodeBudget(4)
    pixels = None
    root = tmp_path.resolve()

    def bind(file):
        return {"path": file.relative_to(root).as_posix(), "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}

    chrome = observe_runtime(Path(browser), deadline=time.monotonic() + 30)
    for role in ("standalone", "pdf", "web", "portable", "source-svg", "source-png"):
        work = root / "output/readiness/testing" / role
        work.mkdir(parents=True)
        kind = "svg" if role == "source-svg" else "png"
        output = work / (name if role == "standalone" else stem + "." + kind)
        source = output.with_suffix(".mmd")
        config = output.with_suffix(".puppeteer.json")
        request = output.with_suffix(".mermaid-v122-request.json")
        adapter = output.with_suffix(".mermaid-v122.mjs")
        source.write_bytes((pitch if role == "standalone" else inline) + b"\n")
        config.write_text(
            json.dumps(
                dict(
                    executablePath=browser,
                    args=[
                        "--disable-gpu",
                        "--disable-background-networking",
                        "--disable-sync",
                        "--disable-extensions",
                        "--no-first-run",
                        "--disable-component-update",
                        "--proxy-server=http://127.0.0.1:9",
                    ],
                )
            )
        )
        adapter.write_bytes(sdk.adapter_bytes())
        request.write_bytes(sdk.request_bytes(package, source, output, kind, config))
        (work / SCRIPT_NAME).write_bytes(default_font_script_bytes())
        (work / PROFILE_NAME).write_bytes(default_font_profile_bytes())
        operands = [source, config, request, adapter, work / SCRIPT_NAME, work / PROFILE_NAME]
        inputs = [dict(observation=dict(path=str(p)), artifact=bind(p)) for p in operands]
        argument = (
            APPLICATION_FLAG + chrome["digest"] if role.startswith("source-") else sdk.PRODUCTION_PNG + "=" + role
        )
        cmd = [node, str(adapter), str(request), argument]
        before = time.monotonic()
        result = run_with_policy(
            cmd,
            cwd=work,
            env={k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR") if k in os.environ},
            policy=SubprocessPolicy(
                "adapter-diagnostic",
                "infrastructure/rendering/_mermaid_v122_adapter.mjs",
                timeout_seconds=45,
            ),
        )
        print(role, result.returncode, len(result.stdout), round(time.monotonic() - before, 3), flush=True)
        if result.returncode or result.timed_out or result.custody_refused:
            raise RuntimeError(result.stderr[-740:] or result.command_error or "adapter failed")
        assert all(b["artifact"] == bind(p) for b, p in zip(inputs, operands, strict=True))
        if role.startswith("source-"):
            assert result.original_returncode == 0 and output.stat().st_size > 0
            _check_source_images(dict(command=cmd, pid=result.pid, owner_pid=os.getpid(), stdout=result.stdout), chrome)
            continue
        tool = work / "child-output-observation.json"
        tool.write_text(
            json.dumps(
                dict(
                    original_exit_code=result.original_returncode,
                    stdout=result.stdout,
                    pid=result.pid,
                    owner_pid=os.getpid(),
                )
            )
        )
        data = dict(
            command=cmd,
            tool_artifacts=[bind(tool)],
            role="standalone" if role == "standalone" else "inline",
            output_label=str(output),
            output=bind(output),
            normalized_source=bind(source),
            consumed_inputs=inputs,
        )
        reader = SnapshotReader(root)
        record = replay_production_output(data, reader, budget, deadline=time.monotonic() + 20)
        assert reader.unchanged() and record["consumer"] == role and record["glyphs"] > 0
        if role != "standalone":
            if pixels is None:
                pixels = record["pixels"]
            assert pixels == record["pixels"]
        output.write_bytes(output.read_bytes() + b"changed")
        try:
            replay_production_output(
                dict(data, output=bind(output)), SnapshotReader(root), budget, deadline=time.monotonic() + 20
            )
        except ValueError as error:
            assert "Mermaid child PNG" in str(error), error
        else:
            raise AssertionError("Modified file admitted")
    assert budget.admitted_occurrences == 4
    assert observe_runtime(Path(browser), deadline=time.monotonic() + 30) == chrome
