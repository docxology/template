"""Exercise the actual isolated HTML probe and its retained Python nomination."""

from __future__ import annotations

import base64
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
from infrastructure.reporting.native_format_html_platform_font_probe import decode_font_probe, encode_font_probe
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
        "fonts": [
            {
                "postscript_name": "LiberationMono-Bold",
                "characters": "A",
                "contextual_runs": [
                    {
                        "text": "A",
                        "source_id": "glyph-source:blocks/0:line:0",
                        "source_run_id": "glyph-source:blocks/0",
                        "source_start": 0,
                        "source_end": 1,
                    }
                ],
            }
        ],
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

    assert decode_font_probe(tool["stdout"]) == probe
    # Exercise transport integrity with repeated bytes from the real child.
    large = dict(probe, fonts=probe["fonts"] * (2_000_000 // len(json.dumps(probe["fonts"])) + 1))
    wire = encode_font_probe(large)
    assert decode_font_probe(wire) == large
    packet = json.loads(wire)
    compressed = base64.b64decode(packet["data"], validate=True)
    for change in (
        {"bytes": 65 * 1024 * 1024},
        {"bytes": packet["bytes"] - 1},
        {"sha256": "0" * 64},
        {"data": base64.b64encode(compressed[:-1]).decode()},
        {"data": base64.b64encode(compressed * 2).decode()},
    ):
        with pytest.raises(ValueError):
            decode_font_probe(json.dumps({**packet, **change}))

    observed = probe["fonts"][0]["contextual_runs"]
    assert observed["physical_provider_before"] == observed["physical_provider_after"]
    assert observed["actual_provider_symbols_before"] == observed["actual_provider_symbols_after"]
    (run,) = observed["runs"]
    assert run["source_run_id"] == "glyph-source:blocks/0"
    assert (run["source_start"], run["source_end"]) == (0, 1)
    assert run["source_id"] == "glyph-source:blocks/0:line:0"
    assert run["shaping"]["original_text"] == "A"
    assert run["shaping"]["glyphs"][0]["glyph_id"] == probe["fonts"][0]["glyph_ids"][0]
    process = reader.read(tool["native_process_artifact"]["path"]).json_object()
    assert process["launcher_preserved"] is True
    assert tool["command"][0] == sys.executable
    assert process["nomination"]["resolved_path"] == str(Path(sys.executable).resolve(strict=True))
    assert tool["original_exit_code"] == 0
    assert reader.unchanged()


@pytest.mark.timeout(30, method="thread")
def test_sharing_a_physical_face_preserves_each_independent_glyph_and_feature() -> None:
    from infrastructure.rendering._web_font_assets import read_source_web_font
    from infrastructure.reporting.native_format_html_source_shaping import select_source_html_shaper

    deadline = time.monotonic() + 25
    face, _ = read_source_web_font("LiberationSerif", deadline=deadline)
    shaper = select_source_html_shaper(deadline=deadline)
    texts = ["office", "AV", "a\u0301", "−2", "+2", "office", "AV "]
    for enabled in (True, False):
        actual = shaper.shape_batch(face, 0, texts, deadline=deadline, kerning=enabled, ligatures=enabled)
        assert actual == [
            shaper.shape(face, 0, text, deadline=deadline, kerning=enabled, ligatures=enabled) for text in texts
        ]
        assert actual[3]["glyphs"] != actual[4]["glyphs"]
        pair, followed = actual[1]["glyphs"], actual[-1]["glyphs"]
        assert followed[-1]["source_cluster"] == 2
        assert (pair[1]["x_advance_units"] != followed[1]["x_advance_units"]) == enabled
    with pytest.raises(TimeoutError):
        shaper.shape_batch(face, 0, texts, deadline=time.monotonic() - 1)
    with pytest.raises(ValueError, match="finite bound"):
        shaper.shape_batch(face, 0, ["x" * 200001] * 2, deadline=deadline)


@pytest.mark.timeout(30, method="thread")
def test_contextual_shaping_shares_only_its_own_exact_probe_timer() -> None:
    import signal
    from contextvars import copy_context

    from infrastructure.reporting.native_format_acceptance_contracts import (
        NativeDeadlineExpired,
        NativeDeadlineUnavailable,
        native_deadline_guard,
    )
    from infrastructure.reporting.native_format_acceptance_contracts import native_shaping_deadline

    original = signal.getsignal(signal.SIGALRM)
    assert signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)
    deadline = time.monotonic() + 30
    for interval in (0.0, 30.0):
        try:
            signal.signal(signal.SIGALRM, signal.SIG_IGN)
            signal.setitimer(signal.ITIMER_REAL, 30, interval)
            with pytest.raises(NativeDeadlineUnavailable):
                with native_shaping_deadline(deadline):
                    pytest.fail("unrelated caller's timer was admitted")
            assert signal.getsignal(signal.SIGALRM) is signal.SIG_IGN
            assert signal.getitimer(signal.ITIMER_REAL)[1] == interval
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, original)
    with native_shaping_deadline(deadline):
        assert signal.getitimer(signal.ITIMER_REAL)[0] > 0
    with native_deadline_guard(deadline):
        expired_owner = copy_context()
        owner = signal.getsignal(signal.SIGALRM)
        before, _ = signal.getitimer(signal.ITIMER_REAL)
        with native_shaping_deadline(deadline):
            assert signal.getsignal(signal.SIGALRM) is owner
        with pytest.raises(NativeDeadlineUnavailable):
            with native_deadline_guard(deadline):
                pytest.fail("generic nested admission was allowed")
        for other in (deadline - 1, deadline + 1):
            with pytest.raises(NativeDeadlineUnavailable):
                with native_shaping_deadline(other):
                    pytest.fail("changed timer was admitted")
        assert signal.getsignal(signal.SIGALRM) is owner
        assert 0 < signal.getitimer(signal.ITIMER_REAL)[0] <= before

    def stale() -> None:
        with native_shaping_deadline(deadline):
            pytest.fail("retired probe timer was admitted")

    with pytest.raises(NativeDeadlineUnavailable):
        expired_owner.run(stale)
    # A retained context and reinstalled handler do not restore a retired owner.
    try:
        signal.signal(signal.SIGALRM, owner)
        signal.setitimer(signal.ITIMER_REAL, deadline - time.monotonic())
        with pytest.raises(NativeDeadlineUnavailable):
            expired_owner.run(stale)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, original)
    for duration, interval in ((0, 0), (60, 0), (30, 1)):
        with native_deadline_guard(deadline):
            signal.setitimer(signal.ITIMER_REAL, duration, interval)
            with pytest.raises(NativeDeadlineUnavailable):
                with native_deadline_guard(deadline):
                    pytest.fail("nested admission replaced an existing native owner")
            with pytest.raises(NativeDeadlineUnavailable):
                stale()
    end = time.monotonic() + 0.2
    with pytest.raises(NativeDeadlineExpired):
        with native_deadline_guard(end), native_shaping_deadline(end):
            time.sleep(2)
    assert signal.getsignal(signal.SIGALRM) is original
    assert not any(signal.getitimer(signal.ITIMER_REAL))
