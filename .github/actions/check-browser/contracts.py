"""Every standalone CI probe must select the job that actually runs it."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from infrastructure.core.testing.ci_infra import infrastructure_selection_fields

ROOT = Path(__file__).resolve().parents[3]


def test_probe_only_edit_selects_its_own_contract() -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_bytes())["jobs"]
    probes = set()
    for job in jobs.values():
        for step in job.get("steps", []):
            paths = re.findall(r"\.github/actions/check-browser/\w+\.py\b", step.get("run", ""))
            if not paths:
                continue
            condition = re.fullmatch(r"matrix\.module == '([^']+)'", step["if"])
            assert condition, paths
            for path in paths:
                assert path not in probes
                probes.add(path)
                selection = infrastructure_selection_fields(ROOT, (path,), full=False)
                assert condition[1] in selection["contract_modules"], path
    assert Path(__file__).resolve().relative_to(ROOT).as_posix() in probes
