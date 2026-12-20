"""Real Pandoc diagnostics for equation ownership. No native admission is granted."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from infrastructure.core.execution_boundary import build_bounded_env, run_bounded_subprocess
from infrastructure.rendering._bibliography import resolve_bibliography
from infrastructure.rendering._combined_exports import combined_source_files
from infrastructure.rendering._paper_frontmatter import admit_paper_layout
from infrastructure.rendering._web_markdown_preprocess import html_safe_markdown
from infrastructure.rendering._web_source_context import compose_web_source_context, project_source_context_ast
from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
from infrastructure.reporting.native_format_semantic_original import inspect_original_source, original_source_bytes
from infrastructure.reporting.native_format_semantic_source import semantic_lua_filters, semantic_parser_options
from infrastructure.reporting.native_html_math_ordinals import math_ordinals, numbered_role

Sources = tuple[tuple[str, bytes], ...]
READER = ["--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"]


def _parse(directory: Path, content: bytes, options: list[str]) -> bytes:
    path = directory / "source.md"
    path.write_bytes(content)
    pandoc = shutil.which("pandoc")
    assert pandoc
    result = run_bounded_subprocess([pandoc, str(path), *options], cwd=directory, env=build_bounded_env(), timeout=45)
    assert result.original_returncode == result.returncode == 0, result.stderr
    assert not result.timed_out and not result.custody_refused
    return result.stdout.encode()


def _filtered(directory: Path, bodies: tuple[bytes, ...], args: list[str], front: int = 0, bibs: Sources = ()) -> bytes:
    crossref = shutil.which("pandoc-crossref")
    assert crossref
    options = list(args)
    for lua in semantic_lua_filters(has_crossref=True):
        options.extend(["--lua-filter", str(lua)])
    options.extend(["--filter", crossref])
    if bibs:
        options.extend(f"--bibliography={path}" for path, _ in bibs)
        options.extend(["--citeproc", "--metadata=link-citations:true"])
    content = html_safe_markdown(compose_web_source_context(bodies, front), render_citations=False)
    return _parse(directory, content.encode(), options)


def _path(identity: str) -> tuple[str | int, ...]:
    return tuple(int(part) if part.isdecimal() else part for part in identity.removeprefix("ast:").split("/"))


def _check(sources: Sources, bibs: Sources, original: bytes, raw: bytes, section: int | None = None) -> dict[str, Any]:
    owned = sources if section is None else (sources[section],)
    artifact = "manuscript:html" if section is None else f"section:{Path(owned[0][0]).name}:html"
    page = project_source_context_ast(raw, tuple(body for _, body in sources), section)
    contract = semantic_content_contract_from_ast(artifact, sources + bibs, page)
    result = inspect_original_source(artifact, owned + bibs, original, contract, crossref=(sources, raw))
    assert not result["findings"], (artifact, result["findings"][:3])
    equations = result.get("numbered_displays", {})
    before = result["contract"]["mathematical_sources"]
    after = contract.to_dict()["mathematical_sources"]
    positions = math_ordinals(before, after, equations)
    assert list(positions.values()) == list(range(len(before)))
    left, right = json.loads(original), json.loads(page)
    for source_id, row in equations.items():
        pair = source_id, row["projected_id"]
        assert pair in positions and source_id != pair[1]
        assert numbered_role(left, right, _path(source_id), _path(pair[1]), equations)
    if equations:
        assert not math_ordinals(before, after, {})
        swapped = copy.deepcopy(after)
        swapped[0], swapped[-1] = swapped[-1], swapped[0]
        assert not math_ordinals(before, swapped, equations)
    return equations


@pytest.mark.parametrize(
    ("slug", "owners", "displays"),
    [("template_code_project", 4, 8), ("template_active_inference", 3, 4), ("template_textbook", 14, 17)],
)
def test_real_hydrated_equations_and_section_ownership(tmp_path: Path, slug: str, owners: int, displays: int) -> None:
    from infrastructure.validation.output.render_formats import render_config_manuscript_dir

    scope = "templates/" + slug
    directory = render_config_manuscript_dir(Path.cwd() / "projects" / scope)
    layout = admit_paper_layout(directory, tuple(combined_source_files(discover_manuscript_files(directory))))
    sources = tuple((str(path), path.read_bytes()) for path in layout.complete)
    bibs = tuple((str(path), path.read_bytes()) for path in resolve_bibliography(directory))
    bodies = tuple(body for _, body in sources)
    raw = _filtered(tmp_path, bodies, semantic_parser_options(Path.cwd(), scope), len(layout.frontmatter), bibs)
    complete = _check(sources, bibs, _parse(tmp_path, original_source_bytes(sources), READER), raw)
    sections = []
    for index, row in enumerate(sources):
        if b"{#eq:" in row[1] or b"[@eq:" in row[1]:
            parsed = _parse(tmp_path, original_source_bytes((row,)), READER)
            local = _check(sources, bibs, parsed, raw, index)
            if local:
                sections.append(local)
    assert len(complete) == displays
    assert len(sections) == owners
    assert [(e["label"], e["tex"]) for e in complete.values()] == [
        (e["label"], e["tex"]) for section in sections for e in section.values()
    ]


@pytest.mark.parametrize("padding", [b"\n", b" "])
def test_numbered_price_retains_an_escaped_literal_dollar(tmp_path: Path, padding: bytes) -> None:
    from infrastructure.reporting.native_format_semantic_equations import owns_numbered_displays

    formula = rb"P = \text{\$} -7"
    content = b"Let $P$ be the price.\n\n$$" + padding + formula + padding + b"$$ {#eq:price}\n"
    sources = (("price.md", content),)
    raw = _filtered(tmp_path, (content,), [*READER, "--metadata=linkReferences=true"])
    whole = _check(sources, (), _parse(tmp_path, original_source_bytes(sources), READER), raw)
    (entry,) = whole.values()
    assert entry["label"] == "eq:price" and formula.decode() in entry["tex"]
    for extra in (b"$$+7$$", rb"\\$+7$"):
        changed = content.replace(formula, formula + extra)
        assert not owns_numbered_displays("manuscript:html", (("price.md", changed),))


@pytest.mark.parametrize("on_one_line", [False, True])
def test_equal_adjacent_displays_keep_their_owners_and_global_ordinals(tmp_path: Path, on_one_line: bool) -> None:
    sources = (
        ("a.md", b"Before $-7$ see [@eq:c].\n\n$$\nx=-7\n$$ {#eq:a}\n\n$$\nx=-7\n$$ {#eq:b}\n\nAfter.\n"),
        ("b.md", b"See [@eq:a].\n\n$$\nx=-7\n$$ {#eq:c}\n\nEnd $-7$.\n"),
    )
    if on_one_line:
        sources = tuple((name, body.replace(b"$$\nx=-7\n$$", b"$$ x=-7 $$")) for name, body in sources)
    bodies = tuple(body for _, body in sources)
    raw = _filtered(tmp_path, bodies, [*READER, "--metadata=linkReferences=true"])
    original = _parse(tmp_path, original_source_bytes(sources), READER)
    local = _parse(tmp_path, original_source_bytes(sources[1:]), READER)
    whole = _check(sources, (), original, raw)
    assert [e["number"] for e in whole.values()] == ["1", "2", "3"]
    assert [e["number"] for e in _check(sources, (), local, raw, 1).values()] == ["3"]

    document = json.loads(raw)
    indices = [i for i, block in enumerate(document["blocks"]) if block["t"] == "Para" and block["c"][0]["t"] == "Span"]
    first, second, last = indices
    for mutation in ("sign", "label", "number", "missing", "extra", "move", "wrong-owner", "repeat"):
        changed = copy.deepcopy(document)
        blocks = changed["blocks"]
        span = blocks[first]["c"][0]["c"]
        tex = span[1][0]["c"]
        if mutation == "sign":
            tex[1] = tex[1].replace("-7", "+7")
        elif mutation == "label":
            span[0][0] = "eq:b"
        elif mutation == "number":
            tex[1] = tex[1].replace("(1)", "(3)")
        elif mutation == "missing":
            blocks.pop(second)
        elif mutation == "extra":
            blocks.insert(second, blocks[first])
        elif mutation == "move":
            blocks[first], blocks[second] = blocks[second], blocks[first]
        elif mutation == "wrong-owner":
            blocks.insert(last - 1, blocks.pop(second))
        else:
            tex[1] += r"\qquad{(1)}"
        altered = json.dumps(changed).encode()
        selected = project_source_context_ast(altered, bodies, 1)
        projected = semantic_content_contract_from_ast("section:b.md:html", sources, selected)
        result = inspect_original_source(
            "section:b.md:html", sources[1:], local, projected, crossref=(sources, altered)
        )
        assert {"code": "html.original.equation"} in result["findings"], mutation
        assert "numbered_displays" not in result
