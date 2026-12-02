"""Tests for infrastructure.reference.citation.cli (real subprocess + tmp files)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "infrastructure.reference.citation.cli", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )


def test_cli_validate_passes_on_exemplar():
    bibfile = REPO_ROOT / "projects" / "templates" / "template_code_project" / "manuscript" / "references.bib"
    result = _run(["validate", str(bibfile)])
    assert result.returncode == 0, result.stderr


def test_cli_validate_strict_flags_missing_fields(tmp_path: Path):
    bib = tmp_path / "bad.bib"
    bib.write_text("@article{k, title={Only title}}\n", encoding="utf-8")
    result = _run(["validate", str(bib), "--strict"])
    # Missing author + year → strict exit code 1.
    assert result.returncode == 1


def test_cli_validate_strict_accepts_editor_only_and_author_only_books(tmp_path: Path):
    valid_bib = tmp_path / "books_ok.bib"
    valid_bib.write_text(
        "@book{naur_randell1969, editor={Peter Naur and Brian Randell}, title={Software Engineering}, year={1969}}\n"
        "@book{swebok2024, editor={Washizaki, Hironori}, title={SWEBOK v4}, year={2024}}\n"
        "@book{knuth1997, author={Donald E. Knuth}, title={The Art of Computer Programming}, year={1997}}\n",
        encoding="utf-8",
    )
    ok = _run(["validate", str(valid_bib), "--strict"])
    assert ok.returncode == 0, ok.stderr

    no_creator = tmp_path / "book_missing_creator.bib"
    no_creator.write_text(
        "@book{empty_creator, title={Anonymous}, year={2024}}\n",
        encoding="utf-8",
    )
    res_no_creator = _run(["validate", str(no_creator), "--strict"])
    assert res_no_creator.returncode == 1
    assert "author or editor" in (res_no_creator.stdout + res_no_creator.stderr)

    blank_creator = tmp_path / "book_blank_creator.bib"
    blank_creator.write_text(
        "@book{blank_creator, author={   }, editor={}, title={Blank}, year={2024}}\n",
        encoding="utf-8",
    )
    res_blank = _run(["validate", str(blank_creator), "--strict"])
    assert res_blank.returncode == 1
    assert "author or editor" in (res_blank.stdout + res_blank.stderr)

    missing_title = tmp_path / "book_missing_title.bib"
    missing_title.write_text(
        "@book{no_title, editor={Jane Doe}, year={2024}}\n",
        encoding="utf-8",
    )
    assert _run(["validate", str(missing_title), "--strict"]).returncode == 1

    missing_year = tmp_path / "book_missing_year.bib"
    missing_year.write_text(
        "@book{no_year, editor={Jane Doe}, title={Edited Book}}\n",
        encoding="utf-8",
    )
    assert _run(["validate", str(missing_year), "--strict"]).returncode == 1

    article_editor_only = tmp_path / "article_editor_only.bib"
    article_editor_only.write_text(
        "@article{ed_art, editor={Jane Doe}, title={Article Title}, year={2024}}\n",
        encoding="utf-8",
    )
    assert _run(["validate", str(article_editor_only), "--strict"]).returncode == 1


def test_cli_format_round_trips(tmp_path: Path):
    src = tmp_path / "in.bib"
    src.write_text(
        '@article{k,\ntitle = "Hello",\nauthor= {Alice and Bob},\nyear=2024,\n}\n',
        encoding="utf-8",
    )
    out = tmp_path / "out.bib"
    result = _run(["format", str(src), "--output", str(out)])
    assert result.returncode == 0, result.stderr
    formatted = out.read_text(encoding="utf-8")
    assert "@article{k,\n" in formatted
    assert "  title={Hello}," in formatted
    assert "  author={Alice and Bob}," in formatted
    assert "  year={2024}\n" in formatted  # last field, no trailing comma


def test_cli_convert_emits_bibtex(tmp_path: Path):
    papers = [
        {
            "id": "doi:10.1/x",
            "title": "Adam: A method for stochastic optimization",
            "authors": ["Kingma, Diederik P", "Ba, Jimmy"],
            "year": 2014,
            "doi": "10.1/x",
            "venue": "ICLR",
            "venue_type": "conference",
        }
    ]
    in_path = tmp_path / "papers.json"
    in_path.write_text(json.dumps({"papers": papers}), encoding="utf-8")
    out_path = tmp_path / "out.bib"
    result = _run(["convert", str(in_path), str(out_path)])
    assert result.returncode == 0, result.stderr
    text = out_path.read_text(encoding="utf-8")
    assert "@inproceedings{" in text
    assert "kingma2014adam" in text
    assert "booktitle={ICLR}" in text


def test_cli_convert_to_stdout(tmp_path: Path):
    papers = [{"id": "x", "title": "T", "authors": ["Smith, A"], "year": 2024}]
    in_path = tmp_path / "p.json"
    in_path.write_text(json.dumps(papers), encoding="utf-8")
    result = _run(["convert", str(in_path), "-"])
    assert result.returncode == 0, result.stderr
    assert "@article{smith2024" in result.stdout


def test_cli_schema_emits_valid_json():
    result = _run(["schema"])
    assert result.returncode == 0, result.stderr
    schema = json.loads(result.stdout)
    assert "prog" in schema
    # The schema subcommand and existing subcommands appear in the contract.
    assert "subcommands" in schema
    for expected in ("validate", "format", "convert", "schema"):
        assert expected in schema["subcommands"]
