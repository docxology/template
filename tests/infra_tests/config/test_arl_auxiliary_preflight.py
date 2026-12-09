"""The opt-in diagnostic retains the required cell's real execution contract."""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def _workflow(name: str) -> dict:
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text())


def test_diagnostic_selection_keeps_native_pr_behavior_and_read_only_credentials() -> None:
    workflow = _workflow("platform-native-preflight.yml")
    trigger = workflow.get("on", workflow.get(True))
    assert trigger["workflow_dispatch"]["inputs"]["diagnostic_arl_auxiliary"]["default"] is False
    assert trigger["workflow_dispatch"]["inputs"]["diagnostic_search_auxiliary"]["default"] is False
    assert trigger["pull_request"]["branches"] == ["main"]
    assert workflow["permissions"] == {"contents": "read"}
    assert (
        workflow["jobs"]["native-preflight"]["if"]
        == "inputs.diagnostic_arl_auxiliary != true && inputs.diagnostic_arl_readback != true"
        " && inputs.diagnostic_search_auxiliary != true"
    )
    job = workflow["jobs"]["arl-auxiliary-diagnostic"]
    assert (
        job["if"]
        == "github.event_name == 'workflow_dispatch' && inputs.diagnostic_arl_auxiliary == true && inputs.diagnostic_arl_readback != true"
        " && inputs.diagnostic_search_auxiliary != true"
    )
    assert job.get("permissions", workflow["permissions"]) == {"contents": "read"}
    checkout = next(step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["persist-credentials"] is False
    assert checkout["with"]["submodules"] is True
    assert "env" not in job or not any("runner." in str(value) for value in job["env"].values())
    search = workflow["jobs"]["search-auxiliary-diagnostic"]
    assert search["if"] == "github.event_name == 'workflow_dispatch' && inputs.diagnostic_search_auxiliary == true"
    assert search.get("permissions", workflow["permissions"]) == {"contents": "read"}
    assert search["steps"][0]["env"] == {
        "ARL_AUXILIARY": "${{ inputs.diagnostic_arl_auxiliary }}",
        "ARL_READBACK": "${{ inputs.diagnostic_arl_readback }}",
    }
    guard = search["steps"][0]["run"]
    for arl_auxiliary, arl_readback in (("true", "false"), ("false", "true"), ("true", "true")):
        result = subprocess.run(
            ["bash", "-c", guard],
            env={"ARL_AUXILIARY": arl_auxiliary, "ARL_READBACK": arl_readback},
            capture_output=True,
            check=False,
        )
        assert result.returncode == 1
    subprocess.run(
        ["bash", "-c", guard],
        env={"ARL_AUXILIARY": "false", "ARL_READBACK": "false"},
        capture_output=True,
        check=True,
    )


def test_diagnostic_executes_the_complete_original_cell_then_a_strict_fresh_consumer() -> None:
    jobs = _workflow("platform-native-preflight.yml")["jobs"]
    job = jobs["arl-auxiliary-diagnostic"]
    steps = {step["name"]: step for step in job["steps"] if "name" in step}
    original = steps["Complete source-owned auxiliary project selection"]
    assert original.get("continue-on-error", False) is False
    command = shlex.split(original["run"])
    assert command[:3] == [".venv/bin/python", "-m", "infrastructure.core.testing.ci_execution_user"]
    assert (
        "--matrix-cell" in command
        and command[command.index("--matrix-cell") + 1] == "template_advanced_literature_review"
    )
    assert command[command.index("--auxiliary-workers") + 1] == "1"
    assert command[command.index("--timeout-seconds") + 1] == "1800"
    assert command[command.index("--local-model") + 1] == "smollm2:1.7b"
    assert "--gate" not in command and "--all" not in command
    consumer = steps["Independently read every original ARL gate and its complete group"]
    assert consumer["if"] == "always()"
    assert consumer.get("continue-on-error", False) is False
    assert "public_acceptance_literature_group_cli" in consumer["run"]
    assert "original_job_outcome" not in consumer["run"]
    names = [step.get("name") for step in job["steps"]]
    assert (
        names.index(original["name"]) < names.index(consumer["name"]) < names.index("Retain original auxiliary audit")
    )
    upload = steps["Retain original auxiliary audit"]
    assert upload["if"] == "always()"
    assert upload["with"]["name"].startswith("auxiliary-preflight-arl-")
    assert upload["with"]["retention-days"] == 30
    assert (
        "same-SHA required acceptance remains mandatory" in steps["State the selected-cell diagnostic boundary"]["run"]
    )
    search_steps = {step["name"]: step for step in jobs["search-auxiliary-diagnostic"]["steps"] if "name" in step}
    search_original = search_steps[original["name"]]
    assert search_original.get("continue-on-error", False) is False
    assert shlex.split(search_original["run"]) == [
        argument.replace("template_advanced_literature_review", "template_search_project") for argument in command
    ]
    export = search_steps["Export original Linux readiness bytes for the artifact reader"]
    assert export == steps[export["name"]]
    helper = search_steps["Pin the confined reader before execution-user handoff"]
    original_upload = search_steps["Retain original Search auxiliary audit"]
    summary = search_steps["Summarize original Search stage observations"]
    summary_upload = search_steps["Retain bounded Search diagnostics"]
    search_names = list(search_steps)
    positions = [search_names.index(step["name"]) for step in (export, original_upload, summary, summary_upload)]
    assert positions == sorted(positions)
    job_steps = jobs["search-auxiliary-diagnostic"]["steps"]
    handoff = next(step for step in job_steps if step.get("uses") == "./.github/actions/setup-ci-execution-user")
    assert job_steps.index(helper) < job_steps.index(handoff) < job_steps.index(search_original)
    assert helper["continue-on-error"] is True and helper["timeout-minutes"] == 1
    assert 'git show "${GITHUB_SHA}:infrastructure/core/files/secure_write.py"' in helper["run"]
    assert "steps.search_original.outcome == 'failure'" in original_upload["if"]
    assert original_upload.get("continue-on-error", False) is False
    assert original_upload["with"]["include-hidden-files"] is True
    assert original_upload["with"]["retention-days"] == 1
    assert "steps.search_summary_tools.outcome == 'success'" in summary["if"]
    assert "steps.search_original.outcome == 'failure'" in summary["if"]
    assert summary["run"].startswith("/usr/bin/python3 -I -S -B ")
    assert "from infrastructure" not in summary["run"]
    assert summary["continue-on-error"] is True and summary["timeout-minutes"] == 1
    assert summary_upload["if"] == "${{ !cancelled() && steps.search_summary.outcome == 'success' }}"
    assert summary_upload["continue-on-error"] is True and summary_upload["timeout-minutes"] == 2
    assert summary_upload["with"]["retention-days"] == 30


def test_diagnostic_uses_the_existing_genuine_preparation_and_owned_model_cleanup() -> None:
    required = _workflow("platform-required-acceptance.yml")["jobs"]["auxiliary-original"]
    diagnostic = _workflow("platform-native-preflight.yml")["jobs"]["arl-auxiliary-diagnostic"]
    uses = [step.get("uses") for step in diagnostic["steps"]]
    for action in [
        "setup-acceptance-fixtures",
        "setup-python-env",
        "setup-meta-provider",
        "setup-docs-lint",
        "setup-acceptance-documents",
        "setup-acceptance-model",
        "setup-ci-execution-user",
    ]:
        assert "./.github/actions/" + action in uses
    names = [step.get("name") for step in diagnostic["steps"]]
    cleanup = "Stop only the owned model daemon and descendants"
    original_cleanup = next(step for step in required["steps"] if step.get("name") == cleanup)
    diagnostic_cleanup = next(step for step in diagnostic["steps"] if step.get("name") == cleanup)
    assert diagnostic_cleanup == original_cleanup
    assert names.index(cleanup) < names.index("Export original Linux readiness bytes for the artifact reader")
    all_commands = "\n".join(step.get("run", "") for step in diagnostic["steps"])
    assert "git push" not in all_commands
    assert "release.yml" not in all_commands
    assert "required_acceptance_aggregate" not in all_commands


@pytest.mark.parametrize(
    ("workflow_name", "job_name", "cell"),
    [
        ("platform-native-preflight.yml", "arl-auxiliary-diagnostic", "template_advanced_literature_review"),
        ("platform-required-acceptance.yml", "auxiliary-original", "${{ matrix.cell }}"),
    ],
)
def test_auxiliary_carriers_preserve_hidden_pipeline_originals_in_the_exact_exported_cell(
    workflow_name: str, job_name: str, cell: str
) -> None:
    # The actual portable-pipeline validator reads every original output binding,
    # including .pipeline/execution.json and .checkpoints. The pinned upload
    # action omits hidden members unless this delivery option is explicit.
    job = _workflow(workflow_name)["jobs"][job_name]
    steps = job["steps"]
    upload = next(step for step in steps if step.get("name") == "Retain original auxiliary audit")
    assert upload["with"]["include-hidden-files"] is True
    assert upload["with"]["path"] == "${{ env.TEMPLATE_CI_ARTIFACT_DIRECTORY }}/auxiliary-linux/" + cell + "/"
    assert upload["with"]["if-no-files-found"] == "error"
    assert upload["if"] == "always()"
    export = next(
        step for step in steps if step.get("name") == "Export original Linux readiness bytes for the artifact reader"
    )
    assert export["if"] == "always()"
    assert "infrastructure.core.testing.ci_execution_user export" in export["run"]
    assert steps.index(export) < steps.index(upload)


def test_failed_arl_summary_preserves_only_bounded_pmc_diagnostics(tmp_path: Path) -> None:
    from infrastructure.project.public_acceptance_literature_group import CELL

    workflow = _workflow("platform-required-acceptance.yml")
    steps = workflow["jobs"]["auxiliary-original"]["steps"]
    step = next(step for step in steps if step.get("id") == "arl_diagnostic")
    source = step["run"].split("<<'PYTHON'\n", 1)[1].removesuffix("\nPYTHON\n")

    export = tmp_path / "export"
    target = tmp_path / "runner"
    target.mkdir()
    original = export / "auxiliary-linux" / CELL
    gate = original / "002"
    retained = gate / "literature-originals"
    retained.mkdir(parents=True)

    def write(path: Path, value: object) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(value).encode()
        path.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    sentinel = "https://provider-content.invalid/PRIVATE-PROVIDER-RESPONSE"
    write(original / "receipt.json", {"exit_code": 75, "source_current": True})
    native_digest = write(
        retained / "receipt.json",
        {
            "status": "blocked",
            "issues": [
                "LiteratureFailed: PMC Open Archives JATS article does not identify the selected DOI",
                sentinel,
            ],
        },
    )
    attempts_member = "fulltext_attempts.json"
    files = {
        attempts_member: {
            "sha256": write(
                retained / attempts_member,
                [
                    {
                        "provider": "ncbi-pmc-oai",
                        "status": "blocked",
                        "reason": "PMC ID Converter returned no record for the selected DOI",
                        "url": sentinel,
                    },
                    {
                        "provider": "ncbi-pmc-oai",
                        "status": "blocked",
                        "reason": "full-text XML does not supply explicit CC-BY-4.0 license evidence",
                        "body": sentinel,
                    },
                    {"provider": "ncbi-pmc-oai", "status": "blocked", "reason": sentinel},
                ],
            )
        }
    }
    for operation, status, code in (
        ("fulltext_0_pmc_id", "passed", 200),
        ("fulltext_0_pmc_oai", "blocked", 503),
        ("fulltext_3_pmc_oai", "passed", 200),
        ("fulltext_1_pmc_oai", "passed", 200),
    ):
        path = f"{operation}/http.json"
        digest = write(
            retained / path,
            {"status": status, "status_code": code, "requested_url": sentinel, "diagnostic": sentinel},
        )
        files[path] = {"sha256": "0" * 64 if operation == "fulltext_1_pmc_oai" else digest}
    write(gate / "literature-originals.json", {"original_receipt": {"sha256": native_digest}, "files": files})

    subprocess.run(
        [sys.executable, "-B", "-c", source],
        cwd=ROOT,
        env={
            "TEMPLATE_CI_ARTIFACT_DIRECTORY": str(export),
            "RUNNER_TEMP": str(target),
            "GITHUB_RUN_ID": "123",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_SHA": "a" * 40,
        },
        check=True,
        timeout=20,
    )
    compact = (target / "template-failed-auxiliary-summary.json").read_text()
    assert sentinel not in compact
    report = json.loads(compact)
    assert report["release_acceptance_granted"] is False
    literature = report["literature"]
    assert literature["issue_codes"] == ["pmc-oai-record-invalid", "pmc-id-unavailable", "pmc-oai-license-missing"]
    assert literature["http"] == [
        {
            "operation": operation,
            "status": status,
            "http_status": code,
            "attempt_http_statuses": [],
            "publisher_challenge": None,
        }
        for operation, status, code in (
            ("fulltext_0_pmc_id", "passed", 200),
            ("fulltext_0_pmc_oai", "blocked", 503),
        )
    ]


def test_downloaded_original_mode_is_exclusive_same_sha_and_read_only() -> None:
    workflow = _workflow("platform-native-preflight.yml")
    trigger = workflow.get("on", workflow.get(True))
    inputs = trigger["workflow_dispatch"]["inputs"]
    assert inputs["diagnostic_arl_readback"]["default"] is False
    for key in ("arl_original_run_id", "arl_original_run_attempt", "arl_original_source_sha"):
        assert inputs[key]["type"] == "string" and inputs[key]["default"] == ""
    assert len(inputs) == 6
    job = workflow["jobs"]["arl-transport-readback"]
    assert (
        job["if"] == "github.event_name == 'workflow_dispatch' && inputs.diagnostic_arl_readback == true"
        " && inputs.diagnostic_search_auxiliary != true"
    )
    assert job["permissions"] == {"contents": "read", "actions": "read"}
    steps = job["steps"]
    named = {step["name"]: step for step in steps if "name" in step}
    admission = named["Admit the exclusive same-SHA readback request"]
    assert shlex.split(admission["run"]) == [
        "python3",
        "-S",
        "infrastructure/project/public_acceptance_literature_readback.py",
        "admit",
    ]
    assert steps.index(admission) < next(
        index for index, step in enumerate(steps) if step.get("uses") == "./.github/actions/setup-acceptance-fixtures"
    )
    uses = {step.get("uses", "") for step in steps}
    for action in ("setup-acceptance-fixtures", "setup-python-env", "setup-meta-provider"):
        assert "./.github/actions/" + action in uses
    assert not any("setup-acceptance-model" in action for action in uses)
    assert not any("setup-acceptance-documents" in action for action in uses)
    run = named["Authenticate and read the downloaded original"]
    assert run["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert shlex.split(run["run"]) == [
        ".venv/bin/python",
        "-I",
        "-B",
        "-m",
        "infrastructure.project.public_acceptance_literature_readback",
        "read",
    ]
    assert run.get("continue-on-error", False) is False
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert "ref" not in checkout["with"]
    assert checkout["with"]["persist-credentials"] is False
    upload = named["Retain the downloaded-original reader"]
    assert upload["if"] == "always()" and upload["with"]["include-hidden-files"] is True
    assert upload["with"]["path"] == (
        "output/readiness/arl-transport-readback/${{ github.run_id }}-${{ github.run_attempt }}/"
    )
    assert upload["with"]["if-no-files-found"] == "error"
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "public_acceptance_auxiliary_cli" not in commands
    assert "original_job_outcome" not in commands and "git push" not in commands


def test_downloaded_consumer_authenticates_the_actual_producer_step_names() -> None:
    from infrastructure.project.public_acceptance_literature_readback import _REQUIRED_STEPS

    job = _workflow("platform-native-preflight.yml")["jobs"]["arl-auxiliary-diagnostic"]
    names = [step.get("name") for step in job["steps"]]
    positions = [names.index(name) for name in _REQUIRED_STEPS]
    assert positions == sorted(positions)
    assert job["name"] == "ARL auxiliary diagnostic"
