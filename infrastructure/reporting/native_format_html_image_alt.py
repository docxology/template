"""Occurrence-complete original image alternatives and observed native alt."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from infrastructure.reporting.native_format_pdf_semantic_plan import exact_figure_caption_alias, is_pandoc_text_leaf
from infrastructure.reporting.native_html_registry import matches_image_context, registry_census
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.reporting.release_readiness_snapshot import json_object_from_bytes
from infrastructure.rendering._web_postprocess import deployed_figure_path

ALT_SCHEMA = "template-native-html-original-image-alt-v1"
MERMAID_STYLE = "max-height: 4.2in; height: auto; object-fit: contain;"
MERMAID_ATTRIBUTES = [["width", "82%"], ["data-template-max-height", "4.2in"], ["style", MERMAID_STYLE]]
ALT_SCRIPT = r"""
 for(const [i,e] of [...document.images].entries()){
  data.images[i].alt_present=e.hasAttribute('alt');data.images[i].alt=e.getAttribute('alt');
 }
"""


def _images(ast_bytes: bytes) -> list[dict[str, Any]]:
    document = json_object_from_bytes(ast_bytes)
    images: list[dict[str, Any]] = []
    notes: list[tuple[Any, str]] = []
    nodes = 0

    def walk(value: Any, path: str, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > 100000 or depth > 64:
            raise ValueError("original image alternatives exceed the finite source AST bound")
        if isinstance(value, dict):
            if depth < 64 and is_pandoc_text_leaf(value):
                return
            if value.get("t") == "Note":
                notes.append((value["c"], path + "/c"))
                return
            if value.get("t") == "Image":
                content = value["c"]
                if not isinstance(content, list) or len(content) != 3 or not isinstance(content[1], list):
                    raise ValueError("original image alternative AST is malformed")
                images.append(
                    {
                        "source_id": "image-alt:" + path,
                        "attributes": content[0],
                        "alternative_ast": content[1],
                        "target": content[2],
                    }
                )
            for key, child in value.items():
                walk(child, path + "/" + key, depth + 1)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, path + "/" + str(index), depth + 1)

    walk(document.get("blocks"), "blocks", 0)
    cursor = 0
    while cursor < len(notes):
        value, path = notes[cursor]
        cursor += 1
        walk(value, path, 0)
    return images


def figure_caption_image_aliases(ast_bytes: bytes) -> dict[str, dict[str, Any]]:
    """Exact modern caption/alt aliases with a finite Pandoc HTML string rule.

    Pandoc 3.12 HTML Image uses stringifyInlines: Str is literal, Space is one
    space and Math is its exact TeX source. This projects an alternative
    attribute, never visible mathematical glyphs. Other rich nodes, empty
    captions, short captions and explicit alt overrides stay unsupported.
    """
    document = json_object_from_bytes(ast_bytes)
    aliases: dict[str, dict[str, Any]] = {}
    count = 0

    def walk(value: Any, path: str, depth: int) -> None:
        nonlocal count
        count += 1
        if count > 100000 or depth > 256:
            raise ValueError("Figure caption aliases exceed the finite Source AST bound")
        if isinstance(value, dict):
            if depth < 256 and is_pandoc_text_leaf(value):
                return
            alias = exact_figure_caption_alias(value)
            if alias is not None:
                alternative, relative_image = alias
                image = value
                for member in relative_image:
                    image = image[member]
                attributes = image["c"][0]
                if (
                    isinstance(attributes, list)
                    and len(attributes) == 3
                    and isinstance(attributes[2], list)
                    and not any(item[0] == "alt" for item in attributes[2])
                ):
                    pieces: list[str] = []
                    for node in alternative:
                        if isinstance(node, dict) and node.get("t") == "Str" and isinstance(node.get("c"), str):
                            pieces.append(node["c"])
                        elif isinstance(node, dict) and node.get("t") == "Space":
                            pieces.append(" ")
                        elif (
                            isinstance(node, dict)
                            and node.get("t") == "Math"
                            and isinstance(node.get("c"), list)
                            and len(node["c"]) == 2
                            and node["c"][0] in ({"t": "InlineMath"}, {"t": "DisplayMath"})
                            and isinstance(node["c"][1], str)
                        ):
                            pieces.append(node["c"][1])
                        else:
                            break
                    else:
                        expected = "".join(pieces)
                        if expected.strip():
                            image_path = path + "/" + "/".join(map(str, relative_image))
                            aliases[image_path] = {
                                "figure_path": path,
                                "caption_path": path + "/c/1/1/0/c",
                                "image_path": image_path,
                                "alternative_ast": alternative,
                                "expected_alt": expected,
                                "model": "pandoc-html-Str-Space-Math-caption-alias-v1",
                            }
            for key, child in value.items():
                walk(child, path + "/" + key, depth + 1)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, path + "/" + str(index), depth + 1)

    walk(document.get("blocks"), "blocks", 0)
    return aliases


def web_mermaid_captions(ast_bytes: bytes) -> dict[str, list[dict[str, Any]]]:
    """Pair only exact portable Mermaid images with their own visible Figure captions.

    The Markdown reader moves explicit alt text into Image inlines, independent
    of the caption. The web comparison authenticates the generated source.
    """
    if b"mermaid_inline" not in ast_bytes:
        return {}
    result: dict[str, list[dict[str, Any]]] = {}
    count = 0

    def walk(value: Any, path: str, depth: int) -> None:
        nonlocal count
        count += 1
        if count > 100000 or depth > 256:
            raise ValueError("Mermaid caption census exceeds the finite Source AST bound")
        if isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, path + "/" + str(index), depth + 1)
        elif isinstance(value, dict) and not is_pandoc_text_leaf(value):
            if value.get("t") == "Figure":
                match value.get("c"):
                    case [
                        ["", [], []],
                        [None, [{"t": "Plain", "c": list() as caption}]],
                        [
                            {
                                "t": "Plain",
                                "c": [{"t": "Image", "c": [["", [], attrs], list() as alt, [str() as uri, ""]]}],
                            }
                        ],
                    ] if (
                        attrs == MERMAID_ATTRIBUTES
                        and caption
                        and alt
                        and re.fullmatch(
                            r"\.\./figures/mermaid_inline/web/inline_mermaid_[0-9]{4}_[a-f0-9]{12}\.png", uri
                        )
                    ):
                        result[path + "/c/2/0/c/0"] = caption
            for key, child in value.items():
                walk(child, path + "/" + key, depth + 1)

    walk(json_object_from_bytes(ast_bytes).get("blocks"), "blocks", 0)
    return result


def image_sizing_attributes(image: dict[str, Any]) -> list[list[str]]:
    """Preserve ordered declarations and duplicates across both Source ASTs."""
    return [
        pair
        for pair in image["attributes"][2]
        if pair[0].lower() in {"style", "height", "width", "data-template-max-height"}
    ]


def _same_figure_caption(original: list[Any], projected: list[Any], *, registered: bool) -> bool:
    """Allow the cross-reference filter's exact numbered prefix on a verified caption pair.

    The complete projected caption (including its number) still has separate
    visible text and layout obligations. Each registry binding requires a
    single Image whose alternative is identical to its own Figure caption.
    """
    if original == projected:
        return True
    if not registered or not original or len(projected) != len(original) + 4 or projected[4:] != original:
        return False
    number = projected[2]
    return (
        projected[:2] == [{"t": "Str", "c": "Figure"}, {"t": "Space"}]
        and isinstance(number, dict)
        and set(number) == {"t", "c"}
        and number["t"] == "Str"
        and isinstance(number["c"], str)
        and re.fullmatch(r"[1-9][0-9]*:", number["c"]) is not None
        and projected[3] == {"t": "Space"}
    )


def compile_original_image_alt(
    original_ast: bytes, projected_ast: bytes, *, html_registry: ArtifactSnapshot | None = None
) -> dict[str, Any]:
    """Retain every rich alternative before transformation; never flatten it away.

    Literal Str/Space and exact modern Figure Str/Space/Math caption aliases
    have a finite independent HTML alt string model. Other rich, raw, empty
    and line-breaking alternatives retain their complete explicit obligations.
    Original/projected target rewrites are owned by the authenticated source
    transformation reader, rather than accepted on a basename match here.
    """
    original, projected = _images(original_ast), _images(projected_ast)
    aliases = figure_caption_image_aliases(original_ast)
    captions = web_mermaid_captions(original_ast)
    projected_captions = web_mermaid_captions(projected_ast)
    findings: list[dict[str, Any]] = []
    blockers: list[str] = []
    from infrastructure.reporting.native_html_registry import registered_images

    original_records = registered_images(original_ast, html_registry)
    projected_records = registered_images(projected_ast, html_registry)
    rows = []
    if len(original) != len(projected):
        findings.append({"code": "html.figure.alt-source-count"})
    for index, image in enumerate(original):
        expected: str | None = ""
        alternative = image["alternative_ast"]
        for node in alternative:
            if node.get("t") == "Str" and isinstance(node.get("c"), str):
                expected += node["c"]
            elif node.get("t") == "Space":
                if expected is None:
                    raise ValueError("literal image alternative lost its exact source text")
                expected += " "
            else:
                expected = None
                break
        alias = aliases.get(image["source_id"].removeprefix("image-alt:"))
        if alias is not None:
            expected = alias["expected_alt"]
        projection = projected[index] if index < len(projected) else None
        caption = captions.get(image["source_id"].removeprefix("image-alt:"))
        projected_caption = (
            projected_captions.get(projection["source_id"].removeprefix("image-alt:")) if projection else None
        )
        if projection and image_sizing_attributes(image) != image_sizing_attributes(projection):
            findings.append({"code": "html.figure.source-style", "source_id": image["source_id"]})
        if caption != projected_caption or (caption and projection and image["target"] != projection["target"]):
            findings.append({"code": "html.figure.mermaid-source", "source_id": image["source_id"]})
        registered = original_records.get(image["source_id"].removeprefix("image-alt:"))
        observed = projected_records.get(projection["source_id"].removeprefix("image-alt:")) if projection else None
        if registered != observed or (
            registered is not None and projection and image["target"] != projection["target"]
        ):
            findings.append({"code": "html.figure.registry", "source_id": image["source_id"]})
        if registered is not None:
            expected = registered["expected_alt"]
        if not expected and registered is None:
            blockers.append(
                image["source_id"]
                + ": rich/empty/line-breaking original alt needs a specific independent writer string model"
            )
            expected = None
        if projection is not None and (
            not _same_figure_caption(
                alternative, projection["alternative_ast"], registered=registered is not None and registered == observed
            )
            or (alias is not None and any(item[0] == "alt" for item in projection["attributes"][2]))
        ):
            findings.append({"code": "html.figure.alt-source", "source_id": image["source_id"]})
        rows.append(
            {
                **image,
                "native_target": (
                    registered["native_target"]
                    if registered is not None
                    else deployed_figure_path(projection["target"][0])
                    if projection
                    else None
                ),
                **({"registry": registered} if registered is not None else {}),
                "projected_alternative_ast": projection["alternative_ast"] if projection else None,
                "expected_alt": expected,
                **({"mermaid_caption": caption} if caption is not None else {}),
                **({"caption_alias": alias} if alias is not None else {}),
            }
        )
    base = {
        "schema_version": ALT_SCHEMA,
        "original_ast_sha256": hashlib.sha256(original_ast).hexdigest(),
        "projected_ast_sha256": hashlib.sha256(projected_ast).hexdigest(),
        "images": rows,
        "findings": findings,
        "blockers": blockers,
    }
    return {**base, "digest": canonical_digest(base)}


def inspect_original_image_alt(source: dict[str, Any], dom: dict[str, Any]) -> dict[str, Any]:
    """Bind each complete source occurrence to a distinct actual native image."""
    if source.get("schema_version") != ALT_SCHEMA or source.get("digest") != canonical_digest(
        {key: value for key, value in source.items() if key != "digest"}
    ):
        raise ValueError("original image alternative source witness changed")
    used: set[int] = set()
    findings = list(source["findings"])
    findings.extend(registry_census((row["registry"] for row in source["images"] if "registry" in row), dom["images"]))
    observations = []
    for row in source["images"]:
        selected = next(
            (
                index
                for index, image in enumerate(dom["images"])
                if index not in used and image["src"] == row["native_target"]
            ),
            None,
        )
        if selected is None:
            findings.append({"code": "html.figure.alt-source", "source_id": row["source_id"]})
            continue
        used.add(selected)
        image = dom["images"][selected]
        if type(image.get("alt_present")) is not bool or not (
            image.get("alt") is None or isinstance(image.get("alt"), str)
        ):
            raise ValueError("actual browser omitted image alt attribute observation")
        if "registry" in row and not matches_image_context(row["registry"], image):
            findings.append(
                {"code": "html.figure.registry-context", "source_id": row["source_id"], "image_index": selected}
            )
        if row["expected_alt"] is not None and (not image["alt_present"] or image["alt"] != row["expected_alt"]):
            findings.append({"code": "html.figure.alt", "source_id": row["source_id"], "image_index": selected})
        observations.append(
            {
                "source_id": row["source_id"],
                "image_index": selected,
                "alt_present": image["alt_present"],
                "native_alt": image["alt"],
                "alternative_ast_digest": canonical_digest(row["alternative_ast"]),
            }
        )
    result = {
        "source_digest": source["digest"],
        "images": observations,
        "findings": findings,
        "blockers": list(source["blockers"]),
    }
    return {**result, "status": "fail" if findings else "blocked" if result["blockers"] else "pass"}


def replay_original_image_alt(
    original_ast: bytes,
    projected_ast: bytes,
    dom: dict[str, Any],
    raw: dict[str, Any],
    *,
    html_registry: ArtifactSnapshot | None = None,
) -> dict[str, Any]:
    result = inspect_original_image_alt(
        compile_original_image_alt(original_ast, projected_ast, html_registry=html_registry), dom
    )
    if result != raw:
        raise ValueError("independent original rich image alternative replay differs")
    return result
