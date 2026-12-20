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


def test_identical_theorems_require_their_original_roles_and_positions(tmp_path: Path) -> None:
    theorem = "\\begin{theorem}[T]\nUse \\emph{this} \\texttt{value} with \\(x\\).\n\\end{theorem}"
    source = "\n\n".join(["# Example", theorem, "Example", theorem])
    sources = (("example.md", source.encode()),)
    original = _parse(tmp_path, source)
    page = _parse(tmp_path, html_safe_markdown(source, render_citations=False))

    def check(raw: bytes) -> str:
        contract = semantic_content_contract_from_ast(PAGE, sources, raw)
        return inspect_original_source(PAGE, sources, original, contract)["status"]

    assert check(page) == "pass"
    for mutation in ("deleted", "duplicate", "number", "label", "class", "emphasis", "code", "heading", "moved"):
        doc = json.loads(page)
        blocks = doc["blocks"]
        attrs, (paragraph,) = blocks[1]["c"]
        children = paragraph["c"]
        if mutation == "deleted":
            del blocks[1]
        elif mutation == "duplicate":
            blocks.insert(1, blocks[1])
        elif mutation == "number":
            children[0]["c"][2]["c"] = "2"
        elif mutation == "label":
            attrs[0] = "thm:invented"
        elif mutation == "class":
            attrs[1].remove("theorem-box")
        elif mutation in {"emphasis", "code"}:
            tag = "Emph" if mutation == "emphasis" else "Code"
            child = next(c for c in children if c["t"] == tag)
            text = child["c"][0]["c"] if tag == "Emph" else child["c"][1]
            children[children.index(child)] = {"t": "Str", "c": text}
        elif mutation == "heading":
            blocks[0] = {"t": "Para", "c": blocks[0]["c"][2]}
        else:
            blocks[1], blocks[3] = blocks[3], blocks[1]
        assert check(json.dumps(doc).encode()) == "fail", mutation


def test_formal_edition_and_every_section_with_both_held_diagrams(tmp_path: Path) -> None:
    """Use the real source and parser outputs. Stage admission is a separate obligation."""
    import subprocess
    from hashlib import sha256

    from infrastructure.rendering._bibliography import resolve_bibliography
    from infrastructure.rendering._combined_exports import combined_source_files
    from infrastructure.rendering._paper_frontmatter import admit_paper_layout
    from infrastructure.rendering._web_mermaid_source import (
        project_web_mermaid_figures,
        web_mermaid_parser_arguments,
        web_mermaid_sources,
    )
    from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast
    from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
    from infrastructure.reporting.native_format_semantic_original import original_source_bytes
    from infrastructure.reporting.native_format_semantic_source import semantic_lua_filters, semantic_parser_options
    from infrastructure.reporting.native_html_math_ordinals import math_ordinals
    from infrastructure.reporting.native_html_registry import held_registry
    from infrastructure.reporting.native_web_mermaid_comparison import WebComparison
    from infrastructure.reporting.release_readiness_snapshot import SnapshotReader
    from infrastructure.validation.output.render_formats import render_config_manuscript_dir

    scope = "templates/template_formal"
    root = PROJECTS.parent.parent
    project = root / "projects" / scope
    directory = render_config_manuscript_dir(project)
    layout = admit_paper_layout(directory, tuple(combined_source_files(discover_manuscript_files(directory))))
    sources = tuple((path.relative_to(root).as_posix(), path.read_bytes()) for path in layout.complete)
    bibs = tuple((path.relative_to(root).as_posix(), path.read_bytes()) for path in resolve_bibliography(directory))
    bodies = tuple(body for _, body in sources)
    registry = held_registry(SnapshotReader(root), scope)
    reader, positioned = web_mermaid_parser_arguments()

    def parse(text: str, options: tuple[str, ...] = reader) -> bytes:
        pandoc = shutil.which("pandoc")
        assert pandoc
        return subprocess.run(
            [pandoc, *options],
            input=text.encode(),
            check=True,
            capture_output=True,
            cwd=tmp_path,
            env=build_bounded_env(),
            timeout=20,
        ).stdout

    def rasterize(text: str) -> tuple[bytes, str, tuple[dict[str, str], ...]]:
        first, second = parse(text), parse(text, positioned)
        diagrams = web_mermaid_sources(text, first, second)
        assert len(diagrams) == 2
        rows = []
        for item in diagrams:
            path = project / "output/figures/mermaid_inline/web" / Path(item.raster_uri).name
            assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            dsl = path.with_suffix(".mmd").read_bytes().removesuffix(b"\n")
            assert sha256(dsl).hexdigest() == item.normal_dsl_sha256
            rows.append(
                {
                    "raw_dsl_sha256": item.original_dsl_sha256,
                    "raster_uri": item.raster_uri,
                    "source_sha256": item.source_sha256,
                    "normalized_dsl_sha256": item.normal_dsl_sha256,
                }
            )
        writer = project_web_mermaid_figures(text, first, second, {item: item.raster_uri for item in diagrams})
        return first, writer, tuple(rows)

    context = compose_web_source_context(bodies, len(layout.frontmatter))
    authored, comparison, raw_rows = rasterize(context)
    _, writer, rows = rasterize(html_safe_markdown(context, render_citations=False))
    assert rows == raw_rows
    web = WebComparison(authored, parse(comparison), rows)
    options = semantic_parser_options(root, scope)
    tool = shutil.which("pandoc-crossref")
    assert tool
    for script in semantic_lua_filters(has_crossref=True):
        options.extend(["--lua-filter", str(script)])
    options.extend(["--filter", tool, *[f"--bibliography={root / name}" for name, _ in bibs]])
    options.extend(["--citeproc", "--metadata=link-citations:true"])
    resolved = parse(writer, tuple(options))

    def check(index: int | None, joined: WebComparison, full: bytes, original: bytes) -> list[int] | None:
        owned = sources if index is None else (sources[index],)
        artifact = PAGE if index is None else f"section:{Path(sources[index][0]).name}:html"
        selected = project_source_context_ast(full, bodies, index)
        projected = semantic_content_contract_from_ast(artifact, sources + bibs, selected, html_registry=registry)
        result = inspect_original_source(
            artifact,
            owned + bibs,
            original,
            projected,
            web_context=joined,
            web_comparison_ast=project_source_context_ast(joined.comparison, bodies, index),
            crossref=(sources, full),
            html_registry=registry,
        )
        if {"code": "html.original.statement"} in result["findings"]:
            return None
        assert result["status"] == "pass", (result["findings"][:3], result["blockers"][:3])
        before, after = result["contract"]["mathematical_sources"], projected.to_dict()["mathematical_sources"]
        assert len(math_ordinals(before, after, result.get("numbered_displays", {}))) == len(before) == len(after)
        return [r["statement_ordinal"] for r in projected.source_occurrences if "statement_ordinal" in r]

    whole = parse(original_source_bytes(sources).decode())
    expected = list(range(1, 16))
    assert check(None, web, resolved, whole) == expected
    parts = []
    originals = [parse(original_source_bytes((source,)).decode()) for source in sources]
    for i, local in enumerate(originals):
        numbers = check(i, web, resolved, local)
        assert numbers is not None
        parts.extend(numbers)
    assert parts == expected
    # Even a section without a statement requires intact earlier owners and diagram locations.
    last = len(sources) - 1
    for changed in (
        web._replace(occurrences=rows[::-1]),
        web._replace(comparison=web.comparison.replace(b"Affine-discipline", b"Unverified", 1)),
        web._replace(authored=web.authored.replace(b"Affine-discipline", b"Unverified", 1)),
    ):
        assert check(last, changed, resolved, originals[last]) is None
    assert check(last, web, resolved.replace(b"theorem-box", b"plain", 1), originals[last]) is None
    doc = json.loads(resolved)
    box = next(b for b in doc["blocks"] if b["t"] == "Div" and "theorem-box" in b["c"][0][1])
    box["c"][1].append(json.loads(json.dumps(box)))
    assert check(last, web, json.dumps(doc).encode(), originals[last]) is None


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


def test_compact_bookend_requires_one_table_inside_exact_paired_latex(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan

    source = (
        "~~~{=latex}\n\\begin{samepage}\n\\scriptsize\n~~~\n\n"
        "| Header |\n|--------|\n| Value  |\n\n: Caption\n\n"
        "~~~{=latex}\n\\end{samepage}\n~~~\n\nBody\n"
    )
    sources = (("compact.md", source.encode()),)
    original = _parse(tmp_path, source)
    contract = semantic_content_contract_from_ast(PAGE, sources, original)
    plan = compile_pdf_semantic_plan("manuscript:pdf", sources, original)
    assert not contract.blockers
    assert [b.kind for b in contract.blocks] == ["bookend", "bookend", "bookend", "body"]
    assert [b.kind for b in plan.text] == ["caption", "bookend", "bookend", "body"]
    assert plan.tables[0]["context"] == "bookend"
    assert plan.text[-1].tokens == ("Body",)

    for mutation in ("stray", "payload", "unclosed", "mismatch", "format", "nested", "prose", "ordinary"):
        document = json.loads(original)
        blocks = document["blocks"]
        start, _, end, body = blocks
        if mutation == "stray":
            start["c"][1] = r"\scriptsize"
        elif mutation == "payload":
            start["c"][1] += r"\caption{unseen}"
        elif mutation == "unclosed":
            blocks.remove(end)
        elif mutation == "mismatch":
            end["c"][1] += "\n\\newpage"
        elif mutation == "format":
            end["c"][0] = "tex"
        elif mutation == "nested":
            blocks.insert(0, start)
            blocks.insert(-1, end)
        elif mutation == "prose":
            blocks.insert(1, body)
        else:
            start["c"][1] = r"\begin{samepage}"
        altered = json.dumps(document).encode()
        rejected = semantic_content_contract_from_ast(PAGE, sources, altered)
        changed = compile_pdf_semantic_plan("manuscript:pdf", sources, altered)
        assert bool(rejected.blockers) == (mutation != "ordinary"), mutation
        assert all(b.kind != "bookend" for b in (*rejected.blocks, *changed.text)), mutation
        assert changed.tables[0]["context"] == "body", mutation


def test_full_transmission_pages_leave_the_manuscript_body_ordered(tmp_path: Path) -> None:
    from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan

    directory = PROJECTS / "template_template/output/manuscript"
    opening = (directory / "00_00_transmission_begin.md").read_text(encoding="utf-8")
    ending = (directory / "99_zz_transmission_end.md").read_text(encoding="utf-8")
    text = "\n\n".join([opening, "Ordered body.", ending])
    sources = (("transmission.md", text.encode()),)
    original = _parse(tmp_path, text)
    contract = semantic_content_contract_from_ast(PAGE, sources, original)
    plan = compile_pdf_semantic_plan("manuscript:pdf", sources, original)
    for rows in (contract.blocks, plan.text):
        for title in ("BEGINNING", "END"):
            (heading,) = (b for b in rows if b.tokens == (title, "OF", "TRANSMISSION"))
            assert heading.kind == "bookend"
        (body,) = (b for b in rows if b.tokens == ("Ordered", "body", "."))
        assert body.kind == "body"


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
