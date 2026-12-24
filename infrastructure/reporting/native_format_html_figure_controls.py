"""Keyboard-accessible original-image links produced by the HTML writer."""

from __future__ import annotations

from typing import Any

from infrastructure.rendering._web_postprocess import deployed_figure_path, full_size_figure_name


def _caption(nodes: list[dict[str, Any]], depth: int = 0) -> str:
    """Resolve caption tags to word boundaries, as for the writer's accessible label."""
    if depth > 64:
        raise ValueError("Figure control caption exceeds the Source nesting limit")
    parts = []
    for node in nodes:
        kind = node["t"]
        value = node.get("c")
        if kind == "Str" and isinstance(value, str):
            parts.append(value)
        elif kind in {"Space", "SoftBreak", "LineBreak"}:
            parts.append(" ")
        elif kind in {"Code", "Math"} and isinstance(value, list) and len(value) == 2 and isinstance(value[1], str):
            parts.append(" " + value[1] + " ")
        elif kind in {"Strong", "Emph", "Span", "Link"} and isinstance(value, list):
            children = value[1] if kind in {"Span", "Link"} else value
            if not isinstance(children, list):
                raise ValueError("Figure link needs the original caption descendants")
            parts.append(" " + _caption(children, depth + 1) + " ")
        else:
            raise ValueError("Figure link needs a complete Source caption")
    return "".join(parts)


def full_size_control(
    content: list[Any], registered: dict[str, str] | None, *, caption: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Call only for an admitted exact caption alias or equivalent registry binding."""
    target = registered["native_target"] if registered else deployed_figure_path(content[2][0])
    return {
        "href": target,
        "image": target,
        "name": full_size_figure_name(" ".join(_caption(content[1] if caption is None else caption).split())),
        "target": "_blank",
        "rel": "noopener",
        "keyboard": True,
        "pair": True,
    }


def verify_figure_controls(expected: list[dict[str, Any]], dom: dict[str, Any]) -> None:
    """Every ordered label also needs a separately shaped, visible glyph run."""
    labels = [row for row in dom["text"] if "figure_control" in row]
    if (
        dom.get("figure_control_count", 0) != len(expected)
        or len(labels) != len(expected)
        or any(
            row["figure_control"] != expected[index]
            or row["glyph_flow"] != f"figure-control:{index}"
            or row["text"] != "Open full-size figure"
            or row["hidden"] is not False
            or row["clipped"] is not False
            or not row["boxes"]
            for index, row in enumerate(labels)
        )
    ):
        raise ValueError("HTML full-size figure controls differ from the ordered Source images")
