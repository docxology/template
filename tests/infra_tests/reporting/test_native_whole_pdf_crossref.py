"""Exercise the true Crossref/TeX/PDF join and reject text-preserving retargets."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_pdf_semantic_plan import compile_pdf_semantic_plan
from infrastructure.reporting.native_format_pdf_source_witness import inspect_pdf_source_witness
from infrastructure.reporting.native_pdf_citations import CITATION_POLICY, CITATION_SCHEMA, citation_occurrences
from infrastructure.reporting.native_pdf_crossref_roles import compiled_crossref_labels
from infrastructure.reporting.native_pdf_whole_controls import compile_whole_pdf_control_requirements
from infrastructure.reporting.native_pdf_whole_semantic_references import source_crossref_keys


def _citation(ast: bytes, deadline: float) -> dict:
    keys = source_crossref_keys(ast, deadline=deadline)
    _, bibliography, nonvisible, blockers = citation_occurrences(ast, deadline=deadline, crossref_keys=keys)
    assert not bibliography and not blockers
    return {
        "schema_version": CITATION_SCHEMA,
        "policy_digest": canonical_digest(CITATION_POLICY),
        "inputs": {"ast_sha256": hashlib.sha256(ast).hexdigest(), "crossref_keys": list(keys)},
        "nonvisible": list(nonvisible),
        "occurrences": [],
        "blockers": [],
    }


def test_equation_reference_requires_adjacent_display_and_complete_compiled_label() -> None:
    deadline = time.monotonic() + 20
    operands = [
        {"t": "Str", "c": "{#eq:prose}"},
        {"t": "Math", "c": [{"t": "InlineMath"}, "a"]},
        {"t": "Str", "c": "{#eq:inline}"},
        {"t": "Math", "c": [{"t": "DisplayMath"}, "x"]},
        {"t": "Space"},
        {"t": "Str", "c": "{#eq:actual}"},
        {
            "t": "Cite",
            "c": [
                [
                    {
                        "citationId": "eq:actual",
                        "citationMode": {"t": "NormalCitation"},
                        "citationPrefix": [],
                        "citationSuffix": [],
                    }
                ],
                [],
            ],
        },
    ]
    ast = json.dumps({"pandoc-api-version": [1, 23], "meta": {}, "blocks": [{"t": "Para", "c": operands}]}).encode()
    citation = _citation(ast, deadline)
    assert citation["inputs"]["crossref_keys"] == ["eq:actual"]
    tex = rb"\label{eq:actual} See eq.~\ref{eq:actual}"
    aux = rb"\newlabel{eq:actual}{{1.2}{3}{A {balanced} title}{equation.1.2}{}}"
    labels = compiled_crossref_labels(citation, tex, aux, deadline=deadline)
    assert labels == {
        "blocks/0/c/6": {"key": "eq:actual", "prefix": "eq.", "number": "1.2", "destination": "equation.1.2"}
    }
    for source, record in (
        (tex, aux[:-1]),
        (tex, aux + b"\n" + aux),
        (tex, aux.replace(b"1.2", b"??")),
        (b"% " + tex, aux),
        (tex.replace(b"eq.~", b"sec.~"), aux),
        (tex + tex, aux),
        (tex.replace(b"ref{eq:actual}", b"ref{eq:other}"), aux),
    ):
        assert not compiled_crossref_labels(citation, source, record, deadline=deadline)
    with pytest.raises(TimeoutError):
        compiled_crossref_labels(citation, tex, aux, deadline=time.monotonic() - 1)


def test_native_crossref_requires_exact_destination_even_when_printed_number_is_unchanged(tmp_path: Path) -> None:
    tools = ("pandoc", "pandoc-crossref", "xelatex", "pdftoppm")
    missing = [name for name in tools if not shutil.which(name)]
    assert not missing, f"native PDF cross-references require the missing tools {missing}"
    source = b"# Proof {#sec:alpha}\n\nSee [@sec:alpha].\n\n# Other {#sec:other}\n"
    deadline = time.monotonic() + 90

    def command(args: list[str], data: bytes = b"") -> bytes:
        return subprocess.run(args, cwd=tmp_path, input=data, capture_output=True, check=True, timeout=20).stdout

    ast = command(["pandoc", "--from=markdown", "--to=json"], source)
    body = command(
        [
            "pandoc",
            "--from=json",
            "--to=latex",
            "--number-sections",
            "--metadata=linkReferences:true",
            "--filter=pandoc-crossref",
        ],
        ast,
    )
    tex = rb"\documentclass{article}\usepackage{hyperref}\begin{document}" + b"\n" + body + b"\n" + rb"\end{document}"

    def render(content: bytes) -> tuple[bytes, bytes, tuple[bytes, ...]]:
        (tmp_path / "main.tex").write_bytes(content)
        for _ in range(2):
            command(["xelatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", "main.tex"])
        command(["pdftoppm", "-r", "150", "-png", "main.pdf", "page"])
        return (
            (tmp_path / "main.pdf").read_bytes(),
            (tmp_path / "main.aux").read_bytes(),
            tuple(path.read_bytes() for path in sorted(tmp_path.glob("page-*.png"))),
        )

    pdf, aux, rasters = render(tex)
    citation = _citation(ast, deadline)
    labels = compiled_crossref_labels(citation, tex, aux, deadline=deadline)
    assert len(labels) == 1
    plan = compile_pdf_semantic_plan(
        "manuscript:pdf", (("original.md", source),), ast, citation_reference=citation, crossref_labels=labels
    )

    def observe(body: bytes, images: tuple[bytes, ...]) -> dict:
        return inspect_pdf_source_witness(
            body,
            images,
            plan,
            assets={},
            full_source_reference={"pdf": pdf, "rasters": rasters, "source_plan_digest": plan.digest},
            citation_reference=citation,
            deadline=deadline,
        )

    observed = observe(pdf, rasters)
    assert not observed["findings"] and not observed["blockers"]
    (role,) = observed["literal_roles"]["observations"]
    assert role["kind"] == "Cite" and role["annotations"][0]["target_page"] == 1
    controls = compile_whole_pdf_control_requirements(plan, observed, deadline=deadline)
    assert all(not case["unsupported"] for case in controls["controls"])
    retargeted = tex.replace(rb"\ref{sec:alpha}", rb"\hyperref[sec:other]{1}")
    assert retargeted != tex
    changed, _, images = render(retargeted)
    findings = observe(changed, images)["findings"]
    assert any(row["code"] == "pdf.link.target" for row in findings)
