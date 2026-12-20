"""Replay one authenticated production adapter's actual PNG output and font use.

Only the enclosing stage reader admits the live command. These checks join its
frozen inputs and stdout to bytes. Loader evidence additionally requires the
independently admitted Source runtime. Document placement remains separate.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Any

from infrastructure.project.public_reference_git import remaining
from infrastructure.rendering import _mermaid_v122
from infrastructure.rendering._mermaid_source_font_default import (
    PROFILE_NAME,
    SCRIPT_NAME,
    default_font_profile_bytes,
    default_font_script_bytes,
    validate_default_font_buffers,
)
from infrastructure.reporting.native_format_acceptance_evidence import _file
from infrastructure.reporting.native_format_pdf_source_decode_bounds import SourceImageDecodeBudget
from infrastructure.reporting.native_mermaid_paint_runtime import APPLICATION_FLAG, checked_production_images
from infrastructure.reporting.native_mermaid_runtime_custody import _default_font_names
from infrastructure.reporting.native_mermaid_source_reference import _source11_live_node_reports
from infrastructure.reporting.native_mermaid_svg_paint import png_pixels
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader, json_object_from_bytes


def production_consumer(command: dict[str, Any]) -> str:
    """The exact supervised arguments distinguish intentional PDF/portable rewrites."""
    args = command["command"]
    consumers = ("web", "pdf", "portable") if command["role"] == "inline" else ("standalone",)
    if (
        command["role"] in {"inline", "standalone"}
        and isinstance(args, list)
        and (
            len(args) == 4
            or (
                len(args) == 5 and isinstance(args[4], str) and re.fullmatch(APPLICATION_FLAG + "[a-f0-9]{64}", args[4])
            )
        )
    ):
        for name in consumers:
            if args[3] == _mermaid_v122.PRODUCTION_PNG + "=" + name:
                return name
    raise ValueError("Mermaid production consumer differs from the actual SDK command")


def _command_inputs(command: dict[str, Any], reader: SnapshotReader, *, deadline: float) -> tuple[str, str | None, str]:
    """Rebuild every SDK operand independently from the admitted output label."""
    output = Path(command["output_label"])
    source = output.with_suffix(".mmd")
    adapter = output.with_suffix(".mermaid-v122.mjs")
    request = output.with_suffix(".mermaid-v122-request.json")
    inputs = {Path(row["observation"]["path"]): row["artifact"] for row in command["consumed_inputs"]}
    if (
        len(inputs) != len(command["consumed_inputs"])
        or inputs.get(source) != command["normalized_source"]
        or request not in inputs
        or command["command"][1:3] != [str(adapter), str(request)]
    ):
        raise ValueError("Mermaid production request, adapter or source differs from its actual signed inputs")
    held = _file(inputs[request], reader)
    value = held.json_object()
    config = value.get("puppeteer_config")
    package = value.get("package_root")
    if not isinstance(package, str) or (config is not None and not isinstance(config, str)):
        raise ValueError("Mermaid production has no literal SDK runtime selection")
    puppeteer = None if config is None else Path(config)
    expected = _mermaid_v122.request_bytes(Path(package), source, output, "png", puppeteer)
    if held.content != expected:
        raise ValueError("Mermaid production request differs from the fixed Source PNG profile")
    sdk = {
        adapter: _mermaid_v122.adapter_bytes(),
        output.parent / SCRIPT_NAME: default_font_script_bytes(),
        output.parent / PROFILE_NAME: default_font_profile_bytes(deadline=deadline),
    }
    labels = {source, request, *sdk}
    if puppeteer is not None:
        labels.add(puppeteer)
    if set(inputs) != labels or any(_file(inputs[path], reader).content != data for path, data in sdk.items()):
        raise ValueError("Mermaid production lacks the exact consumed SDK and licensed font files")
    browser = None
    if puppeteer is not None:
        browser = _file(inputs[puppeteer], reader).json_object().get("executablePath")
        if browser is not None and (not isinstance(browser, str) or not Path(browser).is_absolute()):
            raise ValueError("Mermaid production browser selection is not an absolute path")
    return held.sha256, browser, package


def _production_record(tool: dict[str, Any]) -> tuple[dict[str, Any], tuple[dict[str, Any], dict[str, Any]]]:
    """Read only the PNG emitted between both real Node library observations."""
    stdout = tool.get("stdout")
    if not isinstance(stdout, str) or len(stdout.encode()) > 8 * 1024 * 1024:
        raise ValueError("Mermaid production stdout is missing or unbounded")
    lines = stdout.splitlines()
    if len(lines) != 3 or len(lines[1].encode()) > 4 * 1024 * 1024:
        raise ValueError("Mermaid production omitted the ordered native output observation")
    reports = _source11_live_node_reports(dict(tool, stdout=lines[0] + "\n" + lines[-1]), version="12.2.0")
    record = json_object_from_bytes(lines[1].encode())
    if (
        set(record)
        != {
            "schema_version",
            "pid",
            "owner_pid",
            "browser_pid",
            "browser",
            "output",
            "consumer",
            "request_sha256",
            "source_sha256",
            "png",
            "fonts",
        }
        or record["schema_version"] != "template-mermaid-production-png-v1"
        or record["pid"] != tool["pid"]
        or record["owner_pid"] != tool["owner_pid"]
        or any(type(record[key]) is not int or record[key] <= 0 for key in ("pid", "owner_pid", "browser_pid"))
        or len({record["pid"], record["owner_pid"], record["browser_pid"]}) != 3
        or not isinstance(record["browser"], str)
        or not Path(record["browser"]).is_absolute()
    ):
        raise ValueError("Mermaid production process, browser or output identity changed")
    return record, reports


def replay_production_output(
    command: dict[str, Any], reader: SnapshotReader, budget: SourceImageDecodeBudget, *, deadline: float
) -> dict[str, Any]:
    """Compare the actual bytes printed by this SDK child with the frozen output."""
    from infrastructure.reporting.native_mermaid_runtime_selection import current_source_mermaid_runtime_admission

    remaining(deadline)
    consumer = production_consumer(command)
    tool = _file(command["tool_artifacts"][0], reader).json_object()
    if tool["original_exit_code"] != 0 or command["output"] is None:
        raise ValueError("a failed Mermaid production or fallback has no positive native PNG")
    request_digest, browser, package = _command_inputs(command, reader, deadline=deadline)
    record, reports = _production_record(tool)
    png = _file(command["output"], reader)
    if (
        record["consumer"] != consumer
        or record["output"] != command["output_label"]
        or record["source_sha256"] != command["normalized_source"]["sha256"]
        or record["request_sha256"] != request_digest
        or (browser is not None and browser != record["browser"])
        or len(png.content) > 2 * 1024 * 1024
        or record["png"] != base64.b64encode(png.content).decode("ascii")
    ):
        raise ValueError("Mermaid child PNG, request, selected browser or Source bytes changed")
    fonts = record["fonts"]
    if not isinstance(fonts, dict) or set(fonts) != {"buffers", "platform_fonts", "used_default_faces"}:
        raise ValueError("Mermaid child omitted its exact before-layout and used font observations")
    validate_default_font_buffers(fonts["buffers"], deadline=deadline)
    _default_font_names(fonts["platform_fonts"])
    actual = sorted({row["postScriptName"] for row in fonts["platform_fonts"] if row["isCustomFont"]})
    if fonts["used_default_faces"] != actual:
        raise ValueError("Mermaid production font use differs from its original observed glyphs")
    admission = current_source_mermaid_runtime_admission()
    if admission is None or browser is None:
        paint_runtime = {"unavailable": "production lacks an independent Source runtime or explicit browser"}
    else:
        # The operation brackets all occurrences with physical before/after
        # inventories. Never infer a reader selection from a retained path.
        paint_runtime = checked_production_images(
            command,
            tool,
            record,
            reports,
            package=package,
            runtime=admission.runtime,
            version_process=admission.node_version_proof()["process"],
        )
    pixels = png_pixels(png.content, decoded_pixel_budget=budget)
    remaining(deadline)
    return {
        "consumer": consumer,
        "request_sha256": request_digest,
        "png_sha256": png.sha256,
        "pixels": pixels,
        "glyphs": sum(row["glyphCount"] for row in fonts["platform_fonts"]),
        "used_default_faces": actual,
        "browser_pid": record["browser_pid"],
        "paint_runtime": paint_runtime,
    }
