"""Renderer diagnostics only. No admission or promotion of native evidence."""

import hashlib
import json
import os
import shutil
import time
from pathlib import Path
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

    for role in ("standalone", "pdf", "web", "portable"):
        work = root / "output/readiness/testing" / role
        work.mkdir(parents=True)
        output = work / (name if role == "standalone" else stem + ".png")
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
        request.write_bytes(sdk.request_bytes(package, source, output, "png", config))
        (work / SCRIPT_NAME).write_bytes(default_font_script_bytes())
        (work / PROFILE_NAME).write_bytes(default_font_profile_bytes())
        operands = [source, config, request, adapter, work / SCRIPT_NAME, work / PROFILE_NAME]
        inputs = [dict(observation=dict(path=str(p)), artifact=bind(p)) for p in operands]
        cmd = [node, str(adapter), str(request), sdk.PRODUCTION_PNG + "=" + role]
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
