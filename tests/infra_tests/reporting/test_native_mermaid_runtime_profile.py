"""Finite Source DATA contracts; genuine Node process admission remains separate."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

import infrastructure.rendering._mermaid_v11 as _mermaid_v11
import infrastructure.rendering._mermaid_v122 as _mermaid_v122
from infrastructure.rendering._mermaid_native_profile import (
    adapter_bytes,
    adapter_sha256,
    rendering_profile,
    request_bytes,
    validate_rendering_profile,
)
from infrastructure.reporting.native_mermaid_batch_source_reference import _adapter as ordered_adapter_bytes
from infrastructure.reporting.native_mermaid_runtime_selection import _validate_source_inputs
from infrastructure.reporting.native_mermaid_source_reference import _runtime_version, _source11_live_node_reports

REPO = Path(__file__).absolute().parents[3]


def _binding(content: bytes) -> dict:
    return {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content), "utf8": content.decode("utf-8")}


def _inputs() -> dict:
    return {name: _binding((REPO / name).read_bytes()) for name in ("package.json", "package-lock.json")}


def _replace(inputs: dict, name: str, payload: dict) -> None:
    inputs[name] = _binding((json.dumps(payload, sort_keys=True) + "\n").encode("utf-8"))


def test_actual_root_profile_binds_locked_node24_and_current_mermaid_source() -> None:
    package, lock = _validate_source_inputs(_inputs())
    assert package["engines"] == lock["packages"][""]["engines"] == {"node": "24.x"}
    assert package["packageManager"] == "npm@11.20.0"
    version = package["devDependencies"]["@mermaid-js/mermaid-cli"]
    assert _runtime_version({"version": version}) == "12.2.0"
    assert lock["packages"]["node_modules/mermaid"]["version"] == "12.3.0"
    katex = [row for path, row in lock["packages"].items() if path.endswith("node_modules/katex")]
    assert katex and all(row["version"] == "0.18.10" for row in katex)


@pytest.mark.parametrize("engine", ["20.x", "22.x", "26.x"])
def test_matching_foreign_root_and_lock_engine_cannot_enter_current_profile(engine: str) -> None:
    inputs = _inputs()
    package = json.loads(inputs["package.json"]["utf8"])
    lock = json.loads(inputs["package-lock.json"]["utf8"])
    package["engines"] = lock["packages"][""]["engines"] = {"node": engine}
    _replace(inputs, "package.json", package)
    _replace(inputs, "package-lock.json", lock)
    with pytest.raises(ValueError, match="Root Node24 engine declarations differ"):
        _validate_source_inputs(inputs)


@pytest.mark.parametrize("change", ["missing", "foreign"])
def test_missing_or_disagreeing_locked_root_engine_refuses(change: str) -> None:
    inputs = _inputs()
    lock = json.loads(inputs["package-lock.json"]["utf8"])
    if change == "missing":
        del lock["packages"][""]["engines"]
    else:
        lock["packages"][""]["engines"] = {"node": "22.x"}
    _replace(inputs, "package-lock.json", lock)
    with pytest.raises(ValueError, match="Root Node24 engine declarations differ"):
        _validate_source_inputs(inputs)


def test_actual_single_and_ordered_sdk_adapters_match_current_source_bytes() -> None:
    single = (REPO / "infrastructure/rendering/_mermaid_v122_adapter.mjs").read_bytes()
    ordered = (REPO / "infrastructure/rendering/_mermaid_v122_batch_adapter.mjs").read_bytes()
    assert adapter_bytes("12.2.0") == _mermaid_v122.adapter_bytes() == single
    assert adapter_sha256("12.2.0") == hashlib.sha256(single).hexdigest()
    assert ordered_adapter_bytes() == ordered
    historical_single = (REPO / "infrastructure/rendering/_mermaid_v11_adapter.mjs").read_bytes()
    historical_ordered = (REPO / "infrastructure/rendering/_mermaid_v11_batch_adapter.mjs").read_bytes()
    assert adapter_bytes("11.16.0") == historical_single
    assert hashlib.sha256(historical_ordered).hexdigest() == (
        "c97dfc3e8fdad22cbacb94d20a0a808fa6b27ea064837046c699359c9ca1ca9c"
    )
    assert adapter_bytes("12.0.0") == (REPO / "infrastructure/rendering/_mermaid_v12_adapter.mjs").read_bytes()


def test_actual_private_adapter_loader_rejects_changed_packaged_asset(tmp_path: Path) -> None:
    # Copy the real helper unchanged so its normal __file__-relative asset lookup
    # can consume private files. No Source module, dependency or function is replaced.
    original_helper = REPO / "infrastructure/rendering/_mermaid_v11.py"
    helper = tmp_path / original_helper.name
    helper.write_bytes(original_helper.read_bytes())
    original_asset = _mermaid_v11.adapter_bytes()
    asset = tmp_path / "_mermaid_v11_adapter.mjs"
    asset.write_bytes(original_asset)
    spec = importlib.util.spec_from_file_location("node24_private_adapter_contract", helper)
    assert spec is not None and spec.loader is not None
    private_helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(private_helper)
    assert private_helper.adapter_bytes() == original_asset
    asset.write_bytes(original_asset + b"\n// changed private asset\n")
    with pytest.raises(ValueError, match="adapter bytes differ from the declared source profile"):
        private_helper.adapter_bytes()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("font_embed", True),
        ("viewport_width", True),
        ("viewport_height", 1400),
        ("source_used_face_embedding", False),
        ("hand_drawn_seed", 0),
        ("hand_drawn_seed", True),
    ],
)
def test_current122_cannot_borrow_legacy_or_malformed_render_profiles(field: str, value: object) -> None:
    profile = rendering_profile("12.2.0")
    assert profile["font_embed"] is False
    assert profile["viewport_width"] == 1400 and profile["viewport_height"] == 900
    assert profile["device_scale_factor"] == 1 and profile["source_used_face_embedding"] is True
    profile[field] = value
    with pytest.raises(ValueError, match="embedding or viewport semantics"):
        validate_rendering_profile("12.2.0", profile)


def test_current122_literal_request_keeps_its_distinct_fixed_native_namespace() -> None:
    # Literal DATA paths do not nominate or execute a native provider.
    request = json.loads(
        request_bytes(
            "12.2.0", Path("/runtime/package"), Path("/data/original.mmd"), Path("/data/original.png"), "png", None
        )
    )
    assert (
        request["schema_version"]
        == "template-mermaid-v122-source-pinned-default-theme-viewport-licensed-font-request-v1"
    )
    assert request["render_profile"] == rendering_profile("12.2.0")
    assert request["render_profile"]["font_embed"] is False
    assert request["render_profile"]["hand_drawn_seed"] == 1
    assert rendering_profile("12.0.0")["font_embed"] is True
    assert rendering_profile("11.16.0")["font_embed"] is False
    assert "hand_drawn_seed" not in rendering_profile("12.0.0")
    assert "hand_drawn_seed" not in rendering_profile("11.16.0")


def test_current122_standalone_retains_seed_and_caller_viewport() -> None:
    request = json.loads(
        _mermaid_v122.standalone_request_bytes(
            Path("/runtime/package"),
            Path("/data/original.mmd"),
            Path("/data/original.png"),
            None,
            width=640,
            height=480,
            background="ivory",
        )
    )
    assert request["schema_version"] == "template-mermaid-v122-standalone-viewport-licensed-font-request-v1"
    assert request["render_profile"] == {
        **rendering_profile("12.2.0"),
        "viewport_width": 640,
        "viewport_height": 480,
        "background_color": "ivory",
    }
    assert request["render_profile"]["hand_drawn_seed"] == 1


@pytest.mark.parametrize("version", ["11.16.0", "12.2.0"])
def test_licensed_live_report_data_namespace_is_bound_to_exact_version(version: str) -> None:
    # Structural parser DATA only: these records create no process, runtime,
    # custodian, Original or acceptance authority.
    schema = (
        "template-native-source122-node-live-loaded-report-v1"
        if version == "12.2.0"
        else "template-native-source11-node-live-loaded-report-v1"
    )
    reports = []
    for phase in ("before-import", "after-run"):
        reports.append(
            {
                "schema_version": schema,
                "api": "process.report.getReport",
                "phase": phase,
                "pid": 42,
                "owner_pid": 41,
                "node_version": "v24.22.0",
                "platform": "linux",
                "architecture": "x64",
                "shared_objects": [],
                "loaded_library_bodies": [],
                "remaining_admission": ["source-required loaded library bodies and shared-cache/kernel closure"],
            }
        )
    process = {"pid": 42, "owner_pid": 41, "stdout": "\n".join(json.dumps(row) for row in reports)}
    _source11_live_node_reports(process, version=version)
    for row in reports:
        row["schema_version"] = (
            "template-native-source11-node-live-loaded-report-v1"
            if version == "12.2.0"
            else "template-native-source122-node-live-loaded-report-v1"
        )
    process["stdout"] = "\n".join(json.dumps(row) for row in reports)
    with pytest.raises(ValueError, match="self/API/PID observation differs"):
        _source11_live_node_reports(process, version=version)


def test_historical12_cannot_borrow_current_licensed_live_report_gate() -> None:
    with pytest.raises(ValueError, match="exact licensed-font profile"):
        _source11_live_node_reports({}, version="12.0.0")


@pytest.mark.parametrize("version", ["11.16.0", "12.0.0", "12.2.0"])
def test_historical_office_cli_keeps_current_api_profile_explicitly_unsupported(version: str) -> None:
    from infrastructure.reporting.native_office_mermaid_source import _reject_current_cli_api_profile

    if version == "12.2.0":
        with pytest.raises(ValueError, match="full Source-owned Mermaid API"):
            _reject_current_cli_api_profile(version)
    else:
        assert _reject_current_cli_api_profile(version) is None


def test_pinned_native_production_reconstructs_the_standalone_source_table() -> None:
    from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams

    script = REPO / "projects/templates/template_pitch_deck/scripts/15_generate_diagrams.py"
    source = script.read_bytes()
    diagrams = _declared_diagrams(source)
    assert list(diagrams) == ["two_layer_architecture.png", "pipeline_stages.png", "integrity_stack.png"]
    for body in diagrams.values():
        assert body.startswith(b"flowchart TB\n") and not body.endswith(b"\n")
        assert body + b'\n"""' in source
    for old, new in (
        (b"pipeline_stages.png", b"../pipeline_stages.png"),
        (b"pipeline_stages.png", b"integrity_stack.png"),
        (b'.rstrip("\\n")', b".strip()"),
        (b"PIPELINE_STAGES_MERMAID.rstrip", b"UNBOUND.rstrip"),
        (b"DIAGRAMS: dict", b"OTHER: dict"),
    ):
        with pytest.raises(ValueError, match="standalone Mermaid"):
            _declared_diagrams(source.replace(old, new))
    assert _declared_diagrams(b"print('another source leaf')") == {}


def test_consumer_argument_must_agree_with_the_source_caller() -> None:
    from infrastructure.reporting.native_mermaid_production_output import production_consumer

    for name in ("web", "pdf", "portable", "standalone"):
        expected = "standalone" if name == "standalone" else "inline"
        argv = ["node", "render.mjs", "request.json", _mermaid_v122.PRODUCTION_PNG + "=" + name]
        assert production_consumer({"command": argv, "role": expected}) == name
        wrong = "inline" if expected == "standalone" else "standalone"
        for role, args in ((wrong, argv), (expected, argv[:-1]), (expected, [*argv, "other"])):
            with pytest.raises(ValueError, match="consumer"):
                production_consumer({"command": args, "role": role})


def test_native_production_requires_the_complete_ordered_source_cohort(tmp_path: Path) -> None:
    import time

    from infrastructure.reporting.native_mermaid_production_roles import _declared_diagrams, replay_stage_productions
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    scope = "templates/template_pitch_deck"
    script = (REPO / "projects" / scope / "scripts/15_generate_diagrams.py").read_bytes()
    project = tmp_path / "projects" / scope
    figures = project / "output/figures"
    figures.mkdir(parents=True)
    diagrams = _declared_diagrams(script)
    # Reuse real renderings solely as negative controls. No producer is invented.
    commands = []
    for name in diagrams:
        (figures / name).write_bytes((REPO / "projects" / scope / "output/figures" / name).read_bytes())
        commands.append(
            {
                "scope": scope,
                "role": "standalone",
                "command": ["node", "render.mjs", "request.json", _mermaid_v122.PRODUCTION_PNG + "=standalone"],
                "output_label": str(figures / name),
            }
        )
    for records in (commands[:-1], [*commands, commands[-1]], commands[::-1]):
        with pytest.raises(ValueError, match="omitted or repeated|corresponding Source occurrence"):
            replay_stage_productions(
                records,
                SnapshotReader(tmp_path),
                scope=scope,
                original_project=project,
                hydration={},
                analysis_script=script,
                render_stage=False,
                web_parsers=None,
                web_projection=None,
                deadline=time.monotonic() + 30,
            )


def test_native_production_refuses_output_without_ordered_live_reports() -> None:
    from infrastructure.reporting.native_mermaid_production_output import _production_record

    # Structural rejection only. A packet never authenticates a real tool.
    for stdout in ("", "{}", "{}\n{}\n", "{}\n{}\n{}\n", "{}\n{}\n{}\n{}\n"):
        with pytest.raises(ValueError, match="observation"):
            _production_record({"stdout": stdout})


def test_repeated_inline_source_retains_each_hydrated_occurrence() -> None:
    import time

    from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE
    from infrastructure.reporting.native_mermaid_production_roles import _inline_outputs
    from infrastructure.reporting.native_selected_manuscript_transforms import reconstruct_inline_mermaid_source
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

    scope = "templates/template_textbook"
    project = REPO / "projects" / scope
    text = (project / "manuscript/part_0/orientation.md").read_text()
    fence = _MERMAID_BLOCK_RE.search(text)
    assert fence is not None
    source = (fence.group() + "\n\n") * 3
    reader = SnapshotReader(REPO)
    _, rows, _ = reconstruct_inline_mermaid_source(source.encode(), scope, reader, deadline=time.monotonic() + 10)
    raw = hashlib.sha256(fence.group("source").encode()).hexdigest()
    assert len(rows) == 3
    # Join independently read original, unstripped Source bytes.
    rows = [{**row, "raw_fence_body_sha256": raw} for row in rows]
    figures = project / "output/figures"
    for consumer in ("pdf", "portable"):
        occurrences = _inline_outputs(rows, consumer, figures, reader, scope)
        assert all(item.raw_sha256 == raw and item.consumer == consumer for item in occurrences)
        assert len({item.output for item in occurrences}) == 3
        assert len({item.normalized_sha256 for item in occurrences}) == 1
    for changes in ({"ordinal": 4}, {"png": rows[0]["png"]}, {"raw_fence_body_sha256": ""}):
        with pytest.raises(ValueError, match="exact hydrated"):
            _inline_outputs([*rows[:-1], {**rows[-1], **changes}], "pdf", figures, reader, scope)


def test_office_visibility_requires_positive_source_ink_and_both_bound_pixels() -> None:
    import time
    from io import BytesIO

    from PIL import Image

    from infrastructure.reporting.native_format_pdf_source_decode_bounds import SourceImageDecodeBudget
    from infrastructure.reporting.native_mermaid_office_obligations import _visible_ink
    from infrastructure.reporting.native_office_diagram_visibility import inspect_diagram_visible_pixels

    root = REPO / "projects/templates/template_textbook/output/figures/mermaid_inline"
    data = (root / "inline_mermaid_0001_cfd4b27bda2f.png").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with Image.open(BytesIO(data)) as image:
        crop = (0, 0, *image.size)
    evidence = inspect_diagram_visible_pixels(
        data, data, crop, budget=SourceImageDecodeBudget(2), deadline=time.monotonic() + 10
    )
    assert _visible_ink(evidence, digest, digest)
    assert not _visible_ink(evidence, digest, "other-page")
    assert not _visible_ink(evidence, "other-stencil", digest)
    for changes in ({"source_ink_pixels": 0}, {"changed_source_pixels": 1}):
        assert not _visible_ink({**evidence, **changes}, digest, digest)


def test_office_source_reference_cannot_grant_its_own_enclosing_evidence() -> None:
    from infrastructure.reporting.native_mermaid_office_obligations import office_mermaid_obligations
    from infrastructure.reporting.native_mermaid_source_reference import REMAINING_ADMISSION, SCHEMA

    reference = {"schema_version": SCHEMA, "remaining_admission": list(REMAINING_ADMISSION)}
    source = {"mermaid": {"reference": reference}}
    observer = {"office_complete_source": {"reference": {"source": source}}}
    assert office_mermaid_obligations(observer) == REMAINING_ADMISSION
    for changed in ([], list(REMAINING_ADMISSION[:-1]), list(reversed(REMAINING_ADMISSION))):
        reference["remaining_admission"] = changed
        with pytest.raises(ValueError, match="explicit residual roster"):
            office_mermaid_obligations(observer)


def test_mermaid_ink_uses_observed_glyph_baselines_and_every_clip_edge() -> None:
    from infrastructure.reporting.native_mermaid_glyph_enclosures import _baseline, _contains

    svg = {
        "kind": "svg-character-positions",
        "screen": [2, 0, 0, 3, 7, 1],
        "includes_descendant_svg_text": False,
        "characters": [{"ordinal": 0, "start": [12, 3], "rotation": 0}],
    }
    assert _baseline(svg, 0) == (31, 10)
    for matrix in (None, [1, 0, 1, 1, 0, 0], [0, 0, 0, 1, 0, 0], [1, 0, 0, 1, float("nan"), 0]):
        with pytest.raises(ValueError, match="Source"):
            _baseline({**svg, "screen": matrix}, 0)
    html = {
        "kind": "html-original-text-ranges",
        "text": "AB",
        "screen": [1, 0, 0, 1, 0, 0],
        "baseline": 22,
        "characters": [
            {"ordinal": 0, "character": "A", "boxes": [{"x": 10, "y": 12, "height": 12}]},
            {"ordinal": 1, "character": "B", "boxes": [{"x": 25, "y": 26, "height": 12}]},
        ],
    }
    assert _baseline(html, 1) == (25, 36)
    with pytest.raises(ValueError, match="Source"):
        _baseline({**html, "baseline": None}, 0)
    root = {"x": 2, "y": 3, "width": 12, "height": 7}
    assert _contains(root, [2, 3, 14, 10])
    for bounds in ([1, 3, 14, 10], [2, 2, 14, 10], [2, 3, 15, 10], [2, 3, 14, 11]):
        assert not _contains(root, [float(n) for n in bounds])
