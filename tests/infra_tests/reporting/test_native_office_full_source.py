"""Actual package and independent source semantics controls for native Office."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from infrastructure.reporting.native_office_math_semantics import office_math_expression
from infrastructure.reporting.native_office_raw_roles import office_raw_source_roles
from infrastructure.reporting.native_office_scientific_controls import (
    CONTROL_BIBLIOGRAPHY,
    CONTROL_SOURCE,
    mutate_office_scientific_package,
)
from infrastructure.reporting.native_office_content_witness import docx_bookmark_names, inspect_office_source_survival
from infrastructure.rendering.office_native_projection import (
    office_semantics_filter_path,
    project_docx_transmission_layout,
)
from infrastructure.rendering._pandoc_filters import formalism_filter_path


def test_independent_expression_tree_preserves_signs_scripts_fractions_and_array_cells() -> None:
    equivalent = (
        (r"\frac{1}{2}x^{2}", r"\dfrac{1}{2} {x}^{2}"),
        (r"\sqrt5", r"\sqrt{5}"),
        (r"\alpha \geq 2", r"\alpha\ge 2"),
    )
    for left, right in equivalent:
        assert office_math_expression(left) == office_math_expression(right)
    changed = (
        (r"\frac{1}{2}", r"\frac{2}{1}"),
        (r"x_{k+1}", r"x^{k+1}"),
        (r"1-\alpha", r"1+\alpha"),
        (r"\begin{bmatrix}1&2\\3&4\end{bmatrix}", r"\begin{bmatrix}1&3\\2&4\end{bmatrix}"),
    )
    for left, right in changed:
        assert office_math_expression(left) != office_math_expression(right)
    with pytest.raises(ValueError, match="command unsupported"):
        office_math_expression(r"\invented{visible}")
    with pytest.raises(ValueError, match="finite expression budget"):
        office_math_expression("x" * (64 * 1024 + 1))


@pytest.mark.parametrize(
    ("label", "pinned", "current"),
    [
        # Bookmark names observed from actual Pandoc 3.11 and 3.12 DOCX writers.
        ("eq:control", "eq:control", "_d17530b69e3a78bc022e0ff92c94249180367d5"),
        ("refs", "refs", "_refs"),
        ("_x", "Xa532fea85b26fa6eea03db6aa3984579acd0189", "__x"),
        ("1abc", "X1ad43d75ba33f5f8a8956ad2118d0b62f840fa2", "_1abc"),
        ("a" * 39, "a" * 39, "_" + "a" * 39),
        ("b" * 40, "b" * 40, "_6e892b750b146f39a486af8c31d555e9c771b3e"),
        ("c" * 45, "X14c3280596694af2d9c25b194b62cfae2a23a55", "_14c3280596694af2d9c25b194b62cfae2a23a55"),
    ],
)
def test_docx_bookmark_names_match_both_pinned_pandoc_writers(label: str, pinned: str, current: str) -> None:
    assert docx_bookmark_names(label) == (pinned, current)


def test_raw_source_roles_cannot_excuse_visible_content_as_nonvisible_metadata() -> None:
    blocks = [
        {"t": "RawBlock", "c": ["tex", "\\begin{equation}\n\\label{eq:truth}\n\\frac{1}{2}\n\\end{equation}"]},
        {"t": "RawBlock", "c": ["latex", "\\section*{Visible heading}\\label{heading}"]},
        {"t": "RawBlock", "c": ["latex", "\\newpage"]},
        {"t": "RawBlock", "c": ["html", "<!-- alt: Source image description. -->"]},
        {"t": "RawBlock", "c": ["html", "<p>Visible source prose.</p>"]},
        {"t": "RawBlock", "c": ["tex", "\\textbf{Visible source prose.}"]},
    ]
    roles = office_raw_source_roles(
        json.dumps({"pandoc-api-version": [1, 23, 1], "meta": {}, "blocks": blocks}).encode()
    )
    assert [row["kind"] for row in roles] == [
        "equation",
        "heading",
        "page-break",
        "image-alternative",
        "unsupported",
        "unsupported",
    ]
    assert roles[0]["label"] == "eq:truth" and roles[0]["expression"] == r"\frac{1}{2}"


@pytest.mark.parametrize("raw_kind", ("RawBlock", "RawInline"))
@pytest.mark.parametrize(
    ("raw", "role", "description"),
    (
        ("<!-- note -->", "nonvisible-comment", None),
        ("<!-- note --!>", "nonvisible-comment", None),
        ("<!-- alt: Source\n description. -->", "image-alternative", "Source description."),
        (" \n<!-- alt: Source\n description. --!>\n ", "image-alternative", "Source description."),
        ("<!-- note\n across lines -->", "nonvisible-comment", None),
        ("<!-->Visible source prose.-->", "unsupported", None),
        ("<!--->Visible source prose.--!>", "unsupported", None),
        ("<!-- note --!><p>Visible source prose</p><!-- -->", "unsupported", None),
        ("<!-- note --><p>Visible source prose</p><!-- --!>", "unsupported", None),
        ("<!-- alt: note --!><p>Visible source prose</p><!-- -->", "unsupported", None),
        ("<!-- alt: note --><p>Visible source prose</p><!-- -->", "unsupported", None),
        ("<!-- first --!><!-- second -->", "unsupported", None),
        ("<!-- unfinished", "unsupported", None),
        ("<p>Visible source prose</p>", "unsupported", None),
    ),
)
def test_raw_html_roles_require_one_complete_comment(
    raw_kind: str, raw: str, role: str, description: str | None
) -> None:
    node = {"t": raw_kind, "c": ["html", raw]}
    blocks = [node] if raw_kind == "RawBlock" else [{"t": "Para", "c": [node]}]
    ast = json.dumps({"pandoc-api-version": [1, 23, 1], "meta": {}, "blocks": blocks}).encode()
    roles = office_raw_source_roles(ast)
    assert len(roles) == 1 and roles[0]["kind"] == role
    if description is not None:
        assert roles[0]["text"] == description


@pytest.mark.parametrize("kind", ("docx", "epub"))
@pytest.mark.parametrize(
    ("raw", "description"),
    (
        ("<!-- alt: Source\n description. -->", "Source description."),
        (" \n<!-- alt: Source\n description. --!>\n ", "Source description."),
        ("<!-- alt: note --!><p>Visible source prose</p><!-- -->", None),
        ("<!-- alt: note --><p>Visible source prose</p><!-- --!>", None),
        ("<!-- alt: first --><!-- alt: second -->", None),
    ),
)
def test_actual_office_filter_and_independent_oracle_agree_on_comment_alternatives(
    tmp_path: Path, kind: str, raw: str, description: str | None
) -> None:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("actual configured Pandoc source provider unavailable")
    parsed = subprocess.run(
        [pandoc, "--from=markdown", "--to=json"],
        input=b"Before ![Visible caption](control.png) after.",
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert parsed.returncode == 0, parsed.stderr.decode()
    source = json.loads(parsed.stdout)
    source["blocks"].insert(0, {"t": "RawBlock", "c": ["html", raw]})
    source_ast = json.dumps(source).encode()
    filtered = subprocess.run(
        [
            pandoc,
            "--from=json",
            "--to=json",
            f"--metadata=office-native-target:{kind}",
            "--lua-filter",
            str(office_semantics_filter_path()),
            "--lua-filter",
            str(office_semantics_filter_path()),
        ],
        input=source_ast,
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert filtered.returncode == 0, filtered.stderr.decode()
    projected = json.loads(filtered.stdout)
    image = next(node for node in projected["blocks"][-1]["c"] if node["t"] == "Image")
    role = office_raw_source_roles(source_ast)[0]
    assert projected["blocks"][0] == source["blocks"][0]
    if description is None:
        assert role["kind"] == "unsupported"
        assert image["c"][0][2] == []
        original_image = next(node for node in source["blocks"][-1]["c"] if node["t"] == "Image")
        assert image["c"][1] == original_image["c"][1]
    else:
        assert role["kind"] == "image-alternative" and role["text"] == description
        assert dict(image["c"][0][2])["alt"] == description
        assert image["c"][1] == [{"t": "Str", "c": description}]


@pytest.mark.parametrize("kind", ("docx", "epub"))
@pytest.mark.parametrize(
    "raw",
    (
        "<!-- note --!><p>Visible source prose</p><!-- -->",
        "<!-- alt: note --!><p>Visible source prose</p><!-- -->",
        "<!-- note --><p>Visible source prose</p><!-- --!>",
    ),
)
def test_actual_office_package_cannot_witness_dropped_mixed_raw_html(tmp_path: Path, kind: str, raw: str) -> None:
    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("actual configured Pandoc source provider unavailable")

    def actual(args: list[str], data: bytes = b"") -> bytes:
        completed = subprocess.run(
            [pandoc, *args], input=data, cwd=tmp_path, capture_output=True, timeout=30, check=False
        )
        assert completed.returncode == 0, completed.stderr.decode()
        return completed.stdout

    empty_ast = actual(["--from=markdown", "--to=json"])
    source = json.loads(empty_ast)
    source["blocks"] = [{"t": "RawBlock", "c": ["html", raw]}]
    candidate = tmp_path / f"lost-source.{kind}"
    actual(["--from=json", f"--to={kind}", "--standalone", "--output", str(candidate)], empty_ast)
    native_ast = actual([str(candidate), f"--from={kind}", "--to=json"])
    observed = inspect_office_source_survival(
        json.dumps(source).encode(), empty_ast, native_ast, candidate.read_bytes(), kind, (), {}
    )
    assert observed["status"] != "observed", observed
    assert any("unsupported content/layout role" in blocker for blocker in observed["blockers"]), observed
    assert observed["raw_roles"][0]["kind"] == "unsupported"
    assert not any(row["kind"] == "RawRole" for row in observed["witnesses"]), observed


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_actual_source_writer_and_reader_reject_independent_scientific_mutants(tmp_path: Path, kind: str) -> None:
    from io import BytesIO
    from PIL import Image
    from infrastructure.rendering._epub_xhtml_sanitizer import sanitize_epub_xhtml
    from infrastructure.rendering.epub_renderer import _normalize_epub_archive, _EPUB_IDENTIFIER_PLACEHOLDER

    pandoc, crossref = shutil.which("pandoc"), shutil.which("pandoc-crossref")
    if not pandoc or not crossref:
        pytest.skip("actual configured Pandoc/crossref source providers unavailable")
    source = tmp_path / "source.md"
    source.write_text(CONTROL_SOURCE)
    bib = tmp_path / "references.bib"
    bib.write_text(CONTROL_BIBLIOGRAPHY)
    image = Image.new("RGB", (20, 20), (40, 80, 160))
    image_buffer = BytesIO()
    image.save(image_buffer, format="PNG")
    (tmp_path / "control.png").write_bytes(image_buffer.getvalue())
    filters = [
        "--lua-filter",
        str(office_semantics_filter_path()),
        "--lua-filter",
        str(formalism_filter_path()),
        "--filter",
        crossref,
        "--citeproc",
        f"--bibliography={bib}",
        f"--resource-path={tmp_path}",
        "--metadata=title:Scientific control",
        "--lua-filter",
        str(office_semantics_filter_path()),
    ]
    if kind == "epub":
        filters.append(f"--metadata=identifier:{_EPUB_IDENTIFIER_PLACEHOLDER}")

    def actual(args: list[str]) -> bytes:
        completed = subprocess.run([pandoc, *args], cwd=tmp_path, capture_output=True, timeout=30, check=False)
        assert completed.returncode == 0, completed.stderr.decode()
        return completed.stdout

    source_ast = actual([str(source), "--from=markdown+yaml_metadata_block", "--to=json", "--standalone"])
    filtered_ast = actual(
        [
            str(source),
            "--from=markdown+yaml_metadata_block",
            "--to=json",
            "--standalone",
            f"--metadata=office-native-target:{kind}",
            *filters,
        ]
    )
    package = tmp_path / f"baseline.{kind}"
    actual(
        [
            str(source),
            "--from=markdown+yaml_metadata_block",
            f"--to={kind}",
            "--standalone",
            *filters,
            "--output",
            str(package),
        ]
    )
    if kind == "docx":
        project_docx_transmission_layout(package)
    else:
        sanitize_epub_xhtml(package)
    original = package.read_bytes()
    required = {
        "baseline": None,
        "changed-equation": "office.source.math",
        "changed-citation": "office.source.citation_rendering",
        "changed-table": "office.source.table_cells",
        "changed-figure": "office.source.image_content",
        "wrong-alternative": "office.source.image_alternative",
        "lost-pagebreak": "office.source.page_breaks",
        "lost-label": "office.source.label",
    }
    for name, code in required.items():
        candidate = tmp_path / f"{name}.{kind}"
        candidate.write_bytes(mutate_office_scientific_package(original, kind, name))
        if kind == "epub":
            _normalize_epub_archive(candidate, source_date_epoch=946684800)
        native_ast = actual([str(candidate), f"--from={kind}", "--to=json", "--standalone"])
        observed = inspect_office_source_survival(
            source_ast,
            filtered_ast,
            native_ast,
            candidate.read_bytes(),
            kind,
            (image_buffer.getvalue(),),
            {"title": "Scientific control"},
        )
        assert not observed["blockers"], observed
        codes = {row["code"] for row in observed["findings"]}
        if code is None:
            assert observed["status"] == "observed", observed
        else:
            assert code in codes, observed


@pytest.mark.parametrize("kind", ("docx", "epub"))
def test_real_office_end_bookend_and_its_adjacent_separator_share_one_break(tmp_path: Path, kind: str) -> None:
    from infrastructure.rendering._epub_xhtml_sanitizer import sanitize_epub_xhtml
    from infrastructure.rendering._pdf_markdown_combine import combine_manuscript_markdown_sections
    from infrastructure.rendering.epub_renderer import _EPUB_IDENTIFIER_PLACEHOLDER, _normalize_epub_archive
    from infrastructure.transmission.transmission_bookends import END_FILENAME

    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("actual configured Pandoc source provider unavailable")

    def actual(args: list[str], data: bytes = b"") -> bytes:
        return subprocess.run(
            [pandoc, *args], input=data, cwd=tmp_path, capture_output=True, timeout=30, check=True
        ).stdout

    chapter, bookend = tmp_path / "01_chapter.md", tmp_path / END_FILENAME
    chapter.write_text("# Chapter\n\nA visible paragraph.\n", encoding="utf-8")
    bookend.write_text(
        r"""```{=latex}
% transmission-end-bookend
\clearpage
\thispagestyle{empty}
\setlength{\parskip}{0pt}
\setlength{\itemsep}{0pt}
\begin{samepage}
\scriptsize
```

The bookend remains visible.

```{=latex}
\end{samepage}
```
""",
        encoding="utf-8",
    )
    markdown = combine_manuscript_markdown_sections([chapter, bookend]).encode()
    parse = ["--from=markdown+yaml_metadata_block", "--standalone"]
    source_ast = actual([*parse, "--to=json"], markdown)
    source = json.loads(source_ast)
    marker, opener = source["blocks"][2:4]
    assert marker == {"t": "RawBlock", "c": ["latex", "% transmission-end-page-break\n\\newpage"]}
    boundary, start, end = office_raw_source_roles(source_ast)
    assert boundary["kind"] == "transmission-end-boundary"
    assert boundary["shared_page_break_with"] == start["source_occurrence"]
    assert start["kind"] == "compact-start" and start["page_breaks"] == 1
    assert end["kind"] == "compact-end" and end["page_breaks"] == 0

    filters = [
        "--metadata=title:Chapter boundary control",
        "--lua-filter",
        str(office_semantics_filter_path()),
        "--lua-filter",
        str(formalism_filter_path()),
        "--lua-filter",
        str(office_semantics_filter_path()),
    ]
    filtered = actual([*parse, "--to=json", f"--metadata=office-native-target:{kind}", *filters], markdown)
    assert marker not in json.loads(filtered)["blocks"]
    package = tmp_path / f"bookend.{kind}"
    if kind == "epub":
        filters.append(f"--metadata=identifier:{_EPUB_IDENTIFIER_PLACEHOLDER}")
    actual([*parse, f"--to={kind}", *filters, "--output", str(package)], markdown)
    if kind == "docx":
        project_docx_transmission_layout(package)
    else:
        sanitize_epub_xhtml(package)
    original = package.read_bytes()
    for control in ("baseline", "lost-pagebreak"):
        package.write_bytes(mutate_office_scientific_package(original, kind, control))
        if kind == "epub":
            _normalize_epub_archive(package, source_date_epoch=946684800)
        native = actual([str(package), f"--from={kind}", "--to=json", "--standalone"])
        result = inspect_office_source_survival(source_ast, filtered, native, package.read_bytes(), kind, (), {})
        assert not result["blockers"], result
        if control == "baseline":
            assert result["status"] == "observed", result
            assert [row["role"] for row in result["witnesses"] if row["kind"] == "RawRole"] == [
                "transmission-end-boundary",
                "compact-start",
                "compact-end",
            ]
        else:
            assert {"code": "office.source.page_breaks", "expected": 1, "observed": 0} in result["findings"]

    # A raw occurrence index alone cannot prove block adjacency. Altered
    # syntax, extra commands, nested blocks and missing openers stay unsupported.
    altered = dict(marker, c=["latex", marker["c"][1] + "\n\\textbf{Visible}"])
    for blocks in (
        [marker],
        [marker, source["blocks"][1], opener],
        [marker, altered],
        [altered, opener],
        [dict(marker, c=["tex", marker["c"][1]]), opener],
        [{"t": "Para", "c": [dict(marker, t="RawInline")]}, opener],
        [{"t": "Div", "c": [["", [], []], [marker, opener]]}],
    ):
        changed = json.dumps(dict(source, blocks=blocks)).encode()
        assert office_raw_source_roles(changed)[0]["kind"] == "unsupported"
