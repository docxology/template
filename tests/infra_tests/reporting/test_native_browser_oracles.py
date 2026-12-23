"""Real browser controls; no synthetic DOM or replacement process providers."""

from __future__ import annotations

import time
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.reporting.native_format_acceptance_checks import (
    NativeToolUnavailable,
)
from infrastructure.reporting.native_format_observer_dispatch import (
    _chrome as native_chrome,
)
from infrastructure.reporting.native_format_browser_oracles import (
    BROWSER_CONTROL_CODES,
    require_browser_control_result,
)
from tests.infra_tests.reporting._audited_browser_child import audited_browser_control


def _chrome() -> str:
    try:
        return native_chrome(build_bounded_env())
    except NativeToolUnavailable as error:
        pytest.fail(str(error))


def test_configured_native_browser_preserves_actual_selection_and_refuses_missing_files(
    tmp_path: Path,
) -> None:
    actual = Path(_chrome())
    assert native_chrome({"CHROME_EXECUTABLE_PATH": str(actual), "PATH": str(tmp_path)}) == str(actual)
    # Exercise the actual ambient environment in a separate interpreter. Native
    # admission removes this legacy TeX font route, while the explicitly prepared
    # browser selection survives the same bounded environment construction.
    script = (
        "import os,pathlib,sys\n"
        "sys.path.insert(0,sys.argv[1])\n"
        "from infrastructure.core.execution_boundary import build_bounded_env\n"
        "from infrastructure.reporting.native_format_acceptance_contracts import native_environment\n"
        "from infrastructure.reporting.native_format_observer_dispatch import _chrome\n"
        "assert build_bounded_env()['TTFONTS']==sys.argv[4]\n"
        "env=native_environment(pathlib.Path(sys.argv[1]),pathlib.Path(sys.executable),pathlib.Path(sys.argv[2]))\n"
        "assert 'TTFONTS' not in env\n"
        "assert env['CHROME_EXECUTABLE_PATH']==sys.argv[3] and _chrome(env)==sys.argv[3]\n"
    )
    root = Path(__file__).resolve().parents[3]
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(root), str(tmp_path), str(actual), str(tmp_path / "ambient-fonts")],
        cwd=tmp_path,
        env={**build_bounded_env(), "TTFONTS": str(tmp_path / "ambient-fonts"), "CHROME_EXECUTABLE_PATH": str(actual)},
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    ordinary = tmp_path / "ordinary-file"
    ordinary.write_text("not an executable browser")
    for invalid in (tmp_path / "missing", tmp_path, ordinary, Path("relative-browser")):
        with pytest.raises(NativeToolUnavailable, match="actual executable file"):
            native_chrome({"CHROME_EXECUTABLE_PATH": str(invalid), "PATH": str(tmp_path)})


def test_unaudited_parent_cannot_hold_html_child_custody(tmp_path: Path) -> None:
    """Keep the negative parent unaudited even inside the audited Root worker."""
    directory = tmp_path / "output" / "readiness" / "evidence"
    directory.mkdir(mode=0o700, parents=True)
    script = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from infrastructure.core.execution_boundary import build_bounded_env
from infrastructure.reporting.native_format_browser_oracles import (
    audit_browser_html, browser_control_bytes, browser_control_contract,
)
try:
    audit_browser_html(
        Path.cwd(), Path(sys.argv[2]), browser_control_bytes("baseline"), browser_control_contract(),
        chrome=sys.argv[3], env=build_bounded_env(), deadline=time.monotonic() + 30, run_id="c" * 32,
    )
except ValueError as error:
    if "actually preimport-audited SDK package" not in str(error):
        raise
else:
    raise AssertionError("unaudited parent launched a browser control")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(Path(__file__).resolve().parents[3]), str(directory), _chrome()],
        cwd=tmp_path,
        env=build_bounded_env(),
        capture_output=True,
        text=True,
        timeout=40,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert not list(directory.glob("browser-result-*"))


@pytest.mark.timeout(180)
def test_browser_per_node_paint_across_viewports(tmp_path: Path) -> None:
    """A long document must not reflow between native DOM and painted pixels."""
    from infrastructure.rendering._web_font_assets import source_web_font_script
    from infrastructure.reporting import native_format_browser_driver as driver
    from infrastructure.reporting.native_format_browser_oracles import (
        OBSERVER_SCRIPT,
        _browser_tokens,
        inspect_browser_pixels,
    )
    from infrastructure.reporting.native_format_html_browser_extensions import extend_browser_observer_script

    root = tmp_path / "assets"
    root.mkdir()
    source = root / "test.html"
    source.write_text(
        '<!doctype html><meta charset="utf-8"><style>'
        'body{font:20px "Liberation Serif";max-width:32em;margin:0 auto}'
        'code{font:20px "Liberation Mono"}p{margin:2em 1em}</style>'
        + source_web_font_script()
        + "<p>Results after <code>Step</code>s with <strong>changes</strong> of −2 mV.</p>" * 24
    )
    script = tmp_path / "observer.js"
    extended = extend_browser_observer_script(OBSERVER_SCRIPT)
    script.write_text(extended.removeprefix("\n<script>\n").removesuffix("\n</script>\n"))
    chrome = Path(native_chrome(build_bounded_env()))
    deadline = time.monotonic() + 165
    for width in (390, 1280):
        output = tmp_path / f"result-{width}.json"
        result = driver.observe(
            chrome,
            source,
            tmp_path / f"profile-{width}",
            width,
            output,
            deadline=deadline,
            observer_script=script,
            asset_root=root,
            platform_font_observer=Path(driver.__file__).with_name("native_format_html_platform_font_dom.py"),
        )
        dom = result["dom"]
        from infrastructure.reporting.native_format_browser_runtime import checked_paint_images

        assert (
            checked_paint_images(result["paint_images"], result["runtime_observation_before"], result["browser_sha256"])
            == dom["paint_runtime"]
        )
        rows = dom["text"]
        assert dom["height"] > 900 and dom["scroll_width"] == width and len(rows) == 120
        tokens, owners = _browser_tokens(rows)
        assert tokens.count("Steps") == tokens.count("−") == 24
        assert owners[tokens.index("Steps")] == [1, 2]
        assert [f["postScriptName"] for row in rows[:5] for f in row["platform_fonts"]] == [
            "LiberationSerif",
            "LiberationMono",
            "LiberationSerif",
            "LiberationSerif-Bold",
            "LiberationSerif",
        ]
        pixels = inspect_browser_pixels(dom, output.with_suffix(".png").read_bytes(), list(range(len(rows))))
        assert not pixels["findings"], pixels["findings"][:3]


@pytest.mark.timeout(240)
@pytest.mark.parametrize("name", tuple(BROWSER_CONTROL_CODES))
def test_valid_native_browser_control(tmp_path: Path, name: str) -> None:
    # The HTML parent custodian requires an interpreter that installed the
    # executed-bytecode audit before importing the SDK, as trusted launchers do.
    directory = tmp_path / "output" / "readiness" / "evidence"
    directory.mkdir(mode=0o700, parents=True)
    observed = audited_browser_control(
        tmp_path,
        directory,
        name,
        workspace=tmp_path / "audited-child",
        deadline=time.monotonic() + 120,
        run_id="c" * 32,
    )
    from infrastructure.reporting.native_format_observer_outcome import native_observer_outcome

    assert require_browser_control_result(name, observed) == (0 if name == "baseline" else 1)
    outcome = native_observer_outcome({"format": "html", "observation": observed})
    assert outcome["findings"] == [finding for v in observed["viewports"] for finding in v["findings"]]
    assert outcome["status"] == ("pass" if name == "baseline" else "fail")
    incomplete = dict(observed)
    del incomplete["findings"]
    with pytest.raises(ValueError, match="aggregate differs"):
        require_browser_control_result(name, incomplete)
    for altered in (dict(observed, blockers=["unsupported"]), dict(observed, status="blocked")):
        with pytest.raises(ValueError, match="unexpected blockers or status"):
            require_browser_control_result(name, altered)
    assert all(item["screenshot"]["height_px"] >= item["dom"]["height"] for item in observed["viewports"])


@pytest.mark.timeout(30)
@pytest.mark.parametrize("publish_complete", [True, False])
def test_actual_endpoint_partial_write_waits_for_complete_publication(tmp_path: Path, publish_complete: bool) -> None:
    """A genuine child publishes an empty then partial endpoint; no process provider replacement."""
    from infrastructure.reporting.native_format_browser_driver import _browser_endpoint

    endpoint = tmp_path / "DevToolsActivePort"
    ready = tmp_path / "created-empty-endpoint"
    release = tmp_path / "publish-complete-endpoint"
    program = (
        "from pathlib import Path; import sys,time\n"
        "endpoint,ready,release=map(Path,sys.argv[1:])\n"
        "endpoint.write_text(''); ready.write_text('ready')\n"
        "deadline=time.monotonic()+10\n"
        "while not release.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
        "endpoint.write_text('12345\\n'); time.sleep(.1)\n"
        "endpoint.write_text('12345\\n/devtools/browser/owned-control')\n"
        "time.sleep(10)\n"
    )
    child = subprocess.Popen([sys.executable, "-I", "-c", program, str(endpoint), str(ready), str(release)])
    try:
        startup = time.monotonic() + 10
        while not ready.exists():
            assert child.poll() is None and time.monotonic() < startup
            time.sleep(0.01)
        assert endpoint.read_bytes() == b""
        if publish_complete:
            release.write_text("publish")
            assert _browser_endpoint(endpoint, child, time.monotonic() + 5) == (
                12345,
                "/devtools/browser/owned-control",
            )
        else:
            started = time.monotonic()
            with pytest.raises(TimeoutError, match="original deadline") as expired:
                _browser_endpoint(endpoint, child, started + 0.2)
            assert "signed exit" not in str(expired.value)
            assert time.monotonic() - started < 2
            assert endpoint.read_bytes() == b"" and child.poll() is None
    finally:
        child.terminate()
        child.wait(timeout=5)


@pytest.mark.timeout(30)
@pytest.mark.parametrize("outcome", ["nonzero", "signal", "zero"])
def test_actual_endpoint_early_signed_exit_retains_bounded_owned_stderr(tmp_path: Path, outcome: str) -> None:
    """Actual OS exits and actual private-file IO; no browser/process replacement."""
    from infrastructure.reporting.native_format_browser_driver import _browser_endpoint

    endpoint = tmp_path / "DevToolsActivePort"
    program = (
        "import os,signal,sys\n"
        "sys.stderr.write('excluded-startup-prefix'+('x'*5000)+'original-startup-diagnostic');sys.stderr.flush()\n"
        "if sys.argv[1]=='signal': os.kill(os.getpid(),signal.SIGTERM)\n"
        "os._exit(17 if sys.argv[1]=='nonzero' else 0)\n"
    )
    expected = -signal.SIGTERM if outcome == "signal" else (17 if outcome == "nonzero" else 0)
    with (tmp_path / "actual-startup.stderr").open("xb+") as stderr:
        child = subprocess.Popen([sys.executable, "-I", "-c", program, outcome], stderr=stderr)
        try:
            with pytest.raises(RuntimeError, match=f"original signed exit={expected}") as failed:
                _browser_endpoint(endpoint, child, time.monotonic() + 10, stderr_fd=stderr.fileno())
            assert child.wait(timeout=5) == expected
            diagnostic = str(failed.value)
            assert "original-startup-diagnostic" in diagnostic
            assert "excluded-startup-prefix" not in diagnostic
            assert len(diagnostic) < 2200
            assert not endpoint.exists()
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
