"""Exercise the actual isolated HTML probe and its retained Python nomination."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from infrastructure.reporting.native_format_acceptance_contracts import (
    create_private_native_directory,
    native_environment,
)
from infrastructure.reporting.native_format_html_font_provider import select_html_font_provider
from infrastructure.reporting.native_format_html_reference_runtime import observe_font_probe
from infrastructure.reporting.native_projection_contracts import ProjectionSourceUnsupported
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def test_font_probe_preserves_installed_python_launcher(tmp_path: Path) -> None:
    """A venv's Python may share the base binary, but only the venv owns the installed SDK."""
    directory = tmp_path / "output/readiness/font"
    create_private_native_directory(tmp_path, directory)
    deadline = time.monotonic() + 90
    request = {
        "schema_version": "template-native-html-platform-font-request-v1",
        "font_provider": "source-web-font-assets-v1",
        "fonts": [{"postscript_name": "LiberationMono-Bold", "characters": "A"}],
    }
    provider = select_html_font_provider(request, deadline=deadline)
    assert provider is not None
    reader = SnapshotReader(tmp_path)
    # A local reader has no hosted launch authority. It must reach custody
    # validation after a genuine probe succeeds, and then refuse admission.
    with pytest.raises(ProjectionSourceUnsupported, match="externally admitted source"):
        observe_font_probe(
            tmp_path,
            directory,
            request,
            reader,
            provider=provider,
            env=native_environment(Path(__file__).resolve().parents[3], Path(sys.executable), directory),
            deadline=deadline,
            run_id="b" * 32,
        )
    tool = reader.read("output/readiness/font/html-source-font-probe.json").json_object()
    probe = json.loads(tool["stdout"])
    provider.validate_probe(request, probe, deadline=deadline)
    assert probe["fonts"][0]["glyph_ids"][0] > 0
    process = reader.read(tool["native_process_artifact"]["path"]).json_object()
    assert process["launcher_preserved"] is True
    assert tool["command"][0] == sys.executable
    assert process["nomination"]["resolved_path"] == str(Path(sys.executable).resolve(strict=True))
    assert tool["original_exit_code"] == 0
    assert reader.unchanged()
