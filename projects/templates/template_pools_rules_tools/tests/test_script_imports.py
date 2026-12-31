"""Exercise each numbered script outside pytest's configured import path."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
PROBE = """
import runpy
import sys
from pathlib import Path

script = Path(sys.argv[1])
source = script.parents[1] / "src"
sys.path = [path for path in sys.path if Path(path).resolve() != source]
runpy.run_path(str(script))
assert str(source) in sys.path
import template_pools_rules_tools

assert Path(template_pools_rules_tools.__file__).resolve() == (
    source / "template_pools_rules_tools" / "__init__.py"
)
"""


@pytest.mark.parametrize(
    "script",
    [
        "01_validate_sources.py",
        "02_run_integration.py",
        "03_generate_manuscript.py",
        "04_validate_strong_rules.py",
        "05_generate_figures.py",
    ],
)
def test_numbered_stage_loads_local_package(script: str, tmp_path: Path) -> None:
    """Import the real stage without running its output-producing main function."""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", PROBE, str(PROJECT / "scripts" / script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
