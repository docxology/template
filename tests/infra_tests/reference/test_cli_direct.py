"""Direct-call CLI tests for citation module — exercise main() in-process for
coverage (subprocess tests in test_cli.py validate end-to-end behaviour).
"""

from __future__ import annotations

import json
from pathlib import Path


from infrastructure.reference.citation.cli import build_parser, main


REPO_ROOT = Path(__file__).resolve().parents[3]
EXEMPLAR = REPO_ROOT / "projects" / "templates" / "template_code_project" / "manuscript" / "references.bib"


def test_validate_passes_on_exemplar(capsys):
    rc = main(["validate", str(EXEMPLAR)])
    assert rc == 0


def test_validate_strict_flags_missing(tmp_path: Path):
    bib = tmp_path / "bad.bib"
    bib.write_text("@article{k, title={Only title}}\n", encoding="utf-8")
    assert main(["validate", str(bib), "--strict"]) == 1


def test_validate_non_strict_returns_zero_on_warnings(tmp_path: Path):
    bib = tmp_path / "bad.bib"
    bib.write_text("@article{k, title={T}}\n", encoding="utf-8")
    assert main(["validate", str(bib)]) == 0


def test_validate_returns_2_on_parse_error(tmp_path: Path):
    bib = tmp_path / "bad.bib"
    bib.write_text("@article{k, title={Unterminated", encoding="utf-8")
    assert main(["validate", str(bib)]) == 2


def test_format_overwrites_in_place(tmp_path: Path):
    src = tmp_path / "in.bib"
    src.write_text(
        '@article{k, title="Hi", author={Alice and Bob}, year=2024,}\n',
        encoding="utf-8",
    )
    assert main(["format", str(src)]) == 0
    formatted = src.read_text(encoding="utf-8")
    assert "  title={Hi}," in formatted
    assert "  year={2024}\n" in formatted


def test_format_writes_to_output_path(tmp_path: Path):
    src = tmp_path / "in.bib"
    src.write_text("@article{k, title={Hi}}\n", encoding="utf-8")
    out = tmp_path / "out.bib"
    assert main(["format", str(src), "--output", str(out)]) == 0
    assert out.exists()


def test_convert_papers_list_format(tmp_path: Path):
    in_path = tmp_path / "p.json"
    in_path.write_text(
        json.dumps([{"id": "x", "title": "T", "authors": ["Smith, A"], "year": 2024}]),
        encoding="utf-8",
    )
    out_path = tmp_path / "out.bib"
    assert main(["convert", str(in_path), str(out_path)]) == 0
    assert "@article{smith2024" in out_path.read_text(encoding="utf-8")


def test_convert_dict_wrapper_format(tmp_path: Path):
    in_path = tmp_path / "p.json"
    in_path.write_text(
        json.dumps({"papers": [{"id": "x", "title": "T", "authors": ["Smith, A"], "year": 2024}]}),
        encoding="utf-8",
    )
    out_path = tmp_path / "out.bib"
    assert main(["convert", str(in_path), str(out_path)]) == 0


def test_convert_to_stdout_dash(tmp_path: Path, capsys):
    in_path = tmp_path / "p.json"
    in_path.write_text(
        json.dumps([{"id": "x", "title": "T", "authors": ["Smith, A"], "year": 2024}]),
        encoding="utf-8",
    )
    assert main(["convert", str(in_path), "-"]) == 0
    captured = capsys.readouterr()
    assert "@article{smith2024" in captured.out


def test_convert_invalid_payload_returns_2(tmp_path: Path):
    in_path = tmp_path / "p.json"
    in_path.write_text(json.dumps({"not_papers": []}), encoding="utf-8")
    out_path = tmp_path / "out.bib"
    assert main(["convert", str(in_path), str(out_path)]) == 2


def test_build_parser_returns_argparse():
    import argparse

    parser = build_parser()
    assert isinstance(parser, argparse.ArgumentParser)


def test_format_preserves_source_expressions_and_directives(tmp_path: Path):
    source = tmp_path / "paper.bib"
    expressions = [
        r"{A study of {DNA} and M{\"o}bius maps in $\alpha$-space}",
        'jan # "~1" # suffix',
        "journalname",
        "{2023}",
    ]
    directives = '% attribution\r\n@string{journalname = "A journal"}\r\n@preamble{"prefix"}\r\n'
    fields = ", ".join(f"{k} = {v}" for k, v in zip(("title", "month", "journal", "year"), expressions, strict=True))
    source.write_bytes((directives + "@article{DNA, " + fields + "}\r\n").encode())
    source.chmod(0o600)
    assert main(["format", str(source)]) == 0
    first = source.read_bytes()
    assert first.startswith(directives.encode())
    for expr in expressions:
        assert expr.encode() in first
    assert first.endswith(b"  year={2023}\r\n}\r\n")
    assert source.stat().st_mode & 0o777 == 0o600
    assert main(["format", str(source)]) == 0
    assert source.read_bytes() == first


def test_format_refuses_partial_parse_before_writing(tmp_path: Path):
    source, out = tmp_path / "paper.bib", tmp_path / "previous.bib"
    out.write_bytes(b"previous")
    for bad in ("title={Hi} year=2020}", "title={Hi}", "title=jan # }", "title={Hi}, % note\nyear=2020}"):
        original = ("@article{a,title={first}}\n@misc{k," + bad).encode()
        source.write_bytes(original)
        assert main(["format", str(source)]) == 1
        assert main(["format", str(source), "-o", str(out)]) == 1
        assert source.read_bytes() == original and out.read_bytes() == b"previous"


def test_format_validates_directives_and_quoted_groups_before_writing(tmp_path: Path):
    source, out = tmp_path / "paper.bib", tmp_path / "previous.bib"
    out.write_bytes(b"previous")
    for directive in ("@string{journal = }", '@preamble{"broken" # }', '@book{k,title="unclosed {group",author="a"}'):
        original = (directive + '\n@misc{j,title="ok"}').encode()
        source.write_bytes(original)
        assert main(["format", str(source), "-o", str(out)]) == 1
        assert main(["format", str(source)]) == 1
        assert source.read_bytes() == original and out.read_bytes() == b"previous"
    valid = '@string(journal = "A" # other)\n@preamble{prefix # "text"}\n'
    source.write_text(valid + '@book{k,title="A {DNA} study",journal=journal}')
    assert main(["format", str(source)]) == 0
    assert source.read_text().startswith(valid)
    assert 'title="A {DNA} study"' in source.read_text()
