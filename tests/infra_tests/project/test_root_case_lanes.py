"""Actual source-owned Root lane controls, independent of complete platform acceptance."""

from __future__ import annotations

import copy
import json
import os
import signal
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

from infrastructure.project.public_acceptance_case_policy import POLICY_SCHEMA
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.project.public_root_case_admission import PREREQUISITE_SCHEMA, admit_plan, load_policy
from infrastructure.project.public_root_case_census import produce_root_census
from infrastructure.project.public_root_lane_contract import lane_command, write
from infrastructure.project.public_root_lane_producer import coordinator_command, produce_root_lane
from infrastructure.project.public_root_lane_readback import read_lane
from infrastructure.project.public_root_lane_diagnostics import read_output, read_reports
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

pytestmark = pytest.mark.timeout(1200)


def _epoch_call(function: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    names = ("SOURCE_DATE_EPOCH", "TEMPLATE_BUILD_EPOCH_SOURCE")
    original = {name: os.environ.get(name) for name in names}
    try:
        os.environ.update(SOURCE_DATE_EPOCH="0", TEMPLATE_BUILD_EPOCH_SOURCE="explicit-owned-control")
        return function(*args, **kwargs)
    finally:
        for name, value in original.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _genuine_lane_root(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any]]:
    root = tmp_path_factory.mktemp("actual-root-lanes").resolve()
    (root / "tests").mkdir()
    (root / "infrastructure/config").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname="owned-root-lane-control"\nversion="0.1.0"\nrequires-python=">=3.12"\n'
        '[tool.pytest.ini_options]\naddopts=[]\nmarkers=["requires_ollama: explicit local-model obligation",'
        '"external_fixture: independent owned external DATA"]\n'
        '[tool.coverage.run]\nbranch=true\nsource=["infrastructure"]\n',
        encoding="utf-8",
    )
    (root / "tests/conftest.py").write_text(
        "from pathlib import Path\nimport pytest,json\n"
        "@pytest.fixture(autouse=True)\ndef owned_fixture():\n"
        "    root=Path(__file__).parents[1]; events=root/'output/readiness/events.txt'\n"
        "    with events.open('a') as stream: stream.write('setup\\n')\n"
        "    yield\n"
        "    action=root/'output/readiness/action.json'\n"
        "    value=json.loads(action.read_text()) if action.exists() else None\n"
        "    with events.open('a') as stream: stream.write('teardown\\n')\n"
        "    if value=='teardown-failure': raise ValueError('actual own teardown failure')\n",
        encoding="utf-8",
    )
    (root / "tests/test_owned.py").write_text(
        "from pathlib import Path\nimport os,json,pytest,shutil,signal,subprocess,sys,time\n"
        "@pytest.mark.parametrize('number',[1,2],ids=['one','two'])\n"
        "def test_core(number,request):\n"
        "    root=Path(__file__).parents[1]; action=root/'output/readiness/action.json'\n"
        "    value=json.loads(action.read_text()) if action.exists() else None\n"
        "    with (root/'output/readiness/events.txt').open('a') as stream: stream.write('call\\n')\n"
        "    if isinstance(value,int):\n"
        "        with request.getfixturevalue('capfd').disabled():\n"
        "            print('ORIGINAL HARD EXIT STDOUT',flush=True)\n"
        "            print('ORIGINAL HARD EXIT STDERR',file=sys.stderr,flush=True)\n"
        "            os._exit(value)\n"
        "    if value=='call-skip': pytest.skip('actual own unexpected skip')\n"
        "    if isinstance(value,dict) and value.get('case') in {'detached-timeout','detached-interrupt'}:\n"
        "        startup=root/'output/readiness/descendant-startup.json'\n"
        "        escaped=root/'output/readiness/descendant-escaped'\n"
        "        token=value['token']\n"
        '        child=("import os,sys,json,time;from pathlib import Path;"\n'
        "               \"Path(sys.argv[1]).write_text(json.dumps({'pid':os.getpid(),'token':sys.argv[3],\"\n"
        "               \"'started_ns':time.monotonic_ns()}));time.sleep(900);\"\n"
        "               \"Path(sys.argv[2]).write_text('escaped')\")\n"
        "        subprocess.Popen([sys.executable,'-I','-B','-c',child,str(startup),str(escaped),token],\n"
        "                         start_new_session=True)\n"
        "        (root/'output/readiness/actual-case-reached').write_text(token)\n"
        "        while not (root/'output/readiness/descendant-live-ack').exists(): time.sleep(.01)\n"
        "        if value['case']=='detached-interrupt': os.kill(os.getpid(),signal.SIGINT)\n"
        "        time.sleep(900)\n"
        "    if value=='case-deadline':\n"
        "        (root/'output/readiness/case-deadline-reached').write_text('actual case timer')\n"
        "        time.sleep(5)\n"
        "    if value=='manual-timeout':\n"
        "        import pytest_timeout\n"
        "        pytest_timeout.timeout_sigalrm(request.node,pytest_timeout._get_item_settings(request.node))\n"
        "    if value=='timeout-message': pytest.fail('Timeout (> 1.0s) from pytest-timeout.')\n"
        "    if number==1 and isinstance(value,dict) and value.get('case')=='coverage-leaf':\n"
        "        Path(value['target']).symlink_to(Path(value['external']))\n"
        "    if number==1 and isinstance(value,dict) and value.get('case')=='coverage-ancestor':\n"
        "        target=Path(value['target']); target.rename(target.with_name(target.name+'-owned-before-link'))\n"
        "        target.symlink_to(Path(value['external']),target_is_directory=True)\n"
        "    if number==1 and isinstance(value,dict) and value.get('case')=='root-replace':\n"
        "        saved=Path(value['saved']); root.rename(saved); shutil.copytree(saved,root)\n"
        "    if value=='source-edit':\n"
        "        source=Path(__file__); source.write_bytes(source.read_bytes()+b'\\n# owned source edit\\n')\n"
        "    assert number>0\n"
        "@pytest.mark.external_fixture\n@pytest.mark.parametrize('number',[1,2,3,4])\n"
        "def test_external(number,request):\n"
        "    root=Path(__file__).parents[1]\n"
        "    configuration=Path(os.environ['TEMPLATE_OWNED_EXTERNAL_CONFIGURATION'])\n"
        "    assert json.loads(configuration.read_text())=={'root':str(root)}\n"
        "    directory=root/'output/readiness/external-overlap'\n"
        "    directory.mkdir(exist_ok=True)\n"
        "    pending=directory/(str(number)+'.pending')\n"
        "    with pending.open('x') as stream: json.dump({'pid':os.getpid()},stream)\n"
        "    assert not (directory/str(number)).exists()\n"
        "    pending.rename(directory/str(number))\n"
        "    if number in (1,2):\n"
        "        peer=directory/str(3-number); limit=time.monotonic()+45\n"
        "        while not peer.exists() and time.monotonic()<limit: time.sleep(.01)\n"
        "        assert peer.exists(),'independent owned chunk never reached its actual case'\n"
        "        actual=json.loads(peer.read_text())['pid']; assert actual!=os.getpid()\n"
        "        os.kill(actual,0)\n"
        "        (directory/('observed-'+str(number))).write_text(str(actual))\n"
        "        peer_observed=directory/('observed-'+str(3-number))\n"
        "        while not peer_observed.exists() and time.monotonic()<limit: time.sleep(.01)\n"
        "        assert peer_observed.exists(),'peer did not observe both live original processes'\n"
        "    test_core(number,request)\n"
        "@pytest.mark.requires_ollama\nclass TestLive:\n"
        "    def test_model(self):\n"
        "        (Path(__file__).parents[1]/'output/readiness/live-body').write_text('actual live body invoked')\n"
        "        raise AssertionError('required local-model fixture is unavailable in this control')\n",
        encoding="utf-8",
    )
    first = _epoch_call(produce_root_census, root, root / "output/readiness/initial", timeout_seconds=180)
    assert first["exit_code"] == 0, first
    from infrastructure.project.public_root_case_contract import _json

    rows = _json(SnapshotReader(root).read(first["receipt_artifact"]["path"]))["census"]["families"]
    assignments = {
        "tests/test_owned.py::test_core": "core",
        "tests/test_owned.py::test_external": "external-fixture",
        "tests/test_owned.py::TestLive::test_model": "live-unpaid",
    }
    assert {row["id"] for row in rows} == set(assignments)
    policy = {
        "schema_version": POLICY_SCHEMA,
        "runtimes": ["3.14", "3.15"],
        "platforms": ["darwin", "linux"],
        "obligations": [
            {"id": "owned-local-model", "kind": "local-model", "eligibility": None},
            {"id": "owned-external", "kind": "external-fixture", "eligibility": None},
        ],
        "families": [
            {key: row[key] for key in ("id", "members", "source_sha256", "metadata_sha256")}
            | {
                "lane": assignments[row["id"]],
                "obligations": ["owned-local-model"]
                if assignments[row["id"]] == "live-unpaid"
                else ["owned-external"]
                if assignments[row["id"]] == "external-fixture"
                else [],
            }
            for row in rows
        ],
    }
    (root / "infrastructure/config/root-case-policy.json").write_text(json.dumps(policy), encoding="utf-8")
    (root / "infrastructure/config/root-case-prerequisites.json").write_text(
        json.dumps(
            {
                "schema_version": PREREQUISITE_SCHEMA,
                "obligations": [
                    {
                        "id": "owned-local-model",
                        "kind": "local-model",
                        "environment_keys": ["TEMPLATE_OWNED_UNAVAILABLE_MODEL_CONFIGURATION"],
                        "executables": ["python"],
                        "platforms": [],
                    },
                    {
                        "id": "owned-external",
                        "kind": "external-fixture",
                        "environment_keys": ["TEMPLATE_OWNED_EXTERNAL_CONFIGURATION"],
                        "executables": ["python"],
                        "platforms": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    with (root / "pyproject.toml").open("a") as stream:
        stream.write(
            "[tool.template.root_acceptance]\nschema_version=3\n"
            'policy="infrastructure/config/root-case-policy.json"\n'
            'prerequisites="infrastructure/config/root-case-prerequisites.json"\n'
        )
    with pytest.raises(ValueError):
        admit_plan(SnapshotReader(root), first)
    census = _epoch_call(produce_root_census, root, root / "output/readiness/current", timeout_seconds=180)
    assert census["exit_code"] == 0, census
    admission = admit_plan(SnapshotReader(root), census)
    assert set(admission.plan.nodeids) == {
        "tests/test_owned.py::test_core[one]",
        "tests/test_owned.py::test_core[two]",
        *(f"tests/test_owned.py::test_external[{number}]" for number in (1, 2, 3, 4)),
        "tests/test_owned.py::TestLive::test_model",
    }
    assert not (root / "output/readiness/events.txt").exists()
    return root, census


@pytest.fixture(scope="module")
def genuine_lane(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    root, census = _genuine_lane_root(tmp_path_factory)
    bundle = _epoch_call(
        produce_root_lane,
        root,
        root / "output/readiness/core",
        census_bundle=census,
        lane="core",
        timeout_seconds=240,
        test_timeout_seconds=60,
    )
    assert bundle["exit_code"] == 0, bundle
    result = read_lane(SnapshotReader(root), bundle)
    assert result["selected_nodes"] == ["tests/test_owned.py::test_core[one]", "tests/test_owned.py::test_core[two]"]
    assert (root / "output/readiness/events.txt").read_text().splitlines() == ["setup", "call", "teardown"] * 2
    assert not (root / "output/readiness/live-body").exists()
    return root, census, bundle


def test_original_coordinator_retains_safe_diagnostic_on_source_plan_refusal(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    (root / "infrastructure/config").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        "[tool.template.root_acceptance]\nschema_version=3\n"
        'policy="infrastructure/config/root-case-policy.json"\n'
        'prerequisites="infrastructure/config/root-case-prerequisites.json"\n',
        encoding="utf-8",
    )
    (root / "infrastructure/config/root-case-policy.json").write_text("{}", encoding="utf-8")
    directory = root / "output/readiness/refused-coordinator"
    bundle = _epoch_call(
        produce_root_lane,
        root,
        directory,
        census_bundle={},
        lane="core",
        timeout_seconds=60,
    )
    assert bundle == {
        "role": "actual-root-lane",
        "exit_code": 2,
        "coordinator_artifact": bundle["coordinator_artifact"],
        "diagnostic": "Root lane coordinator could not admit the source-owned launch contract or census",
    }
    native = json.loads((root / bundle["coordinator_artifact"]["path"]).read_bytes())
    assert native["original_returncode"] == native["returncode"] == 2
    assert native["bundle_artifact"] is None
    assert not (directory / "lane-process.json").exists()


@pytest.mark.parametrize("action_name", ["complete", "case-deadline", "cancel-removed"])
def test_actual_thread_deadline_composes_with_native_guard_and_refuses_expiry_or_tamper(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], tmp_path: Path, action_name: str
) -> None:
    original_root, _, _ = genuine_lane
    root = tmp_path / "thread-root"
    root.mkdir()
    for name in ("tests", "infrastructure/config"):
        shutil.copytree(original_root / name, root / name)
    shutil.copyfile(original_root / "pyproject.toml", root / "pyproject.toml")
    source = root / "tests/test_owned.py"
    code = source.read_text()
    code = code.replace(
        "@pytest.mark.parametrize('number'",
        "@pytest.mark.timeout(2,method='thread')\n@pytest.mark.parametrize('number'",
        1,
    )
    code = code.replace(
        "    assert number>0\n",
        "    from infrastructure.reporting.native_format_acceptance_contracts import native_deadline_guard\n"
        "    with native_deadline_guard(time.monotonic()+.25):\n"
        "        assert signal.getitimer(signal.ITIMER_REAL)[0]>0\n"
        "    assert signal.getitimer(signal.ITIMER_REAL)[0]==0\n"
        "    if value=='cancel-removed': request.node.cancel_timeout=None\n"
        "    assert number>0\n",
        1,
    )
    source.write_text(code)
    first = _epoch_call(produce_root_census, root, root / "output/readiness/first", timeout_seconds=180)
    assert first["exit_code"] == 0, first
    from infrastructure.project.public_root_case_contract import _json

    observed = _json(SnapshotReader(root).read(first["receipt_artifact"]["path"]))["census"]["families"]
    policy_path = root / "infrastructure/config/root-case-policy.json"
    policy = json.loads(policy_path.read_bytes())
    prior = {family["id"]: family for family in policy["families"]}
    assert {family["id"] for family in observed} == set(prior)
    policy["families"] = [
        prior[row["id"]] | {key: row[key] for key in ("members", "source_sha256", "metadata_sha256")}
        for row in observed
    ]
    policy_path.write_text(json.dumps(policy))
    census = _epoch_call(produce_root_census, root, root / "output/readiness/current", timeout_seconds=180)
    assert census["exit_code"] == 0, census
    (root / "output/readiness/action.json").write_text(json.dumps(action_name))
    bundle = _epoch_call(
        produce_root_lane,
        root,
        root / "output/readiness/thread",
        census_bundle=census,
        lane="core",
        timeout_seconds=180,
        test_timeout_seconds=60,
    )
    if action_name == "complete":
        assert bundle["exit_code"] == 0, bundle
        result = read_lane(SnapshotReader(root), bundle)
        assert len(result["selected_nodes"]) == 2
    else:
        assert bundle["exit_code"] == 1, bundle
        result = json.loads((root / bundle["result_artifact"]["path"]).read_bytes())
        record = result["records"][0]
        actual = json.loads((root / record["process_artifact"]["path"]).read_bytes())
        assert actual["original_returncode"] == actual["returncode"] == 1
        if action_name == "cancel-removed":
            original = json.loads((root / record["receipt_artifact"]["path"]).read_bytes())
            assert original["original_pytest_exit_code"] == 3
            assert original["exit_code"] == 1
            assert original["bytecode_verified"] is False
            directory = (root / record["process_artifact"]["path"]).parent
            output = read_output(SnapshotReader(root), directory, actual["output_artifact"])
            assert "Root case thread deadline changed or stopped before actual cancellation" in output["stdout"]["text"]
        else:
            assert record.get("receipt_artifact") is None
        assert actual["timed_out"] is False
        assert actual["duration_seconds"] < 30
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)


def test_actual_independent_external_chunks_overlap_and_refuse_rehashed_excess_concurrency(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, census, _ = genuine_lane
    configuration = root / "output/readiness/owned-external-configuration.json"
    configuration.write_text(json.dumps({"root": str(root)}))
    monkeypatch.setenv("TEMPLATE_OWNED_EXTERNAL_CONFIGURATION", str(configuration))
    bundle = _epoch_call(
        produce_root_lane,
        root,
        root / "output/readiness/external-parallel",
        census_bundle=census,
        lane="external-fixture",
        mode="live",
        timeout_seconds=240,
        test_timeout_seconds=60,
    )
    assert bundle["exit_code"] == 0, bundle
    result = read_lane(SnapshotReader(root), bundle)
    assert result["selected_nodes"] == [f"tests/test_owned.py::test_external[{number}]" for number in (1, 2, 3, 4)]
    overlap = root / "output/readiness/external-overlap"
    first, second = (json.loads((overlap / str(number)).read_text())["pid"] for number in (1, 2))
    assert first != second
    assert int((overlap / "observed-1").read_text()) == second
    assert int((overlap / "observed-2").read_text()) == first

    # Rehash the entire original DATA chain. Successful phases/custody cannot
    # authorize more simultaneous children than the Source-owned scheduler.
    import math

    original_bundle = copy.deepcopy(bundle)
    paths = {key: root / bundle[key + "_artifact"]["path"] for key in ("result", "process", "coordinator")}
    original = {path: path.read_bytes() for path in paths.values()}
    process, outer = (json.loads(paths[key].read_bytes()) for key in ("process", "coordinator"))
    outer_bundle_path = root / outer["bundle_artifact"]["path"]
    original[outer_bundle_path] = outer_bundle_path.read_bytes()
    natives = []
    for record in result["records"]:
        path = root / record["process_artifact"]["path"]
        original[path] = path.read_bytes()
        natives.append((record, path, json.loads(original[path])))
    launch = min(native["launch_offset_seconds"] for _, _, native in natives)
    duration = min(native["duration_seconds"] for _, _, native in natives)
    spec = json.loads((root / bundle["spec_artifact"]["path"]).read_bytes())
    try:
        for record, path, native in natives:
            native.update(
                launch_offset_seconds=launch,
                finish_offset_seconds=launch + duration,
                remaining_budget_seconds=math.floor(spec["timeout_seconds"] - launch),
            )
            native["duration_seconds"] = native["finish_offset_seconds"] - launch
            record["process_artifact"] = write_json(root, path, native)
        bundle["result_artifact"] = write_json(root, paths["result"], result)
        process["result_artifact"] = bundle["result_artifact"]
        bundle["process_artifact"] = write_json(root, paths["process"], process)
        outer["bundle_artifact"] = write_json(
            root, outer_bundle_path, {key: value for key, value in bundle.items() if key != "coordinator_artifact"}
        )
        bundle["coordinator_artifact"] = write_json(root, paths["coordinator"], outer)
        with pytest.raises(ValueError, match="source-owned concurrency"):
            read_lane(SnapshotReader(root), bundle)
    finally:
        for path, body in original.items():
            path.write_bytes(body)
    assert read_lane(SnapshotReader(root), original_bundle)["exit_code"] == 0

    action = root / "output/readiness/action.json"
    try:
        shutil.rmtree(overlap)
        action.write_text(json.dumps(7))
        failed = _epoch_call(
            produce_root_lane,
            root,
            root / "output/readiness/external-parallel-hard-exit",
            census_bundle=census,
            lane="external-fixture",
            mode="live",
            timeout_seconds=240,
            test_timeout_seconds=60,
        )
        assert failed["exit_code"] == 1, failed
        incomplete = json.loads((root / failed["result_artifact"]["path"]).read_bytes())
        assert [record["index"] for record in incomplete["records"]] == [0, 1]
        for record in incomplete["records"]:
            native = json.loads((root / record["process_artifact"]["path"]).read_bytes())
            assert native["original_returncode"] == native["returncode"] == 7
            assert native["timed_out"] is native["custody_refused"] is False
            assert native["command_error"] == ""
            assert record["receipt_artifact"] is None
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), failed)
    finally:
        action.unlink(missing_ok=True)


def test_actual_source_owned_core_selection_and_all_original_phases(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    root, _, bundle = genuine_lane
    result = read_lane(SnapshotReader(root), bundle)
    for record in result["records"]:
        native = json.loads((root / record["process_artifact"]["path"]).read_bytes())
        actual = json.loads((root / record["receipt_artifact"]["path"]).read_bytes())
        assert native["returncode"] == native["original_returncode"] == 0
        assert native["timed_out"] is native["custody_refused"] is False
        assert actual["bytecode_verified"] is True and actual["interrupted"] is False
        assert actual["original_pytest_exit_code"] == actual["exit_code"] == 0
        directory = (root / record["process_artifact"]["path"]).parent
        assert read_output(SnapshotReader(root), directory, native["output_artifact"])["stdout"]["captured_bytes"] > 0
        assert read_reports(SnapshotReader(root), directory, actual["diagnostics_artifact"])["reports"] == []


@pytest.mark.parametrize("mode", ["core", "live"])
def test_required_live_lane_stays_blocked_without_execution(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], mode: str
) -> None:
    root, census, _ = genuine_lane
    assert "TEMPLATE_OWNED_UNAVAILABLE_MODEL_CONFIGURATION" not in os.environ
    before = (root / "output/readiness/events.txt").read_bytes()
    bundle = _epoch_call(
        produce_root_lane,
        root,
        root / ("output/readiness/blocked-" + mode),
        census_bundle=census,
        lane="live-unpaid",
        mode=mode,
        timeout_seconds=180,
    )
    assert bundle["exit_code"] == 75, bundle
    assert (root / "output/readiness/events.txt").read_bytes() == before
    assert not (root / "output/readiness/live-body").exists()
    with pytest.raises(ValueError):
        read_lane(SnapshotReader(root), bundle)


@pytest.mark.parametrize("original_exit", [0, 2, 7])
def test_real_case_exit_without_receipt_cannot_pass(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], original_exit: int
) -> None:
    root, census, _ = genuine_lane
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps(original_exit), encoding="utf-8")
        bundle = _epoch_call(
            produce_root_lane,
            root,
            root / f"output/readiness/native-exit-{original_exit}",
            census_bundle=census,
            lane="core",
            timeout_seconds=180,
        )
        assert bundle["exit_code"] == 1, bundle
        result = json.loads((root / bundle["result_artifact"]["path"]).read_bytes())
        record = result["records"][0]
        actual = json.loads((root / result["records"][0]["process_artifact"]["path"]).read_bytes())
        output = read_output(
            SnapshotReader(root), (root / record["process_artifact"]["path"]).parent, actual["output_artifact"]
        )
        assert "ORIGINAL HARD EXIT STDOUT" in output["stdout"]["text"]
        assert "ORIGINAL HARD EXIT STDERR" in output["stderr"]["text"]
        assert actual["original_returncode"] == original_exit
        assert actual["receipt_artifact"] is None
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        action.unlink(missing_ok=True)


@pytest.mark.parametrize("action_name", ["call-skip", "teardown-failure", "source-edit"])
def test_actual_skip_teardown_or_concurrent_source_edit_refuses_success(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], action_name: str
) -> None:
    root, census, _ = genuine_lane
    source = root / "tests/test_owned.py"
    original = source.read_bytes()
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps(action_name), encoding="utf-8")
        bundle = _epoch_call(
            produce_root_lane,
            root,
            root / ("output/readiness/action-" + action_name),
            census_bundle=census,
            lane="core",
            timeout_seconds=180,
        )
        assert bundle["exit_code"] == 1, bundle
        result = json.loads((root / bundle["result_artifact"]["path"]).read_bytes())
        record = result["records"][0]
        actual = json.loads((root / record["receipt_artifact"]["path"]).read_bytes())
        directory = (root / record["receipt_artifact"]["path"]).parent
        diagnostics = read_reports(SnapshotReader(root), directory, actual["diagnostics_artifact"])
        assert diagnostics["reports"] or diagnostics["exception"] is not None
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        action.unlink(missing_ok=True)
        source.write_bytes(original)


@pytest.mark.parametrize("action_name,expected_code", [("detached-timeout", 124), ("detached-interrupt", 130)])
def test_actual_lane_deadline_or_interruption_cleans_launched_detached_child(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], action_name: str, expected_code: int
) -> None:
    root, census, _ = genuine_lane
    whole_seconds = 90
    token = uuid.uuid4().hex
    action = root / "output/readiness/action.json"
    startup = root / "output/readiness/descendant-startup.json"
    reached = root / "output/readiness/actual-case-reached"
    escaped = root / "output/readiness/descendant-escaped"
    acknowledgement = root / "output/readiness/descendant-live-ack"
    live: list[int] = []
    errors: list[str] = []
    stop = threading.Event()
    monitor_deadline = time.monotonic() + whole_seconds + 2

    def native_state(pid: int) -> str | None:
        observed = subprocess.run(
            ["ps", "-ww", "-p", str(pid), "-o", "pid=", "-o", "stat=", "-o", "args="],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if observed.returncode == 1 and observed.stdout == observed.stderr == "":
            return None
        fields = observed.stdout.strip().split(maxsplit=2)
        if observed.returncode != 0 or observed.stderr or len(fields) < 2 or fields[0] != str(pid):
            raise ValueError("native observation did not establish exact owned descendant identity")
        if not fields[1].startswith("Z") and (len(fields) != 3 or token not in fields[2]):
            raise ValueError("native executable descendant differs from the actual owned token")
        return fields[1]

    def monitor_startup() -> None:
        while not stop.is_set() and time.monotonic() < monitor_deadline:
            try:
                actual = json.loads(startup.read_bytes())
                pid = actual["pid"]
                if (
                    type(pid) is not int
                    or pid <= 1
                    or type(actual["started_ns"]) is not int
                    or actual["token"] != token
                ):
                    raise ValueError("actual descendant startup differs from its owned invocation")
                state = native_state(pid)
                if state is not None and not state.startswith("Z"):
                    live.append(pid)
                    acknowledgement.write_text(token, encoding="utf-8")
                    return
            except (FileNotFoundError, json.JSONDecodeError):
                pass
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                errors.append(type(error).__name__)
                return
            stop.wait(0.02)

    monitor = threading.Thread(target=monitor_startup)
    try:
        action.write_text(json.dumps({"case": action_name, "token": token}), encoding="utf-8")
        monitor.start()
        started = time.monotonic()
        bundle = _epoch_call(
            produce_root_lane,
            root,
            root / ("output/readiness/" + action_name),
            census_bundle=census,
            lane="core",
            timeout_seconds=whole_seconds,
            test_timeout_seconds=600,
        )
        stop.set()
        monitor.join(timeout=7)
        assert not monitor.is_alive() and not errors
        assert bundle["exit_code"] == expected_code, bundle
        assert time.monotonic() - started < whole_seconds + 15
        assert reached.read_text() == token, "deadline before actual case call cannot prove descendant cleanup"
        assert live, "native observation must prove the actual detached descendant was executable"
        state = native_state(live[0])
        assert state is None or state.startswith("Z")
        assert not escaped.exists()
        outer = json.loads((root / bundle["coordinator_artifact"]["path"]).read_bytes())
        if expected_code == 124:
            assert outer["timed_out"] is True or outer["returncode"] == 124
        else:
            assert outer["original_returncode"] == outer["returncode"] == 130
            assert outer["timed_out"] is False
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        stop.set()
        if monitor.ident is not None:
            monitor.join(timeout=7)
        if startup.exists():
            actual = json.loads(startup.read_bytes())
            if actual.get("token") == token and type(actual.get("pid")) is int:
                state = native_state(actual["pid"])
                if state is not None and not state.startswith("Z"):
                    try:
                        os.kill(actual["pid"], signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        for path in (action, startup, reached, escaped, acknowledgement):
            path.unlink(missing_ok=True)


@pytest.mark.parametrize(
    "action_name,expected_code", [("case-deadline", 124), ("manual-timeout", 1), ("timeout-message", 1)]
)
def test_actual_case_timer_is_typed_and_early_callback_or_failure_text_is_not_timeout(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], action_name: str, expected_code: int
) -> None:
    root, census, _ = genuine_lane
    action = root / "output/readiness/action.json"
    reached = root / "output/readiness/case-deadline-reached"
    try:
        action.write_text(json.dumps(action_name), encoding="utf-8")
        bundle = _epoch_call(
            produce_root_lane,
            root,
            root / ("output/readiness/" + action_name),
            census_bundle=census,
            lane="core",
            timeout_seconds=180,
            test_timeout_seconds=1 if expected_code == 124 else 60,
        )
        assert bundle["exit_code"] == expected_code, bundle
        result = json.loads((root / bundle["result_artifact"]["path"]).read_bytes())
        actual = json.loads((root / result["records"][0]["receipt_artifact"]["path"]).read_bytes())
        assert actual["original_pytest_exit_code"] == 1
        assert actual["timed_out"] is (expected_code == 124)
        assert actual["exit_code"] == expected_code
        directory = (root / result["records"][0]["receipt_artifact"]["path"]).parent
        diagnostics = read_reports(SnapshotReader(root), directory, actual["diagnostics_artifact"])
        assert diagnostics["reports"] and any(row["outcome"] == "failed" for row in diagnostics["reports"])
        if expected_code == 124:
            assert reached.read_text() == "actual case timer"
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        action.unlink(missing_ok=True)
        reached.unlink(missing_ok=True)


@pytest.mark.parametrize("fault", ["summary-leaf", "chunk-leaf", "chunk-ancestor"])
def test_real_case_cannot_redirect_coverage_evidence_outside_confined_run(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]], tmp_path: Path, fault: str
) -> None:
    root, census, _ = genuine_lane
    directory = root / ("output/readiness/coverage-link-" + fault)
    action = root / "output/readiness/action.json"
    external = tmp_path.resolve() / "invented-outside"
    external.mkdir()
    marker = external / "public-coverage-sentinel"
    original = b"invented public outside evidence must stay identical\n"
    marker.write_bytes(original)
    target = (
        directory / "coverage.json"
        if fault == "summary-leaf"
        else directory / "chunk-0000/coverage-data.json"
        if fault == "chunk-leaf"
        else directory / "chunk-0000"
    )
    try:
        action.write_text(
            json.dumps(
                {
                    "case": "coverage-ancestor" if fault == "chunk-ancestor" else "coverage-leaf",
                    "target": str(target),
                    "external": str(external if fault == "chunk-ancestor" else marker),
                }
            ),
            encoding="utf-8",
        )
        bundle = _epoch_call(produce_root_lane, root, directory, census_bundle=census, lane="core", timeout_seconds=180)
        assert bundle["exit_code"] == 1, bundle
        assert target.is_symlink(), "actual case must create the genuine failing target link"
        assert marker.read_bytes() == original
        assert sorted(path.name for path in external.iterdir()) == [marker.name]
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        action.unlink(missing_ok=True)
        if target.is_symlink():
            target.unlink()
        if fault == "chunk-ancestor":
            saved = target.with_name(target.name + "-owned-before-link")
            if saved.exists():
                saved.rename(target)


def test_real_case_physical_root_replacement_refuses_writes_with_identical_source_bytes(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]],
) -> None:
    from infrastructure.project.public_acceptance_scope import RuntimeScope

    root, census, _ = genuine_lane
    original_source = RuntimeScope(root, "root").source_identity()
    observed = root.stat()
    identity = [observed.st_dev, observed.st_ino]
    saved = root.with_name(root.name + "-original-physical-root")
    action = root / "output/readiness/action.json"
    try:
        action.write_text(json.dumps({"case": "root-replace", "saved": str(saved)}), encoding="utf-8")
        with pytest.raises(ValueError, match="confinement root changed"):
            _epoch_call(
                produce_root_lane,
                root,
                root / "output/readiness/root-replace",
                census_bundle=census,
                lane="core",
                timeout_seconds=180,
            )
        assert saved.is_dir(), "actual owned case must replace its physical Root"
        assert RuntimeScope(root, "root").source_identity() == original_source
        current = root.stat()
        assert [current.st_dev, current.st_ino] != identity
        with pytest.raises(ValueError, match="confinement root changed"):
            write(
                root,
                root / "output/readiness/root-replace/forbidden-new-root.json",
                {"invented_public_marker": True},
                identity,
            )
        assert not (root / "output/readiness/root-replace/forbidden-new-root.json").exists()
        assert not (root / "output/readiness/root-replace/lane-coordinator-process.json").exists()
    finally:
        if saved.exists():
            if root.exists():
                shutil.rmtree(root)
            saved.rename(root)
        action.unlink(missing_ok=True)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-member",
        "missing-teardown",
        "unexpected-skip",
        "original-case-two",
        "bytecode-unverified",
        "case-timeout",
        "coverage-source",
        "coverage-arcs",
        "coverage-summary",
        "child-native-seven",
        "child-native-boolean",
        "child-timeout",
        "wrong-child-command",
        "wrong-plan",
        "wrong-source",
        "extra-result-field",
        "wrong-outer-run",
        "boolean-outer-zero",
        "extra-outer-field",
        "impossible-outer-timeline",
        "impossible-worker-timeline",
        "impossible-chunk-timeline",
        "reset-chunk-budget",
        "reversed-chunk-interval",
        "missing-output-binding",
        "wrong-output-binding",
        "missing-diagnostics-binding",
        "wrong-diagnostics-binding",
    ],
)
def test_consistently_rehashed_original_lane_evidence_cannot_waive_contract(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]],
    fault: str,
) -> None:
    root, _, original_bundle = genuine_lane
    bundle = copy.deepcopy(original_bundle)
    reader = SnapshotReader(root)
    spec_snapshot = reader.read(bundle["spec_artifact"]["path"])
    paths = {key: root / bundle[key + "_artifact"]["path"] for key in ("result", "process", "coordinator")}
    result, process, outer = [json.loads(paths[key].read_bytes()) for key in ("result", "process", "coordinator")]
    record = result["records"][0]
    paths.update(
        child=root / record["receipt_artifact"]["path"],
        native=root / record["process_artifact"]["path"],
        original=root / outer["bundle_artifact"]["path"],
        coverage_data=root
        / json.loads((root / record["receipt_artifact"]["path"]).read_bytes())["coverage_data_artifact"]["path"],
        coverage=root / result["coverage_artifact"]["path"],
    )
    saved = {key: path.read_bytes() for key, path in paths.items()}
    from infrastructure.project.public_root_case_contract import _artifact, _json

    child, native = _json(_artifact(reader, record["receipt_artifact"])), json.loads(saved["native"])
    if fault == "missing-member":
        child["nodeids"].pop()
    elif fault == "missing-teardown":
        child["reports"][child["nodeids"][0]].pop()
    elif fault == "unexpected-skip":
        child["reports"][child["nodeids"][0]][1][1] = "skipped"
    elif fault == "original-case-two":
        child["original_pytest_exit_code"] = 2
    elif fault == "bytecode-unverified":
        child["bytecode_verified"] = False
    elif fault == "case-timeout":
        child["timed_out"] = True
    elif fault in ("coverage-source", "coverage-arcs"):
        coverage_data = _json(_artifact(reader, child["coverage_data_artifact"]))
        if fault == "coverage-source":
            coverage_data["files"][0]["source_sha256"] = "b" * 64
        else:
            coverage_data["files"][0]["arcs"] = [[True, 1]]
    elif fault == "coverage-summary":
        coverage = _json(_artifact(reader, result["coverage_artifact"]))
        coverage["totals"]["covered_lines"] += 1
    elif fault == "child-native-seven":
        native["original_returncode"] = 7
    elif fault == "child-native-boolean":
        native["returncode"] = False
    elif fault == "child-timeout":
        native["timed_out"] = True
    elif fault == "wrong-child-command":
        native["command"].append("--not-original")
    elif fault == "missing-output-binding":
        native.pop("output_artifact")
    elif fault == "wrong-output-binding":
        native["output_artifact"] = child["diagnostics_artifact"]
    elif fault == "missing-diagnostics-binding":
        child.pop("diagnostics_artifact")
    elif fault == "wrong-diagnostics-binding":
        child["diagnostics_artifact"] = native["output_artifact"]
    elif fault == "wrong-plan":
        result["plan_sha256"] = "b" * 64
    elif fault == "wrong-source":
        child["source_identity"] = "b" * 64
    elif fault == "extra-result-field":
        result["waived"] = True
    elif fault == "wrong-outer-run":
        outer["run_id"] = "b" * 32
    elif fault == "boolean-outer-zero":
        outer["returncode"] = False
    elif fault == "extra-outer-field":
        outer["waived"] = True
    elif fault == "impossible-outer-timeline":
        outer["duration_seconds"] = outer["admission_duration_seconds"] / 2
    elif fault == "impossible-worker-timeline":
        result["duration_seconds"] = process["duration_seconds"]
    elif fault == "reset-chunk-budget":
        native["remaining_budget_seconds"] = json.loads(spec_snapshot.path.read_bytes())["timeout_seconds"]
    elif fault == "reversed-chunk-interval":
        native["launch_offset_seconds"], native["finish_offset_seconds"] = (
            native["finish_offset_seconds"],
            native["launch_offset_seconds"],
        )
    else:
        native["duration_seconds"] = result["duration_seconds"] + 1
    try:
        if fault in ("coverage-source", "coverage-arcs"):
            child["coverage_data_artifact"] = write_json(root, paths["coverage_data"], coverage_data)
        if fault == "coverage-summary":
            result["coverage_artifact"] = write_json(root, paths["coverage"], coverage)
        record["receipt_artifact"] = write_json(root, paths["child"], child)
        native["receipt_artifact"] = record["receipt_artifact"]
        if fault != "wrong-child-command":
            native["command"] = list(lane_command(root, spec_snapshot, chunk=0))
        record["process_artifact"] = write_json(root, paths["native"], native)
        bundle["result_artifact"] = write_json(root, paths["result"], result)
        process["result_artifact"] = bundle["result_artifact"]
        bundle["process_artifact"] = write_json(root, paths["process"], process)
        outer["bundle_artifact"] = write_json(
            root, paths["original"], {key: value for key, value in bundle.items() if key != "coordinator_artifact"}
        )
        outer["command"] = list(coordinator_command(root, spec_snapshot))
        bundle["coordinator_artifact"] = write_json(root, paths["coordinator"], outer)
        with pytest.raises(ValueError):
            read_lane(SnapshotReader(root), bundle)
    finally:
        for key, path in paths.items():
            path.write_bytes(saved[key])


@pytest.mark.parametrize(
    "fault", ["extra-declaration", "wrong-policy-path", "missing-prerequisite", "credential-in-core-tool"]
)
def test_actual_source_owned_policy_and_prerequisites_cannot_be_replaced(
    genuine_lane: tuple[Path, dict[str, Any], dict[str, Any]],
    fault: str,
) -> None:
    root, _, _ = genuine_lane
    metadata = root / "pyproject.toml"
    prerequisites = root / "infrastructure/config/root-case-prerequisites.json"
    originals = {metadata: metadata.read_bytes(), prerequisites: prerequisites.read_bytes()}
    try:
        if fault == "extra-declaration":
            metadata.write_bytes(originals[metadata] + b"waived=true\n")
        elif fault == "wrong-policy-path":
            metadata.write_bytes(
                originals[metadata].replace(b"infrastructure/config/root-case-policy.json", b"../root-case-policy.json")
            )
        else:
            value = json.loads(originals[prerequisites])
            if fault == "missing-prerequisite":
                value["obligations"] = []
            else:
                value["obligations"][0]["environment_keys"] = ["UNRELATED_API_KEY"]
            prerequisites.write_text(json.dumps(value), encoding="utf-8")
        with pytest.raises(ValueError):
            load_policy(SnapshotReader(root))
    finally:
        for path, original in originals.items():
            path.write_bytes(original)


def test_coverage_merge_keeps_only_measured_files_even_with_zero_hits(tmp_path: Path) -> None:
    import infrastructure.core.implementation_custody as custody
    from infrastructure.project.public_root_lane_coverage import SCHEMA, measurement, merge, report

    (tmp_path / "pyproject.toml").write_text("[tool.coverage.run]\nbranch = true\n")
    measured = measurement(tmp_path)
    path = Path(custody.__file__).resolve().parent.parent / "_version.py"
    digest = custody.source_file_digest(path)
    key = "infrastructure/_version.py"
    implementation = {"files": {key: digest}}
    row = {"path": path.name, "source_sha256": digest, "arcs": []}
    raw = {"schema_version": SCHEMA, "files": [row]}
    merge(measured, raw, implementation)
    assert measured.get_data().has_arcs()
    assert measured.get_data().measured_files() == {str(path)}
    coverage = report(measured)
    assert set(coverage["files"]) == {key}
    assert coverage["files"][key]["executed_lines"] == []
    assert coverage["totals"]["missing_lines"] > 0
    assert coverage["totals"]["percent_covered"] == 0
    with pytest.raises(ValueError, match="unbound"):
        merge(measured, {**raw, "files": [{**row, "source_sha256": "0" * 64}]}, implementation)


def test_external_fixture_timings_keep_every_case_in_policy_order(tmp_path: Path) -> None:
    from infrastructure.core.testing.ci_module_durations import SCHEMA_VERSION
    from infrastructure.project.public_root_case_units import RootCaseUnit
    from infrastructure.project.public_root_lane_contract import ROOT_DURATIONS, chunk_plan

    sizes = (14, 13, 5, 7, 5)
    modules = {f"tests/test_{i}.py": cost for i, cost in enumerate((2679, 1236, 1112, 1, 14))}
    nodes = tuple(f"{name}::test_case[{n}]" for name, size in zip(modules, sizes, strict=True) for n in range(size))
    lane = "external-fixture"
    unit = RootCaseUnit(lane, lane, (), nodes, (), ("3.14", "3.15"), ("darwin", "linux"))
    timing = tmp_path / ROOT_DURATIONS
    timing.parent.mkdir(parents=True)
    for hints, expected in (({}, [11] * 4), (dict(list(modules.items())[:3]), [11] * 4), (modules, [7, 7, 13, 17])):
        record = {
            "schema_version": SCHEMA_VERSION,
            "provenance": "owned estimates",
            "unit": "seconds",
            "modules": hints,
        }
        timing.write_text(json.dumps(record))
        workers, pieces = chunk_plan(unit, root=tmp_path)
        assert workers == 2
        assert [len(piece) for piece in pieces] == expected
        assert sum(pieces, ()) == nodes


def test_core_chunks_keep_module_ownership_and_exact_case_order() -> None:
    from infrastructure.project.public_root_case_units import RootCaseUnit
    from infrastructure.project.public_root_lane_contract import chunk_workers, groups

    def cases(module: str, size: int) -> tuple[str, ...]:
        return tuple(f"tests/{module}.py::test_item[{i}]" for i in range(size))

    first, second, last = cases("first", 750), cases("second", 400), cases("last", 600)
    for nodes, workers, expected in (
        (first, 1, (first,)),
        (second + last, 1, (second + last,)),
        (first + second + last, 2, (first, second + last)),
        (first + second + ("tests/first.py::test_late",), 1, None),
        (cases("oversized", 1001) + second, 1, None),
    ):
        unit = RootCaseUnit("core", "core", (), nodes, (), ("3.14", "3.15"), ("darwin", "linux"))
        parts = groups(unit)
        assert chunk_workers(unit) == workers
        assert all(0 < len(part) <= 1000 for part in parts)
        assert tuple(node for part in parts for node in part) == nodes
        if expected is not None:
            assert parts == expected
        else:
            assert parts == (nodes[:1000], nodes[1000:])


def test_core_timing_hints_only_move_module_boundaries(tmp_path: Path) -> None:
    from infrastructure.core.testing.ci_module_durations import MANIFEST_RELATIVE_PATH, SCHEMA_VERSION
    from infrastructure.project.public_root_case_units import RootCaseUnit
    from infrastructure.project.public_root_lane_contract import ROOT_DURATIONS, chunk_plan

    names = [f"tests/test_{number}.py" for number in range(6)]
    modules = tuple(tuple(f"{name}::test_item[{i}]" for i in range(200)) for name in names)
    nodes = sum(modules, ())
    unit = RootCaseUnit("core", "core", (), nodes, (), ("3.14", "3.15"), ("darwin", "linux"))
    ci, root = tmp_path / MANIFEST_RELATIVE_PATH, tmp_path / ROOT_DURATIONS
    ci.parent.mkdir(parents=True)

    def record(path: Path, measurements: dict[str, float]) -> None:
        payload = {
            "schema_version": SCHEMA_VERSION,
            "provenance": "fixture",
            "unit": "seconds",
            "modules": measurements,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    # With no observations the existing count and module caps apply.
    assert chunk_plan(unit, root=tmp_path) == (2, (nodes[:1000], nodes[1000:]))
    record(ci, {name: 600.0 for name in names})
    assert chunk_plan(unit, root=tmp_path) == (4, modules)
    # A single very expensive module stays intact. Unrelated weights cannot
    # select a node. The Root timings take precedence over routine CI.
    record(root, {names[0]: 10.0, names[2]: 3200.0, "tests/unselected.py": 4000.0})
    workers, chunks = chunk_plan(unit, root=tmp_path)
    assert workers == 4
    assert chunks == (modules[0] + modules[1], *modules[2:])
    assert sum(chunks, ()) == nodes
    assert chunk_plan(unit, root=tmp_path) == (workers, chunks)
    for limit in (1, 2, 3):
        assert chunk_plan(unit, root=tmp_path, core_worker_limit=limit) == (limit, chunks)
    for invalid in (True, 0, 5):
        with pytest.raises(ValueError, match="worker limit"):
            chunk_plan(unit, root=tmp_path, core_worker_limit=invalid)
    record(root, {names[0]: -1.0})
    with pytest.raises(ValueError, match="positive"):
        chunk_plan(unit, root=tmp_path)


def test_root_retained_leaf_encoding_is_lossless_and_rejects_changed_streams(tmp_path: Path) -> None:
    """Exercise confined storage and authenticated readback without granting acceptance."""
    import base64
    import hashlib
    import zlib

    from infrastructure.project.public_root_case_contract import _artifact, _json, _root_identity
    from infrastructure.project.public_root_census_encoding import MAX_BYTES
    from infrastructure.project.public_root_lane_contract import CHUNK_SCHEMA, LANE_SCHEMA
    from infrastructure.project.public_root_lane_coverage import SCHEMA as COVERAGE_DATA
    from infrastructure.project.public_root_runtime_contract import CELL_SCHEMA
    from infrastructure.project.public_root_portable import evidence_bindings
    from infrastructure.reporting.readiness_artifact_graph import artifact_graph_paths

    root = tmp_path.resolve()
    identity = _root_identity(root)
    folder = root / "output/readiness/codec"
    names = [f"tests/a.py::test_case_{index:04d}[" + "z" * 80 + "]" for index in range(1000)]
    cases = [{"nodeid": name} for name in names]
    reports = {name: [["setup", "passed"], ["call", "passed"], ["teardown", "passed"]] for name in names}
    target = write(root, folder / "target.json", {"id": "actual-held-target"}, identity)
    chunk = {
        "schema_version": CHUNK_SCHEMA,
        "role": "actual-root-lane-chunk",
        "cases": cases,
        "nodeids": names,
        "reports": reports,
        "spec_artifact": target,
    }
    records = {
        "receipt.json": chunk,
        "lane.json": {
            "schema_version": LANE_SCHEMA,
            "role": "actual-root-lane",
            "selected_nodes": names,
            "records": [{"nodes": names, "receipt_artifact": target}],
        },
        "runtime-cell.json": {
            "schema_version": CELL_SCHEMA,
            "role": "actual-root-runtime-cohort",
            "required_cells": [{"nodeids": names}],
            "units": [{"nodeids": names}],
        },
        "coverage-data.json": {"schema_version": COVERAGE_DATA, "files": [{"arcs": [[1, 2]] * 15000}]},
        "coverage.json": {"files": {"infrastructure/a.py": {"executed_lines": list(range(20000))}}, "totals": {}},
    }
    bindings = {}
    for name, data in records.items():
        original = copy.deepcopy(data)
        bindings[name] = write(root, folder / name, data, identity)
        snapshot = _artifact(SnapshotReader(root), bindings[name])
        assert data == original == _json(snapshot)
        assert len(snapshot.content) < len(json.dumps(data).encode())
    assert target in evidence_bindings(SnapshotReader(root), [bindings["receipt.json"]])
    graph = artifact_graph_paths(
        root,
        bindings["receipt.json"]["path"],
        SnapshotReader(root),
        deadline=time.monotonic() + 30,
        strict_bindings=True,
    )
    assert graph[target["path"]] == target["sha256"]
    with pytest.raises(ValueError, match="hash changed"):
        _artifact(SnapshotReader(root), {**bindings["receipt.json"], "sha256": "0" * 64})
    literal = write_json(root, folder / "old/receipt.json", chunk)
    assert _json(_artifact(SnapshotReader(root), literal)) == chunk
    tiny = {**chunk, "cases": cases[:1], "nodeids": names[:1], "reports": {}}
    small = write(root, folder / "small/receipt.json", tiny, identity)
    assert _artifact(SnapshotReader(root), small).json_object() == tiny
    exposed = write(root, folder / "links/receipt.json", {**chunk, "cases": [*cases, target]}, identity)
    assert _artifact(SnapshotReader(root), exposed).json_object()["cases"][-1] == target

    retained = _artifact(SnapshotReader(root), bindings["receipt.json"]).json_object()
    packet = retained["cases"]
    packed = base64.b64decode(packet["data"], validate=True)
    broken = [
        {"data": "%%%"},
        {"data": base64.b64encode(b"\x00" + packed[1:]).decode()},
        {"data": base64.b64encode(packed[:-1]).decode()},
        {"data": base64.b64encode(packed + b"x").decode()},
        {"data": base64.b64encode(packed + packed).decode()},
        {"decoded_size": packet["decoded_size"] - 1},
        {"decoded_size": MAX_BYTES + 1},
        {"decoded_size": True},
        {"decoded_sha256": "0" * 64},
        {"role": "chunk.nodeids"},
        {"extra": "unrecognized"},
    ]
    links = [
        target,
        {**target, "bytes": 12},
        {**target, "width_px": 1, "height_px": 1, "variance": 1},
        {"artifact": target["path"], "artifact_sha256": target["sha256"]},
    ]
    invalid_json = [
        json.dumps(cases),
        *(json.dumps([*cases, link], sort_keys=True, separators=(",", ":")) for link in links),
    ]
    for document in invalid_json:
        raw = document.encode()
        broken.append(
            {
                "data": base64.b64encode(zlib.compress(raw, 9)).decode(),
                "decoded_size": len(raw),
                "decoded_sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    for index, change in enumerate(broken):
        altered = write_json(
            root, folder / f"damaged-{index}/receipt.json", {**retained, "cases": {**packet, **change}}
        )
        with pytest.raises(ValueError):
            _json(_artifact(SnapshotReader(root), altered))
        if index >= len(broken) - len(links):
            with pytest.raises(ValueError, match="artifact bindings"):
                artifact_graph_paths(
                    root, altered["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
                )

    # Every repeated packet is individually genuine and below the byte bound.
    # Their combined canonical size must fail before allocating the expanded lists.
    runtime = _artifact(SnapshotReader(root), bindings["runtime-cell.json"]).json_object()
    cell, unit = runtime["required_cells"][0], runtime["units"][0]
    length = unit["nodeids"]["decoded_size"]
    assert length == cell["nodeids"]["decoded_size"] < MAX_BYTES
    count = MAX_BYTES // length + 1
    for split in (0, count // 2):
        oversized = {**runtime, "required_cells": [cell] * split, "units": [unit] * (count - split)}
        binding = write_json(root, folder / f"oversize-{split}/runtime-cell.json", oversized)
        with pytest.raises(ValueError, match="excessive Root observation envelope"):
            _json(_artifact(SnapshotReader(root), binding))
        with pytest.raises(ValueError, match="excessive Root observation envelope"):
            artifact_graph_paths(
                root, binding["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
            )

    # A foreign coverage map can have a measured filename equal to our marker.
    foreign = write_json(root, folder / "other/coverage.json", {"files": {"$root_observation": target}})
    paths = artifact_graph_paths(
        root, foreign["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
    )
    assert paths[target["path"]] == target["sha256"]
    damaged = _artifact(SnapshotReader(root), bindings["coverage.json"]).json_object()
    damaged["files"]["decoded_sha256"] = "0" * 64
    bad_report = write_json(root, folder / "damaged/coverage.json", damaged)
    with pytest.raises(ValueError, match="decoded digest"):
        artifact_graph_paths(
            root, bad_report["path"], SnapshotReader(root), deadline=time.monotonic() + 30, strict_bindings=True
        )
