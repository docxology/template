"""Keep full-document PDF source walks bounded without losing late evidence."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

import pytest

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.native_format_pdf_raw_natbib import independent_raw_natbib_labels
from infrastructure.reporting.native_format_pdf_whole_reference import _raw_obligations
from infrastructure.reporting.native_format_scientific_math import scientific_math_from_ast
from infrastructure.reporting.native_pdf_citations import CITATION_POLICY, CITATION_SCHEMA, citation_occurrences
from infrastructure.reporting.native_pdf_whole_semantic_references import source_crossref_keys


def _ast(blocks: list[Any]) -> bytes:
    return json.dumps({"pandoc-api-version": [1, 23], "meta": {}, "blocks": blocks}, separators=(",", ":")).encode()


def _reference(ast: bytes) -> dict[str, Any]:
    return {
        "schema_version": CITATION_SCHEMA,
        "policy_digest": canonical_digest(CITATION_POLICY),
        "inputs": {"ast_sha256": hashlib.sha256(ast).hexdigest()},
        "occurrences": [],
    }


def test_long_source_preserves_math_context_and_trailing_citation_crossref_and_raw_obligations() -> None:
    text = [{"t": "Str", "c": "word"}, {"t": "Space"}] * 33_500
    equation = {"t": "Math", "c": [{"t": "InlineMath"}, "x"]}
    cite = {
        "citationId": "paper",
        "citationMode": {"t": "NormalCitation"},
        "citationPrefix": [],
        "citationSuffix": [],
    }
    right = "αβγ" * 50
    ast = _ast(
        [
            {
                "t": "Para",
                "c": [
                    *text,
                    {"t": "Strong", "c": [equation]},
                    {"t": "Str", "c": right},
                    {"t": "Cite", "c": [[cite], []]},
                    {"t": "RawInline", "c": ["latex", r"\emph{literal}"]},
                ],
            },
            {"t": "Header", "c": [1, ["sec:last", [], []], [{"t": "Str", "c": "Conclusion"}]]},
        ]
    )
    deadline = time.monotonic() + 30
    (math,) = scientific_math_from_ast(ast)
    assert math.identity == "blocks/0/c/67000/c/0" and math.source == "x"
    assert math.before == "word " * 20 and math.after == right[:100]
    assert source_crossref_keys(ast, deadline=deadline) == ("sec:last",)
    assert _raw_obligations(ast)[0]["identity"] == "source/blocks/0/c/67003"
    _, (occurrence,), _, _ = citation_occurrences(ast, deadline=deadline)
    assert occurrence.keys == ("paper",) and occurrence.source["path"] == "blocks/0/c/67002"
    assert independent_raw_natbib_labels(ast, _reference(ast)) == {}


def test_pdf_source_keeps_real_visit_and_deadline_bounds() -> None:
    ast = _ast([{"t": "Para", "c": [{"t": "Space"}] * 100_000}])
    deadline = time.monotonic() + 30
    with pytest.raises(ValueError, match="source math node budget"):
        scientific_math_from_ast(ast)
    with pytest.raises(ValueError, match="raw node census"):
        _raw_obligations(ast)
    with pytest.raises(ValueError, match="Crossref census"):
        source_crossref_keys(ast, deadline=deadline)
    with pytest.raises(ValueError, match="citation AST exceeds"):
        citation_occurrences(ast, deadline=deadline)
    with pytest.raises(ValueError, match="raw natbib node census"):
        independent_raw_natbib_labels(ast, _reference(ast))
    with pytest.raises(TimeoutError):
        source_crossref_keys(_ast([]), deadline=time.monotonic() - 1)
    with pytest.raises(TimeoutError):
        citation_occurrences(_ast([]), deadline=time.monotonic() - 1)
