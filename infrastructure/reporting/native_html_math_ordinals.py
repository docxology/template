"""Join replayed equation bindings to the exact authored and resolved HTML Math ordinals."""

from __future__ import annotations

from typing import Any

from infrastructure.reporting.native_format_semantic_equations import NumberedDisplay, _display, _span, _str


def numbered_role(
    left: dict[str, Any],
    right: dict[str, Any],
    source: tuple[Any, ...],
    target: tuple[Any, ...],
    equations: dict[str, NumberedDisplay],
) -> bool:
    """Only an exact, previously proven DisplayMath transformation can change a role."""
    if (
        len(source) != 4
        or source[0] != "blocks"
        or source[2] != "c"
        or target[:3] != source[:3]
        or target[4:] != ("c", 1, 0)
    ):
        return False
    binding = equations.get("ast:" + "/".join(map(str, source)))
    if not binding or binding["projected_id"] != "ast:" + "/".join(map(str, target)):
        return False
    authored = left["blocks"][source[1]]["c"]
    label, number = binding["label"], binding["number"]
    tex = authored[source[3]]["c"][1]
    expected = _span(tex, label, number)
    return bool(
        authored[source[3] : source[3] + 3] == [_display(tex), {"t": "Space"}, _str("{#" + label + "}")]
        and right["blocks"][target[1]]["c"][target[3]] == expected
        and binding["tex"] == expected["c"][1][0]["c"][1]
    )


def math_ordinals(
    original: list[list[str]], projected: list[list[str]], equations: dict[str, NumberedDisplay]
) -> dict[tuple[str, str], int]:
    """Index two whole rosters once, matching by ordinal and both occurrence IDs."""
    if (
        len(original) != len(projected)
        or len({key for key, _ in original}) != len(original)
        or len({key for key, _ in projected}) != len(projected)
        or not equations.keys() <= {key for key, _ in original}
    ):
        return {}
    positions = {}
    for index, ((source, tex), (target, rendered)) in enumerate(zip(original, projected, strict=True)):
        binding = equations.get(source)
        if binding is not None:
            if target != binding["projected_id"] or rendered != binding["tex"]:
                return {}
            tex += r"\qquad{(" + binding["number"] + ")}"
        if tex != rendered:
            return {}
        positions[source, target] = index

    # A cite or a new Span can shift paths. It cannot reverse two sites,
    # including two otherwise indistinguishable inline formulas.
    def order(identity: str) -> tuple[tuple[int, int | str], ...]:
        return tuple((0, int(part)) if part.isdecimal() else (1, part) for part in identity.split("/"))

    if sorted(positions, key=lambda pair: order(pair[0])) != sorted(positions, key=lambda pair: order(pair[1])):
        return {}
    return positions
