from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from data_descriptor import (
    build_publication_receipt,
    build_descriptor_report,
    build_release_bundle_manifest,
    descriptor_fingerprint,
    summarize_field_constraints,
    validate_descriptor,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

FIELD_NAMES = ["sample_id", "subject_id", "group", "value", "collected_on", "instrument"]


def load_fixture() -> dict[str, Any]:
    return cast(
        "dict[str, Any]",
        json.loads((PROJECT_ROOT / "data" / "example_descriptor.json").read_text(encoding="utf-8")),
    )


def _field_index(name: str) -> int:
    return FIELD_NAMES.index(name)


class TestReadinessReport:
    """Readiness reporting over the shipped fixture."""

    def test_valid_descriptor_builds_readiness_report(self) -> None:
        descriptor = load_fixture()

        report = build_descriptor_report(descriptor)

        assert report.valid is True
        assert report.readiness_score == 1.0
        assert report.field_count == 6
        assert report.file_count == 2
        assert report.schema_fingerprint == descriptor_fingerprint(descriptor)
        assert report.findings == ()

    def test_schema_fingerprint_is_order_independent(self) -> None:
        descriptor = load_fixture()
        reordered = {**descriptor, "fields": list(reversed(descriptor["fields"]))}

        assert descriptor_fingerprint(descriptor) == descriptor_fingerprint(reordered)


class TestNegativeControls:
    """Validator emits specific codes for deliberately-broken descriptors."""

    def test_invalid_descriptor_reports_specific_errors_and_warnings(self) -> None:
        descriptor = load_fixture()
        descriptor.pop("license")
        descriptor["files"][0]["checksum"] = "sha256:not-valid"
        descriptor["files"][0]["rows"] = 0
        descriptor["fields"].append({"name": "value", "type": "opaque", "nullable": True})
        descriptor["primary_key"] = ["missing_id"]
        descriptor["provenance"] = [{"step": "collect", "agent": "fixture"}]

        findings = validate_descriptor(descriptor)
        codes = {finding.code for finding in findings}
        report = build_descriptor_report(descriptor)

        assert {"missing_top_level", "missing_license", "bad_checksum", "duplicate_field"} <= codes
        assert {"unknown_field_type", "nonpositive_rows", "thin_provenance"} <= codes
        assert "unknown_primary_key" in codes
        assert report.valid is False
        assert report.readiness_score < 1.0

    @pytest.mark.parametrize(
        "fields",
        [
            None,
            True,
            7,
            1.5,
            {"name": "sample_id", "type": "string", "nullable": False},
            "sample_id",
        ],
        ids=["null", "boolean", "integer", "number", "mapping", "string"],
    )
    def test_malformed_fields_report_findings(self, fields: object) -> None:
        descriptor = load_fixture()
        descriptor["fields"] = fields

        findings = validate_descriptor(descriptor)
        report = build_descriptor_report(descriptor)
        manifest = build_release_bundle_manifest(descriptor)

        assert {finding.code for finding in findings if finding.severity == "error"} == {
            "missing_fields",
            "unknown_primary_key",
        }
        assert report.findings == findings
        assert report.valid is False
        assert report.field_count == 0
        assert report.file_count == 2
        assert report.schema_fingerprint == descriptor_fingerprint({"fields": []})
        assert manifest["valid"] is False
        assert manifest["field_count"] == 0
        assert manifest["schema_fingerprint"] == report.schema_fingerprint

    @pytest.mark.parametrize(
        "primary",
        ["sample_id", {"sample_id": 1}, 0, None, False, "", {}, [""], [" "], ["sample_id", 1], [[]], [{}]],
    )
    def test_malformed_primary_key_is_one_shape_error(self, primary: object) -> None:
        descriptor = load_fixture()
        descriptor["primary_key"] = primary
        report = build_descriptor_report(descriptor)

        assert not report.valid
        assert [(item.severity, item.code) for item in report.findings] == [("error", "bad_primary_key")]

    def test_empty_key_is_optional_and_composite_keys_check_each_field(self) -> None:
        descriptor = load_fixture()
        descriptor["primary_key"] = []
        assert [(item.severity, item.code) for item in validate_descriptor(descriptor)] == [
            ("warning", "missing_primary_key")
        ]
        descriptor["primary_key"] = ["sample_id", "subject_id"]
        assert not validate_descriptor(descriptor)
        descriptor["primary_key"].append("absent")
        assert [item.code for item in validate_descriptor(descriptor)] == ["unknown_primary_key"]

    @pytest.mark.parametrize("key", ["minimum", "maximum"])
    @pytest.mark.parametrize("bound", [True, False, float("nan"), float("inf"), float("-inf")])
    def test_invalid_bound_cannot_count_as_a_release_constraint(self, key: str, bound: object) -> None:
        descriptor = load_fixture()
        index = _field_index("value")
        constraints: dict[str, object] = {"minimum": 1, "maximum": 0}
        constraints[key] = bound
        descriptor["fields"][index]["constraints"] = constraints

        manifest = build_release_bundle_manifest(descriptor)

        assert not manifest["valid"]
        assert [finding["code"] for finding in manifest["findings"]] == ["bad_numeric_bound"]
        assert key in manifest["findings"][0]["message"]
        assert manifest["field_constraints"][index]["has_bounds"] is False

    @pytest.mark.parametrize("bounds", [{"minimum": 0}, {"maximum": 0.5}, {"minimum": -1.5, "maximum": 10**350}])
    def test_finite_numeric_bounds_are_valid(self, bounds: dict[str, int | float]) -> None:
        descriptor = load_fixture()
        index = _field_index("value")
        descriptor["fields"][index]["constraints"] = bounds
        assert build_descriptor_report(descriptor).valid
        assert summarize_field_constraints(descriptor)[index].has_bounds

    @pytest.mark.parametrize("value", [True, False, float("nan"), float("inf")])
    def test_invalid_bound_on_text_field_is_still_an_error(self, value: object) -> None:
        descriptor = load_fixture()
        index = _field_index("sample_id")
        descriptor["fields"][index]["constraints"] = {"minimum": value}
        report = build_descriptor_report(descriptor)
        assert not report.valid
        assert ("error", "bad_numeric_bound") in {(item.severity, item.code) for item in report.findings}
        assert not summarize_field_constraints(descriptor)[index].has_bounds

        descriptor["fields"][index]["constraints"] = {"minimum": 1}
        report = build_descriptor_report(descriptor)
        assert report.valid
        assert [(item.severity, item.code) for item in report.findings] == [("warning", "bounds_on_non_numeric_field")]

    def test_non_integer_rows_are_a_structural_error(self) -> None:
        descriptor = load_fixture()
        descriptor["files"][0]["rows"] = "twelve"
        findings = validate_descriptor(descriptor)
        assert any(finding.code == "bad_row_count" and finding.severity == "error" for finding in findings)

    def test_descriptor_reports_constraint_and_path_gaps(self) -> None:
        descriptor = load_fixture()
        descriptor["files"][0]["path"] = "../private/measurements.csv"
        descriptor["files"][0]["media_type"] = "application/octet-stream"
        descriptor["fields"][_field_index("group")]["constraints"] = {"allowed_values": []}
        descriptor["fields"][_field_index("value")].pop("unit")
        descriptor["fields"][_field_index("value")]["constraints"] = {"minimum": 10, "maximum": 1}

        codes = {finding.code for finding in validate_descriptor(descriptor)}

        assert "unsafe_file_path" in codes
        assert "unknown_media_type" in codes
        assert "bad_allowed_values" in codes
        assert "missing_unit" in codes
        assert "invalid_numeric_range" in codes

    def test_non_csv_media_requires_justification(self) -> None:
        descriptor = load_fixture()
        descriptor["files"][0]["media_type"] = "application/json"
        codes = {finding.code for finding in validate_descriptor(descriptor)}
        assert "media_justification_missing" in codes
        descriptor["files"][0]["justification"] = "Real JSON API payload required by the forked dataset."
        assert "media_justification_missing" not in {finding.code for finding in validate_descriptor(descriptor)}

    def test_descriptor_reports_missing_sections_and_file_key_gaps(self) -> None:
        empty = {"name": "broken", "version": "0.1.0", "license": "", "files": [], "fields": [], "provenance": []}
        descriptor = load_fixture()
        descriptor["files"] = [
            {
                "path": "",
                "media_type": "text/csv",
                "checksum": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                "rows": 1,
            },
            {
                "path": "",
                "media_type": "text/csv",
                "checksum": "sha256:ccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
                "rows": 1,
            },
            {
                "media_type": "text/csv",
                "checksum": "sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
                "rows": 1,
            },
        ]

        empty_codes = {finding.code for finding in validate_descriptor(empty)}
        file_codes = {finding.code for finding in validate_descriptor(descriptor)}

        assert {"missing_license", "missing_files", "missing_fields"} <= empty_codes
        assert "missing_file_key" in file_codes
        assert "missing_file_path" in file_codes
        assert "duplicate_file_path" in file_codes

    def test_descriptor_reports_malformed_constraint_shapes_and_types(self) -> None:
        descriptor = load_fixture()
        descriptor["fields"] = [
            "not-a-mapping",
            {"name": "category", "type": "category", "nullable": False, "constraints": "not-a-mapping"},
            {
                "name": "numeric",
                "type": "number",
                "nullable": False,
                "constraints": {"minimum": "low", "maximum": "high"},
            },
            {
                "name": "event_date",
                "type": "date",
                "nullable": False,
                "constraints": {"minimum": 1, "pattern": "^2026-"},
            },
        ]

        summaries = summarize_field_constraints({"fields": "not-a-list"})
        mixed_summaries = summarize_field_constraints(descriptor)
        codes = {finding.code for finding in validate_descriptor(descriptor)}

        assert summaries == ()
        assert [summary.name for summary in mixed_summaries] == ["category", "numeric", "event_date"]
        assert {"invalid_field_entry", "bad_constraints", "missing_unit"} <= codes
        assert "bad_numeric_bound" in codes
        assert "bounds_on_non_numeric_field" in codes
        assert "pattern_on_non_text_field" in codes

    def test_descriptor_rejects_non_mapping_file_and_field_entries(self) -> None:
        descriptor = {
            "name": "broken",
            "version": "0.1.0",
            "license": "CC0-1.0",
            "files": ["not-a-mapping"],
            "fields": ["not-a-mapping"],
            "provenance": [],
        }

        codes = {finding.code for finding in validate_descriptor(descriptor)}

        assert "invalid_file_entry" in codes
        assert "invalid_field_entry" in codes
        assert "missing_primary_key" in codes


class TestReleaseManifest:
    """Field constraints flow through into the metadata-only release manifest."""

    def test_publication_receipt_requires_real_owner_attestation(self) -> None:
        descriptor = load_fixture()
        with pytest.raises(ValueError, match="owner authority"):
            build_publication_receipt(descriptor, artifact_digest="a" * 64)
        authority = {
            "status": "approved",
            "authority": "dataset-owner",
            "receipt_id": "owner-1",
            "repository": "example/real-fork",
            "payload_digest": "a" * 64,
            "evidence_type": "owner_attestation",
        }
        receipt = build_publication_receipt(descriptor, artifact_digest="a" * 64, authority_receipt=authority)
        assert receipt["status"] == "approved"
        authority["repository"] = "synthetic-fixture"
        with pytest.raises(ValueError, match="synthetic"):
            build_publication_receipt(descriptor, artifact_digest="a" * 64, authority_receipt=authority)

    def test_field_constraints_are_summarized_and_exported_to_release_manifest(self) -> None:
        descriptor = load_fixture()

        summaries = summarize_field_constraints(descriptor)
        manifest = build_release_bundle_manifest(descriptor)
        value_index = _field_index("value")

        assert [summary.name for summary in summaries] == FIELD_NAMES
        assert summaries[_field_index("group")].allowed_values_count == 2
        assert summaries[value_index].unit == "normalized_score"
        assert summaries[value_index].has_bounds is True
        assert manifest["valid"] is True
        assert manifest["release_boundary"] == "metadata-and-checksums-only"
        assert manifest["field_constraints"][value_index]["unit"] == "normalized_score"
        assert manifest["files"][0]["path"] == "fixtures/measurements.csv"
        assert manifest["provenance_steps"] == ("collect", "clean", "validate", "package")
