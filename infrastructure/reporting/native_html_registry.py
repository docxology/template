"""Bind the HTML writer's registry substitutions to individual Pandoc images."""

from __future__ import annotations

import hashlib
import stat
from collections import Counter
from typing import Any, Iterable
from urllib.parse import unquote

from infrastructure.core.exceptions import RenderingError
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.rendering._figure_alt_registry import FigureAltRegistry, rendered_figure_filename
from infrastructure.rendering._web_postprocess import deployed_figure_path
from infrastructure.reporting.release_readiness_snapshot import (
    ArtifactSnapshot,
    SnapshotReader,
    json_object_from_bytes,
    json_value_from_bytes,
)

_REGISTRY_LIMIT = 8 * 1024 * 1024


def held_registry(reader: SnapshotReader, scope: str) -> ArtifactSnapshot | None:
    """Hold the optional registry at the public project's exact output location."""
    if scope not in PUBLIC_PROJECT_NAMES:
        raise ValueError("HTML registry requires a declared public project")
    relative = f"projects/{scope}/output/figures/figure_registry.json"
    path = reader.public_path(relative)
    try:
        before = path.lstat()
    except FileNotFoundError:
        if path in reader.snapshots:
            raise ValueError("previously observed HTML registry disappeared") from None
        return None
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ValueError("HTML registry must be a single regular file")
    snapshot = reader.read(relative, max_bytes=_REGISTRY_LIMIT)
    after = reader.public_path(relative).lstat()
    for observed in (before, after):
        if observed.st_nlink != 1 or snapshot.identity != (
            observed.st_ino,
            observed.st_size,
            observed.st_mtime_ns,
            observed.st_ctime_ns,
        ):
            raise ValueError("HTML registry changed during admission")
    return snapshot


def _attributes(value: Any) -> tuple[str, bool]:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or not isinstance(value[0], str)
        or not isinstance(value[1], list)
        or not all(isinstance(name, str) for name in value[1])
        or not isinstance(value[2], list)
        or not all(
            isinstance(pair, list) and len(pair) == 2 and all(isinstance(field, str) for field in pair)
            for pair in value[2]
        )
    ):
        raise ValueError("malformed Pandoc figure attributes")
    return value[0], any(
        key.lower() in {"alt", "role", "tabindex", "hidden", "inert", "usemap", "contenteditable", "longdesc", "title"}
        or key.lower().startswith("aria-")
        for key, _ in value[2]
    )


def _image_filename(content: Any) -> str | None:
    if (
        not isinstance(content, list)
        or len(content) != 3
        or not isinstance(content[1], list)
        or not isinstance(content[2], list)
        or len(content[2]) != 2
        or not all(isinstance(field, str) for field in content[2])
    ):
        raise ValueError("malformed Pandoc image target")
    deployed = deployed_figure_path(content[2][0])
    name = rendered_figure_filename(deployed)
    if name is None:
        return None
    # The writer emits a decoded filename. A further URL decode by the browser
    # must not turn a retained filename into a traversal or another asset.
    if unquote(name) != name or any(ord(char) < 32 for char in name):
        raise ValueError("ambiguous registry filename after URL decoding")
    for prefix in ("figures/", "./figures/", "../figures/"):
        if deployed.startswith(prefix) and unquote(deployed[len(prefix) :], errors="strict") == name:
            return name
    raise ValueError("unsafe figure registry target")


def registered_images(ast_bytes: bytes, registry: ArtifactSnapshot | None) -> dict[str, dict[str, str]]:
    """Return exact registered deployment data keyed by the projected Image path."""
    if registry is None:
        return {}
    from infrastructure.reporting.native_format_pdf_semantic_plan import exact_figure_caption_alias, is_pandoc_text_leaf

    if len(registry.content) > _REGISTRY_LIMIT or hashlib.sha256(registry.content).hexdigest() != registry.sha256:
        raise ValueError("HTML figure registry differs from its bounded snapshot")
    try:
        records = FigureAltRegistry.from_payload(registry.path, json_value_from_bytes(registry.content)).records
    except RenderingError as exc:
        raise ValueError("invalid HTML figure registry") from exc
    labels = {record.label: record for record in records}
    filenames = Counter(record.filename for record in records)
    by_filename = {record.filename: record for record in records}
    blocks = json_object_from_bytes(ast_bytes).get("blocks")
    if not isinstance(blocks, list):
        raise ValueError("HTML registry comparison requires Pandoc blocks")
    result: dict[str, dict[str, str]] = {}
    seen_labels: set[str] = set()
    nodes = 0

    def bind_figure(node: dict[str, Any], path: str) -> bool:
        content = node.get("c")
        if not isinstance(content, list) or len(content) != 3:
            raise ValueError("malformed Pandoc Figure")
        label, override = _attributes(content[0])
        record = labels.get(label)
        if record is None:
            return False
        if label in seen_labels:
            raise ValueError("registered Figure label occurs more than once")
        seen_labels.add(label)
        # Only the single Image whose alternative repeats the entire visible
        # caption can receive registry text. Its caption remains a separate obligation.
        alias = exact_figure_caption_alias(node)
        if alias is None or not any(
            isinstance(item, dict) and item.get("t") == "Str" and isinstance(item.get("c"), str) and item["c"].strip()
            for item in alias[0]
        ):
            raise ValueError("registered Figure needs one Image with the exact nonempty caption alternative")
        _, relative_image = alias
        image_node: Any = node
        for member in relative_image:
            image_node = image_node[member]
        image = image_node["c"]
        name = _image_filename(image)
        if not name or name != record.filename or filenames[name] != 1:
            raise ValueError("registered Figure label and exact filename do not uniquely agree")
        image_id, image_override = _attributes(image[0])
        if image_id not in ("", label) or override or image_override or not record.alt_text:
            raise ValueError("registered Figure has conflicting identity or missing or overridden alt text")
        occurrence = path + "/" + "/".join(map(str, relative_image))
        if occurrence in result:
            raise ValueError("repeated registered Figure image occurrence")
        from infrastructure.rendering._web_figure_details import _details_identifier

        result[occurrence] = {
            **({"details_id": _details_identifier(record)} if record.long_description is not None else {}),
            "label": label,
            "image_id": image_id,
            "filename": name,
            "native_target": "../figures/" + name,
            "expected_alt": record.alt_text,
            "registry_sha256": registry.sha256,
        }
        return True

    def walk(value: Any, path: str, depth: int, *, in_figure: bool = False) -> int:
        nonlocal nodes
        nodes += 1
        if nodes > 100000 or depth > 256:
            raise ValueError("registered images exceed the finite source AST bound")
        if isinstance(value, list):
            return sum(
                walk(child, path + "/" + str(i), depth + 1, in_figure=in_figure) for i, child in enumerate(value)
            )
        if not isinstance(value, dict):
            return 0
        if depth < 256 and is_pandoc_text_leaf(value):
            return 0
        tag = value.get("t")
        registered = tag == "Figure" and bind_figure(value, path)
        count = 0
        if tag == "Image":
            count = 1
            content = value.get("c")
            if not isinstance(content, list):
                raise ValueError("malformed Pandoc image content")
            name = _image_filename(content)
            if path not in result and name is not None and name in filenames:
                # The writer restores the explicit empty alternative of a
                # decorative reuse outside a Figure. It cannot inherit the
                # alternative or long description of the labeled occurrence.
                if (
                    in_figure
                    or filenames[name] != 1
                    or _attributes(content[0]) != ("", False)
                    or content[1] != []
                    or content[2][1] != ""
                ):
                    raise ValueError("registered filename lacks its exact parent Figure label")
                result[path] = {
                    "label": by_filename[name].label,
                    "filename": name,
                    "native_target": "../figures/" + name,
                    "expected_alt": "",
                    "registry_sha256": registry.sha256,
                    "role": "decorative-reuse",
                }
        for key, child in value.items():
            if "/" in key:
                raise ValueError("ambiguous registered image AST path")
            count += walk(child, path + "/" + key, depth + 1, in_figure=in_figure or tag == "Figure")
        if registered and count != 1:
            raise ValueError("registered Figure contains multiple images")
        return count

    walk(blocks, "blocks", 0)
    return result


def matches_image_context(record: dict[str, str], image: dict[str, Any]) -> bool:
    """Require the native accessibility role and enclosing labeled occurrence."""
    owner = None if record.get("role") == "decorative-reuse" else record["label"]
    return (
        "figure_id" in image
        and image["figure_id"] == owner
        and image.get("image_id") == record.get("image_id", "")
        and image.get("accessible_override") is False
        and "aria_details" in image
        and image["aria_details"] == record.get("details_id")
        and ("details_id" not in record or image.get("details_label") == owner)
    )


def registry_census(records: Iterable[dict[str, str]], images: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Require an exact occurrence count, including explicit decorative reuses."""
    expected = Counter(record["native_target"] for record in records)
    if not expected:
        return []
    actual = Counter(image["src"] for image in images)
    resolved = {image["resolved_src"] for image in images if image["src"] in expected and image.get("resolved_src")}
    if any(actual[src] != count for src, count in expected.items()) or any(
        image["src"] not in expected and image.get("resolved_src") in resolved for image in images
    ):
        return [{"code": "html.figure.registry-count"}]
    return []
