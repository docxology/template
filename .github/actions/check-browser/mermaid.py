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
from infrastructure.reporting.native_mermaid_placement import production_obligations
from infrastructure.reporting.native_mermaid_production_tool import RUNTIME_ADMISSION
from infrastructure.reporting.native_mermaid_paint_runtime import (
    APPLICATION_FLAG,
    checked_mermaid_images,
    checked_node_images,
    checked_production_images,
    production_runtime_snapshot,
)
from infrastructure.reporting.native_mermaid_runtime_selection import (
    NativeMermaidSelection,
    observe_selected_runtime_files,
)
from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime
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
from infrastructure.reporting.native_mermaid_production_output import _production_record, replay_production_output
from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams
from infrastructure.reporting.native_format_pdf_source_decode_bounds import SourceImageDecodeBudget
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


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


def _check_production_images(data, tool, runtime, version):
    record, reports = _production_record(tool)

    def check(packet=data, process=tool, pair=reports):
        return checked_production_images(
            packet,
            process,
            record,
            pair,
            package=runtime["package_root_label"],
            runtime=runtime,
            version_process=version,
        )

    checked = check()
    assert set(checked) == {"application", "browser", "image_digest", "runtime_sha256"}, checked
    assert checked["application"] == runtime["chrome"]["digest"]
    assert checked["browser"] == next(
        row["sha256"]
        for row in runtime["chrome"]["files"]
        if Path(runtime["chrome"]["root"]) / row["path"] == Path(record["browser"])
    )
    assert "unavailable" in check(process={**tool, "stdout": tool["stdout"][:-1]})
    assert "unavailable" in check(process={**tool, "original_exit_code": -2})
    executable = {**tool["executable_observation_after"], "sha256": "0" * 64}
    with pytest.raises(ValueError, match="executable observation"):
        check(process={**tool, "executable_observation_after": executable})
    assert "unavailable" in check(packet={**data, "runtime_after": None})
    changed = {**data["runtime_before"], "content": "0" * 64}
    with pytest.raises(ValueError, match="runtime changed"):
        check(packet={**data, "runtime_after": changed})
    with pytest.raises(ValueError, match="independent Source"):
        check(packet={**data, "runtime_before": changed, "runtime_after": changed})
    other = copy.deepcopy(reports)
    other[1]["browser_images"]["pid"] += 1000000
    with pytest.raises(ValueError, match="browser child"):
        check(pair=other)
    for field, value in (("code", 1), ("signal", "SIGKILL"), ("pid", 1)):
        altered = copy.deepcopy(reports)
        altered[1]["browser_close"][field] = value
        assert "unavailable" in check(pair=altered)
    absent = copy.deepcopy(reports)
    absent[1]["browser_images"]["after"] = {"unavailable": "renderer not observable"}
    assert "unavailable" in check(pair=absent)
    changed = copy.deepcopy(reports)
    changed[1]["kernel_mapping"]["inode"] = "1"
    assert "unavailable" in check(pair=changed)
    return checked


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

    env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in os.environ}
    selector = NativeMermaidSelection(package, package.parent.parent, Path(node), Path(browser))
    files = {}
    for filename in ("package.json", "package-lock.json"):
        body = Path(filename).read_bytes()
        files[filename] = {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body), "utf8": body.decode()}
    selected = observe_selected_runtime_files(selector, files, time.monotonic() + 30)
    chrome = selected["chrome"]
    version = CitationRuntime(
        root, root / "output/readiness/testing/version", env=env, deadline=time.monotonic() + 30, run_id="diagnostic"
    ).tool(node, ["--version"], "node-version")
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
        before = time.monotonic()
        deadline = before + 45
        previous = production_runtime_snapshot(observe_selected_runtime_files(selector, files, deadline))
        cmd = [node, str(adapter), str(request)]
        if not role.startswith("source-"):
            cmd.append(sdk.PRODUCTION_PNG + "=" + role)
        cmd.append(APPLICATION_FLAG + chrome["digest"])
        child = CitationRuntime(root, work / "tools", env=env, deadline=deadline, run_id="diagnostic")
        tool = child.tool(
            node,
            cmd[1:],
            "source-mermaid-production",
            cwd=work,
            input_paths=tuple(operands),
        )
        following = production_runtime_snapshot(observe_selected_runtime_files(selector, files, deadline))
        print(role, tool["exit_code"], len(tool["stdout"]), round(time.monotonic() - before, 3), flush=True)
        assert previous == following
        assert all(b["artifact"] == bind(p) for b, p in zip(inputs, operands, strict=True))
        if role.startswith("source-"):
            assert tool["original_exit_code"] == 0 and output.stat().st_size > 0
            _check_source_images(tool, chrome)
            continue
        consumed = tool["consumed_input_artifacts"]
        data = dict(
            command=cmd,
            tool_artifacts=child.tools,
            owner_pid=os.getpid(),
            runtime_before=previous,
            runtime_after=following,
            role="standalone" if role == "standalone" else "inline",
            output_label=str(output),
            output=bind(output),
            normalized_source=consumed[0]["artifact"],
            consumed_inputs=consumed,
        )
        checked = _check_production_images(data, tool, selected, version)
        reader = SnapshotReader(root)
        record = replay_production_output(data, reader, budget, deadline=time.monotonic() + 20)
        assert reader.unchanged() and record["consumer"] == role
        assert record["glyphs"] > 0 and record["used_default_faces"]
        print("Production", role, record["glyphs"], record["used_default_faces"], checked["runtime_sha256"], flush=True)
        # A diagnostic process has no admitted native stage or Source owner.
        assert "unavailable" in record["paint_runtime"]
        assert production_obligations(record) == list(RUNTIME_ADMISSION)
        assert production_obligations({**record, "paint_runtime": checked}) == [RUNTIME_ADMISSION[1]]
        with pytest.raises(ValueError, match="glyphs"):
            production_obligations({**record, "paint_runtime": checked, "glyphs": 0})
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
