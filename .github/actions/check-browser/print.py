"""Actual Pandoc print-to-web checks, independent of admission of any publication."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.rendering._web_markdown_preprocess import html_safe_markdown
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_semantic_original import inspect_original_source

PROJECTS = Path(__file__).resolve().parents[3] / "projects/templates"
PAGE = "manuscript:html"


def _parse(root: Path, text: str, target: str = "json", *, crossref: bool = False) -> bytes:
    source = root / "source.md"
    source.write_text(text, encoding="utf-8")
    pandoc = shutil.which("pandoc")
    assert pandoc
    args = [pandoc, str(source), "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=" + target]
    if crossref:
        tool = shutil.which("pandoc-crossref")
        assert tool
        args.extend(["--filter", tool])
    run = run_bounded_subprocess(args, cwd=root, env=build_bounded_env(), timeout=20)
    assert run.original_returncode == run.returncode == 0, run.stderr
    assert not run.timed_out and not run.custody_refused
    return run.stdout.encode()


def test_visible_matrix_caption_retains_first_table_and_print_label(tmp_path: Path) -> None:
    path = PROJECTS / "template_template/manuscript/08f_appendix_matrix.md"
    source = path.read_text(encoding="utf-8")
    sources = ((path.name, source.encode()),)
    raw = _parse(tmp_path, source)
    before = semantic_content_contract_from_ast(PAGE, sources, raw)
    assert not before.blockers
    first, second = before.table_sources
    assert first["caption_block_ids"] and not second["caption_block_ids"]
    assert len(first["rows"]) == len(second["rows"]) == 15
    web = _parse(tmp_path, source, "html", crossref=True)
    assert b'<table id="tab:comparative-matrix">' in web
    assert b"<caption>Support for 14 capabilities" in web
    assert rb"\label{tab:comparative-matrix}" in _parse(tmp_path, source, "latex", crossref=True)
    changed = json.loads(raw)
    table = next(b for b in changed["blocks"] if b["t"] == "Table")
    table["c"][1][1].clear()
    after = semantic_content_contract_from_ast(PAGE, sources, json.dumps(changed).encode())
    assert any(
        f["code"] == "html.original.content" for f in inspect_original_source(PAGE, sources, raw, after)["findings"]
    )


def test_original_formal_statements_are_visible_and_formula_exact(tmp_path: Path) -> None:
    grammar = re.compile(r"^\\begin\{(theorem|hypothesis|definition|proposition)\}.*?^\\end\{\1\}$", re.M | re.S)
    statements = [
        match[0]
        for p in sorted((PROJECTS / "template_formal/manuscript").glob("0*.md"))
        for match in grammar.finditer(p.read_text(encoding="utf-8"))
    ]
    assert len(statements) == 15
    source = "\n\n".join(statements)
    sources = (("formal.md", source.encode()),)
    raw = _parse(tmp_path, source)
    projected = _parse(tmp_path, html_safe_markdown(source, render_citations=False))
    after = semantic_content_contract_from_ast(PAGE, sources, projected)
    assert not after.blockers
    assert inspect_original_source(PAGE, sources, raw, after)["status"] == "pass"
    assert any(tex == r"\texttt{seed\_base}=0" for _, tex in after.mathematical_sources)
    assert len([b for b in json.loads(projected)["blocks"] if b["t"] == "Div"]) == 15
    for term, replacement in ((b"Hypothesis", b"Theorem"), (b"affine-discipline", b"wrong"), (b"0.05", b"0.95")):
        changed = projected.replace(term, replacement, 1)
        assert changed != projected
        invalid = semantic_content_contract_from_ast(PAGE, sources, changed)
        assert invalid.blockers, term


def test_exact_layout_commands_and_unsupported_payloads(tmp_path: Path) -> None:
    body = (PROJECTS / "template_autopoiesis/manuscript/03_results.md").read_text(encoding="utf-8")
    breaks = [s for s in body.splitlines() if s == r"\clearpage"]
    assert len(breaks) == 2
    source = "\n\n".join([*breaks, r"\begingroup\footnotesize", "Visible evidence.", r"\endgroup"])
    sources = (("results.md", source.encode()),)
    contract = semantic_content_contract_from_ast(PAGE, sources, _parse(tmp_path, source))
    assert not contract.blockers
    assert len([row for row in contract.source_occurrences if row["tag"] == "RawBlock"]) == 4
    assert contract.blocks[0].tokens == ("Visible", "evidence", ".")
    for changed in (
        source.replace(r"\endgroup", ""),
        source.replace(r"\clearpage", r"\clearpage\caption{Missing}"),
        source + "\n\n<!-- unrecognized -->",
        source + "\n\n" + r"\bibliography{references}",
    ):
        bad = semantic_content_contract_from_ast(PAGE, (("results.md", changed.encode()),), _parse(tmp_path, changed))
        assert bad.blockers


def test_transmission_headings_and_print_only_metadata(tmp_path: Path) -> None:
    title = "BEGINNING OF TRANSMISSION"
    src = "```{=latex}\n\\section*{" + title + "}\\label{beginning-of-transmission}\n```\n\nBody"
    sources = (("opening.md", src.encode()),)
    original = _parse(tmp_path, src)
    for text in (src, src.replace(title, "WRONG")):
        page = _parse(tmp_path, html_safe_markdown(text))
        contract = semantic_content_contract_from_ast(PAGE, sources, page)
        result = inspect_original_source(PAGE, sources, original, contract)
        assert (result["status"] == "pass") == (text == src)
    front = (PROJECTS / "template_textbook/manuscript/front_matter.md").read_text(encoding="utf-8")
    for text in (
        front,
        front.replace("setspace", "graphicx"),
        front.replace("{setspace}", r"{setspace}\input{unknown}"),
    ):
        raw = _parse(tmp_path, text)
        original_contract = semantic_content_contract_from_ast(PAGE, (("front.md", text.encode()),), raw)
        assert bool(original_contract.metadata_placements) == (text != front)
        assert ("header-includes:" in html_safe_markdown(text)) == (text != front)
