"""Tests for ``infrastructure.documentation.stage_table``.

Real I/O only (no mocks). Synthetic ``pipeline.yaml`` is written to ``tmp_path``
and the rendered table is asserted against the expected column structure.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from infrastructure.documentation.stage_table import (
    DEFAULT_STAGE_TABLE_TARGETS,
    build_stage_summary,
    build_stage_table,
    inject_stage_table,
    refresh_stage_tables,
)


@pytest.fixture
def synthetic_yaml(tmp_path: Path) -> Path:
    """Write a small pipeline.yaml with three stages for table assertions."""
    yaml_path = tmp_path / "pipeline.yaml"
    yaml_path.write_text(
        """
stages:
  - name: Clean Output Directories
    method: _run_clean_outputs
    tags: [core, clean]
    failure_mode: soft fail

  - name: Environment Setup
    script: scripts/pipeline/stage_00_setup.py
    depends_on: [Clean Output Directories]
    tags: [core]
    failure_mode: hard fail

  - name: LLM Translations
    script: scripts/pipeline/stage_06_llm_review.py
    args: [--translations-only]
    allow_skip: true
    tags: [llm]
    failure_mode: skipped if Ollama absent
""".strip(),
        encoding="utf-8",
    )
    return yaml_path


class TestBuildStageTable:
    """Verify column structure and stage indexing."""

    def test_table_has_four_columns(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        header_line = next(line for line in table.splitlines() if line.startswith("| Stage |"))
        # Four columns + two pipe terminators = 5 pipes.
        assert header_line.count("|") == 5
        assert "Script" in header_line
        assert "Tags" in header_line
        assert "Failure mode" in header_line

    def test_stages_are_zero_indexed(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        # First data row has stage **0** (Clean Output Directories).
        assert "| **0** Clean Output Directories" in table
        # Third data row has stage **2** (LLM Translations).
        assert "| **2** LLM Translations" in table

    def test_script_cell_uses_method_for_builtins(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        assert "built-in `_run_clean_outputs`" in table

    def test_script_cell_includes_args(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        assert "`scripts/pipeline/stage_06_llm_review.py --translations-only`" in table

    def test_failure_mode_passes_through(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        assert "skipped if Ollama absent" in table
        assert "hard fail" in table

    def test_default_failure_mode_when_missing(self, tmp_path: Path) -> None:
        """No failure_mode → falls back to a sensible default from tags."""
        yaml_path = tmp_path / "pipeline.yaml"
        yaml_path.write_text(
            "stages:\n  - name: Mystery Stage\n    script: foo.py\n    tags: [llm]\n",
            encoding="utf-8",
        )
        table = build_stage_table(yaml_path)
        assert "fresh policy-bound skip" in table
        assert "unavailable required live acceptance is blocked" in table

    def test_caption_warns_about_index_vs_filename(self, synthetic_yaml: Path) -> None:
        table = build_stage_table(synthetic_yaml)
        assert "0-based" in table
        assert "scripts/pipeline/stage_NN_*.py" in table

    def test_missing_yaml_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            build_stage_table(tmp_path / "does_not_exist.yaml")

    def test_malformed_yaml_raises(self, tmp_path: Path) -> None:
        yaml_path = tmp_path / "pipeline.yaml"
        yaml_path.write_text("not_stages: []\n", encoding="utf-8")
        with pytest.raises(ValueError):
            build_stage_table(yaml_path)


class TestInjectStageTable:
    """Verify marker round-trip and idempotence."""

    def test_round_trip_with_existing_markers(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        target.write_text(
            "# Title\n\n"
            "Some prose.\n\n"
            "<!-- BEGIN:STAGE_TABLE -->\n"
            "OLD CONTENT\n"
            "<!-- END:STAGE_TABLE -->\n\n"
            "More prose.\n",
            encoding="utf-8",
        )
        changed = inject_stage_table(target, "NEW CONTENT")
        assert changed is True
        new_text = target.read_text(encoding="utf-8")
        assert "NEW CONTENT" in new_text
        assert "OLD CONTENT" not in new_text
        # Surrounding prose preserved.
        assert "Some prose." in new_text
        assert "More prose." in new_text

    def test_idempotent_second_run(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        target.write_text(
            "<!-- BEGIN:STAGE_TABLE -->\nOLD\n<!-- END:STAGE_TABLE -->\n",
            encoding="utf-8",
        )
        first = inject_stage_table(target, "STABLE")
        second = inject_stage_table(target, "STABLE")
        assert first is True
        assert second is False  # No change on second run.

    def test_appends_when_markers_missing(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        target.write_text("# Title\n\nNo markers here.\n", encoding="utf-8")
        changed = inject_stage_table(target, "NEW BLOCK")
        assert changed is True
        text = target.read_text(encoding="utf-8")
        assert "<!-- BEGIN:STAGE_TABLE -->" in text
        assert "<!-- END:STAGE_TABLE -->" in text
        assert "NEW BLOCK" in text

    def test_custom_marker_label(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        target.write_text(
            "<!-- BEGIN:CUSTOM -->\nx\n<!-- END:CUSTOM -->\n",
            encoding="utf-8",
        )
        changed = inject_stage_table(target, "Y", marker="CUSTOM")
        assert changed is True
        assert "Y" in target.read_text(encoding="utf-8")

    def test_missing_target_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            inject_stage_table(tmp_path / "missing.md", "x")

    def test_full_roundtrip_with_real_yaml(self, synthetic_yaml: Path, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        target.write_text(
            "# Pipeline\n\n<!-- BEGIN:STAGE_TABLE -->\n_old_\n<!-- END:STAGE_TABLE -->\n",
            encoding="utf-8",
        )
        table = build_stage_table(synthetic_yaml)
        assert inject_stage_table(target, table) is True
        text = target.read_text(encoding="utf-8")
        assert "Stage" in text and "Failure mode" in text
        # Idempotence: regenerating with no input change → no diff.
        assert inject_stage_table(target, table) is False


class TestDefaultStageTableTargets:
    """Verify the canonical default-targets constant."""

    def test_is_nonempty_tuple(self) -> None:
        from infrastructure.documentation.stage_table import DEFAULT_STAGE_TABLE_TARGETS

        assert isinstance(DEFAULT_STAGE_TABLE_TARGETS, tuple)
        assert len(DEFAULT_STAGE_TABLE_TARGETS) > 0

    def test_contains_readme(self) -> None:
        from infrastructure.documentation.stage_table import DEFAULT_STAGE_TABLE_TARGETS

        assert "README.md" in DEFAULT_STAGE_TABLE_TARGETS

    def test_all_entries_are_strings(self) -> None:
        from infrastructure.documentation.stage_table import DEFAULT_STAGE_TABLE_TARGETS

        assert all(isinstance(t, str) for t in DEFAULT_STAGE_TABLE_TARGETS)

    def test_contains_agents_md(self) -> None:
        from infrastructure.documentation.stage_table import DEFAULT_STAGE_TABLE_TARGETS

        assert "AGENTS.md" in DEFAULT_STAGE_TABLE_TARGETS

    def test_defaults_reference_existing_hubs(self) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        missing = [target for target in DEFAULT_STAGE_TABLE_TARGETS if not (repo_root / target).is_file()]
        assert not missing


def test_refresh_stage_tables_previews_and_writes_real_targets(synthetic_yaml: Path, tmp_path: Path) -> None:
    target = tmp_path / "README.md"
    target.write_text(
        "# Pipeline\n\n<!-- BEGIN:STAGE_TABLE -->\nold\n<!-- END:STAGE_TABLE -->\n",
        encoding="utf-8",
    )

    preview = refresh_stage_tables(
        tmp_path,
        targets=["README.md"],
        yaml_path=synthetic_yaml,
    )
    assert preview.changed == (target,)
    assert "old" in target.read_text(encoding="utf-8")

    written = refresh_stage_tables(
        tmp_path,
        targets=["README.md"],
        yaml_path=synthetic_yaml,
        write=True,
    )
    assert written.changed == (target,)
    assert "Clean Output Directories" in target.read_text(encoding="utf-8")

    stable = refresh_stage_tables(
        tmp_path,
        targets=["README.md"],
        yaml_path=synthetic_yaml,
    )
    assert stable.unchanged == (target,)


def test_build_stage_summary_counts_default_and_core_only(tmp_path: Path) -> None:
    yaml_path = tmp_path / "pipeline.yaml"
    yaml_path.write_text(
        """
opt_in_tags: [preview]
stages:
  - name: Clean Output Directories
    method: _run_clean_outputs
    tags: [core, clean]
  - name: LLM Review
    script: llm.py
    tags: [llm]
  - name: Preview Export
    script: preview.py
    tags: [core, preview]
""",
        encoding="utf-8",
    )
    summary = build_stage_summary(yaml_path)
    assert "**3 named stages**" in summary
    assert "`--mode live` executes **2**" in summary
    assert "`--mode core` runs execute **1**" in summary
    assert "`preview`" in summary


def test_hub_docs_do_not_hardcode_stale_stage_counts() -> None:
    """Hub prose must not invent 16/14 indices that drift from pipeline.yaml."""
    repo_root = Path(__file__).resolve().parents[3]
    forbidden = (
        "declares **16**",
        "declares **16 named stages**",
        "YAML stage 14 (Executable Bundle)",
        "14 declared pipeline stages",
    )
    hubs = (
        "README.md",
        "AGENTS.md",
        "docs/RUN_GUIDE.md",
        "infrastructure/core/AGENTS.md",
        "docs/maintenance/stage-10-executable-bundle.md",
        "infrastructure/publishing/archival/README.md",
    )
    offenders: list[str] = []
    for relative in hubs:
        text = (repo_root / relative).read_text(encoding="utf-8")
        for phrase in forbidden:
            if phrase in text:
                offenders.append(f"{relative}: {phrase}")
    assert not offenders, "stale stage-count prose:\n" + "\n".join(offenders)
    assert "README.md" in DEFAULT_STAGE_TABLE_TARGETS
