"""Combined Web Markdown uses the same figure directory as the HTML writer."""

from infrastructure.rendering._web_source_context import (
    _web_figure_destinations,
    compose_web_source_context,
    source_context_tokens,
)
from infrastructure.reporting.native_hydration_reconstruction import _combined_body


def test_only_actual_images_move() -> None:
    image = '![caption [@nested]](../../figures/plot%20v2.png "title"){#fig:x}'
    literal = "\n\n".join(
        [
            f"`{image}`",
            "~~~\n" + image + "\n~~~",
            "    " + image,
            "\\" + image,
            "[link](../../figures/a.png)",
            "![remote](https://host/output/figures/a.png)",
            "<!-- " + image + " -->",
            "web-figure-0/",
            "![ok](../figures/a.png)",
        ]
    )
    body = literal + "\n\n" + image + "\n\n![second](<../output/figures/a b.png>)"
    expected = literal + "\n\n" + image.replace("../../", "../") + "\n\n![second](<../figures/a b.png>)"
    assert _web_figure_destinations(body) == expected
    assert _web_figure_destinations(expected) == expected
    assert _web_figure_destinations("no figures") == "no figures"


def test_v2_replay_preserves_original_destinations_and_ownership() -> None:
    inputs = (b"![a](../../figures/x.png)", b"![b](../../../figures/y.png)")
    old = _combined_body("web-renderer-source-context-v2", inputs, {}, None)
    new = _combined_body("web-renderer-source-context-v3", inputs, {}, None)
    assert old and new and old != new
    assert b"../../figures/" in old and b"../../figures/" not in new and new.count(b"../figures/") == 2
    assert all(
        marker.encode() in new and marker.encode() in old for pair in source_context_tokens(inputs) for marker in pair
    )
    assert compose_web_source_context(inputs).encode() == new


def test_paper_frontmatter_keeps_original_boundaries_and_supports_old_receipts() -> None:
    inputs = (b"# Plate\n\n![Plate](../../figures/plate.png)\n", b"# Section\n\nBody.\n")
    settings = {"paper": {"frontmatter": ["00a_plate.md"]}}
    old = _combined_body("web-renderer-paper-source-context-v2", inputs, settings, None)
    new = _combined_body("web-renderer-paper-source-context-v3", inputs, settings, None)
    assert old and new and b"../../figures/" in old
    assert old.replace(b"../../figures/", b"../figures/") == new
    assert new == compose_web_source_context(inputs, 1).encode()


def test_pandoc_literals_and_divs() -> None:
    image = "![x](../../figures/x.png)"
    examples = (
        "\\begin{verbatim}\n" + image + "\n\\end{verbatim}",
        "\\verb|" + image + "|",
        "$\\text{" + image + "}$",
        "$$\n\\text{" + image + "}\n$$",
        "<pre>" + image + "</pre>",
        "<!--\n" + image + "\n-->",
    )
    authored = "\n\n".join(examples)
    visible = "\n\n<div>\n" + image + "\n</div>\n\n![two](../../figures/x 1.png)"
    assert _web_figure_destinations(authored + visible) == authored + visible.replace("../../", "../")


def test_image_title_line_wrapping_and_macros() -> None:
    image = "![x](../../figures/x.png)"
    examples = (
        r"\newcommand{\plot}{" + image + "}",
        r"\renewcommand*{\plot}[1]{\textbf{" + image + "}}",
        r"\providecommand{\plot}[1][label]{\a{#1}" + image + "}",
        r"\def\plot#1{{#1}" + image + "}",
    )
    authored = "\n\n".join(examples)
    visible = '\n\n![a](../../figures/my plot.png "Title")\n\n![b](\n../../figures/x.png\n)\n\n' + image
    assert _web_figure_destinations(authored + visible) == authored + visible.replace("../../", "../")
    assert _web_figure_destinations(r"\newcommand{\plot}{" + image) == r"\newcommand{\plot}{![x](../figures/x.png)"


def test_keep_tex_and_metadata_opaque_but_parse_footnotes_and_divs() -> None:
    image = "![Figure](../../figures/x.png)"
    opaque = [
        '---\nx: "' + image + '"\n---',
        r"\texttt{" + image + "}",
        "\\begin{figure}\n" + image + "\n\\end{figure}",
        "\\begin{tikzpicture}\n" + image + "\n\\end{tikzpicture}",
    ]
    visible = [
        "Text[^1]\n\n[^1]: " + image,
        "![p](../../figures/plot (v2).png)",
        "`$$`\n\n" + image + "\n\n`$$`",
        "`<!--`\n\n" + image + "\n\n`-->`",
        "<code>\n" + image + "\n</code>",
    ]
    body = "\n\n".join(opaque + visible)
    expected = "\n\n".join(opaque + [v.replace("../../", "../") for v in visible])
    assert _web_figure_destinations(body) == expected


def test_continued_footnotes_rebase_images_but_not_indented_code() -> None:
    image = '![plate](output/figures/a.png "caption")'
    changed = '![plate](../figures/a.png "caption")'
    intro = "See the note[^a].\n\n[^a]: First paragraph.\n\n"
    code = "\n\n        " + image
    for context in ("    ", "    More text ", "    > "):
        source = intro + context + image + code
        expected = intro + context + changed + code
        assert _web_figure_destinations(source) == expected
        assert _web_figure_destinations(expected) == expected


def test_reference_title_and_literal_examples_survive_adjacent_images() -> None:
    image = "![example](output/figures/plot.png)"
    edited = "![example](../figures/plot.png)"
    authored = f'[ref]: /guide "{image}"\n\nSee [ref].\n\n<PRE>\n{image}\n</PRE>'
    assert _web_figure_destinations(authored + "\n\n" + image) == authored + "\n\n" + edited
    for left, right in (("---\n\n", "\n\n---\n"), (r"\`", r"\`")):
        assert _web_figure_destinations(left + image + right) == left + edited + right


def test_original_figure_identity_survives_the_exact_web_rebase() -> None:
    import shutil
    import subprocess

    import pytest

    from infrastructure.reporting.native_format_content_contracts import semantic_content_contract_from_ast
    from infrastructure.reporting.native_format_semantic_original import inspect_original_source

    pandoc = shutil.which("pandoc")
    if not pandoc:
        pytest.skip("Real Pandoc parser required")
    source = "![Plot](../../figures/sub/plot.png)\n\n![Data](../output/figures/data.png)\n"
    sources = (("section.md", source.encode()),)
    page = "manuscript:html"

    def parse(text: str) -> bytes:
        return subprocess.run(
            [pandoc, "--from=markdown+tex_math_dollars+raw_tex+header_attributes", "--to=json"],
            input=text.encode(),
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout

    original = parse(source)
    current = _web_figure_destinations(source)
    assert current == "![Plot](../figures/sub/plot.png)\n\n![Data](../figures/data.png)\n"
    for candidate in (source, current):
        contract = semantic_content_contract_from_ast(page, sources, parse(candidate))
        observation = inspect_original_source(page, sources, original, contract)
        assert observation["status"] == "pass"
        assert observation["contract"]["image_sources"][0][1] == "../../figures/sub/plot.png"

    for changed in (
        current.replace("sub/", "elsewhere/"),
        current.replace("plot.png", "other.png"),
        current.replace("../figures/sub/", "../../../figures/sub/"),
        current.replace("../figures/sub/", "https://example.org/figures/sub/"),
        current.split("\n\n")[0],
    ):
        contract = semantic_content_contract_from_ast(page, sources, parse(changed))
        findings = inspect_original_source(page, sources, original, contract)["findings"]
        assert "html.original.figure" in {row["code"] for row in findings}
