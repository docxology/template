"""Current observer labels, JAR retention and complete reader prerequisites."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from zipfile import ZipFile

import pytest
import yaml

from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.reporting.native_cell_selection import native_cell_directories
from infrastructure.reporting.native_current_artifact_join import _observer_nominations
from infrastructure.reporting.native_current_epub_engine_data import (
    _current_tool_selection,
    _engine_preparations,
    _retain_engine_data,
)
from infrastructure.reporting.native_current_reader_inputs import _freeze_observer_tools
from infrastructure.reporting.native_format_acceptance_contracts import native_environment, original_observer_paths
from infrastructure.reporting.native_mermaid_runtime_selection import NativeMermaidSelection
from infrastructure.reporting.native_office_scope_cohorts import _capability_cases, _dependencies
from infrastructure.reporting.native_oracle_obligation_compiler import _required_formats
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

ROOT = Path(__file__).resolve().parents[3]


def _spec(scope: str, *, cell: bool) -> dict[str, Any]:
    directory, _ = native_cell_directories(Path(scope).name if cell else None)
    return {
        "directory": f"{directory}/{scope}",
        "observer_tools": {
            "epubcheck_jar": "/original/epubcheck.jar",
            "java_executable": "/original/bin/java",
            "frozen_epub_engine": f"{directory}/epubcheck-engine",
        },
    }


def _tools(spec: dict[str, Any], scope: str, root: Path) -> dict[str, Path | None]:
    return _current_tool_selection(
        scope, spec, root, epubcheck_jar=root / "tools/epubcheck.jar", java_executable=root / "bin/java"
    )


def test_office_capabilities_follow_their_own_packages_and_engine_trees(tmp_path: Path) -> None:
    reader = SnapshotReader(ROOT)
    cases = [
        case for scope in PUBLIC_PROJECT_NAMES for case in _capability_cases(scope, _required_formats(scope, reader))
    ]
    owners = ("templates/template_code_project", "templates/template_textbook")
    assert sorted(cases) == [(scope, kind, "office-cell", None) for scope in owners for kind in ("docx", "epub")]
    assert reader.unchanged()
    selection = NativeMermaidSelection(*(tmp_path / name for name in ("package", "dependencies", "node", "chrome")))
    original, current = tmp_path / "original", tmp_path / "current"
    for scope in owners:
        with pytest.raises(ValueError, match="both Office"):
            _capability_cases(scope, ("docx",))
        spec = _spec(scope, cell=True)
        first = original_observer_paths(original, spec)
        second = _observer_nominations(spec, current, _tools(spec, scope, current))
        for root, tools in ((original, first), (current, second)):
            child = _dependencies(selection, (), tmp_path / "site", tmp_path / "wheel", tools).observation()
            assert child["epubcheck_jar"] == str(tools["epubcheck_jar"])
            assert child["java_executable"] == str(tools["java_executable"])
            assert child["frozen_epub_engine"] == str(root / spec["observer_tools"]["frozen_epub_engine"])
        assert all(first[name] != second[name] for name in first)


def test_current_cell_nominations_remain_distinct_across_the_complete_roster(tmp_path: Path) -> None:
    specs = {scope: _spec(scope, cell=True) for scope in PUBLIC_PROJECT_NAMES}
    tools = {scope: _tools(spec, scope, tmp_path) for scope, spec in specs.items()}
    held = _freeze_observer_tools(tools, set(specs))
    first, second, *_ = specs
    tools[first]["frozen_epub_engine"] = None
    tools.pop(second)
    for scope, spec in specs.items():
        assert _observer_nominations(spec, tmp_path, held[scope]) == held[scope]
    assert len({entry["frozen_epub_engine"] for entry in held.values()}) == len(specs)
    with pytest.raises(ValueError, match="exactly the nominated scopes"):
        _freeze_observer_tools(tools, set(specs))
    with pytest.raises(ValueError, match="exact confined frozen DATA"):
        _observer_nominations(specs[first], tmp_path, held[second])
    specs[first]["observer_tools"]["frozen_epub_engine"] = specs[second]["observer_tools"]["frozen_epub_engine"]
    with pytest.raises(ValueError, match="different Original directory"):
        _tools(specs[first], first, tmp_path)


def test_current_engine_sharing_requires_one_original_run_and_a_real_epub_scope(tmp_path: Path) -> None:
    first, second, third, *_ = PUBLIC_PROJECT_NAMES
    formats = {first: ("pdf",), second: ("epub",), third: ("html", "epub")}
    runs = dict.fromkeys(formats, "a" * 32)
    shared = {scope: _tools(_spec(scope, cell=False), scope, tmp_path) for scope in formats}
    assert _engine_preparations(shared, runs, formats) == (second,)
    runs[first] = "b" * 32
    with pytest.raises(ValueError, match="Distinct Original runs"):
        _engine_preparations(shared, runs, formats)
    cells = {scope: _tools(_spec(scope, cell=True), scope, tmp_path) for scope in formats}
    assert _engine_preparations(cells, runs, formats) == (second, third)
    runs.pop(third)
    with pytest.raises(ValueError, match="exact hosted Original selection"):
        _engine_preparations(cells, runs, formats)


def test_absent_or_unpaired_observer_tools_never_gain_a_frozen_engine(tmp_path: Path) -> None:
    scope = PUBLIC_PROJECT_NAMES[0]
    spec = _spec(scope, cell=True)
    with pytest.raises(ValueError, match="pair/absence"):
        _current_tool_selection(scope, spec, tmp_path, epubcheck_jar=None, java_executable=tmp_path / "java")
    spec.pop("observer_tools")
    tools = _current_tool_selection(scope, spec, tmp_path, epubcheck_jar=None, java_executable=None)
    assert _observer_nominations(spec, tmp_path, tools) == dict.fromkeys(
        ("epubcheck_jar", "java_executable", "frozen_epub_engine")
    )


def test_current_cells_retain_real_jar_bytes_and_refuse_stale_or_shared_targets(tmp_path: Path) -> None:
    # Data-only file closure. No process, native owner or Java execution is inferred.
    original, current, bundle = (tmp_path / name for name in ("original", "current", "bundle"))
    for directory in (original, current, bundle):
        directory.mkdir()
    files = []
    for name in ("epubcheck.jar", "lib/dependency.jar"):
        jar = bundle / name
        jar.parent.mkdir(exist_ok=True)
        with ZipFile(jar, "w") as archive:
            archive.writestr("META-INF/MANIFEST.MF", "Manifest-Version: 1.0\n")
            archive.writestr("fixture.txt", name)
        files.append(
            {
                "category": "epubcheck-bundle",
                "path": name,
                "sha256": hashlib.sha256(jar.read_bytes()).hexdigest(),
                "bytes": jar.stat().st_size,
            }
        )
    engine = {
        "schema_version": "template-native-epubcheck-engine-v1",
        "java": str(bundle / "bin/java"),
        "jar": str(bundle / "epubcheck.jar"),
        "files": files,
    }
    deadline = time.monotonic() + 30
    for scope in PUBLIC_PROJECT_NAMES[:2]:
        label = _spec(scope, cell=True)["observer_tools"]["frozen_epub_engine"]
        bindings = []
        for file in files:
            name = str(file["path"])
            target = original / label / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((bundle / name).read_bytes())
            bindings.append({"path": f"{label}/{name}", "sha256": file["sha256"]})
        observations = [{"engine": engine, "consumed_jars": bindings} for _ in range(2)]
        jar = original / label / "lib/dependency.jar"
        before = jar.read_bytes()
        jar.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
        with pytest.raises(ValueError, match="Original frozen EPUBCheck JAR changed"):
            _retain_engine_data(
                SnapshotReader(original), SnapshotReader(current), label, engine, observations, deadline=deadline
            )
        assert not (current / label).exists()
        jar.write_bytes(before)
        reader = SnapshotReader(current)
        _retain_engine_data(SnapshotReader(original), reader, label, engine, observations, deadline=deadline)
        assert reader.unchanged()
        assert (current / label / "lib/dependency.jar").read_bytes() == before
        with pytest.raises(ValueError, match="one fresh target"):
            _retain_engine_data(SnapshotReader(original), reader, label, engine, observations, deadline=deadline)


def test_reader_has_the_original_live_prerequisites_and_releases_its_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = yaml.safe_load((ROOT / ".github/workflows/platform-required-acceptance.yml").read_text())["jobs"]
    original, complete = (jobs[name]["steps"] for name in ("native-original-cell", "complete"))
    reader = next(i for i, step in enumerate(complete) if step.get("id") == "reader")
    for action in ("setup-native-installed-readiness", "reclaim-native-runner-capacity", "setup-acceptance-model"):
        (step,) = [s for s in complete[:reader] if s.get("uses") == f"./.github/actions/{action}"]
        assert "if" not in step
    (image,) = [s for s in complete[:reader] if "SIA_SANDBOX_IMAGE" in s.get("env", {})]
    (selected,) = [s for s in original if "SIA_SANDBOX_IMAGE" in s.get("env", {})]
    assert image["env"] == selected["env"] and image["run"] == selected["run"] and "if" not in image
    (cleanup,) = [s for s in original if "daemon-cleanup.json" in s.get("run", "")]
    assert complete[reader + 1]["if"] == "always()" and complete[reader + 1]["run"] == cleanup["run"]
    names = ("TEMPLATE_AUTOSCIENTISTS_MODEL", "TEMPLATE_SIA_TEST_IMAGE")
    values = ("smollm2:1.7b", "sha256:" + "3" * 64)
    for key, value in zip(names, values, strict=True):
        monkeypatch.setenv(key, value)
    command = "import json,os,sys;print(json.dumps([os.environ[name] for name in sys.argv[1:]]))"
    observed = subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", command, *names],
        env=native_environment(ROOT, Path(sys.executable), tmp_path),
        text=True,
        timeout=10,
    )
    assert json.loads(observed) == list(values)
