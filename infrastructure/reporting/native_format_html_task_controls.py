"""Source-owned Pandoc checkboxes, label placement, and independent native paint."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PIL import Image


TASK_SCRIPT = r"""
 const taskControls=[...document.querySelectorAll('input[type="checkbox"],ul.task-list input')].map(input=>{
  const label=input.parentElement, state=elementState(input);
  const indices=textIndices(label);
  const complete=input.matches('ul.task-list > li > label > input[type="checkbox"]:first-child')&&
   input.labels?.length===1&&input.labels[0]===label&&label.firstChild===input&&
   input.checked===input.defaultChecked&&!input.indeterminate&&!input.matches(':disabled')&&input.tabIndex===0&&
   getComputedStyle(input).pointerEvents!=='none'&&getComputedStyle(label).pointerEvents!=='none'&&
   !input.closest('[hidden],[inert],[aria-hidden="true" i],[aria-disabled="true" i]')&&
   !['aria-label','aria-labelledby','aria-checked','role'].some(key=>input.hasAttribute(key))&&
   input.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&
   !state.hidden&&!state.clipped&&Math.min(...state.box.slice(2))>0&&indices.length>0;
  if(complete)rows[indices[0]].task_marker=input.checked?'☒':'☐';
  return {...state,checked:input.checked,complete,label:label.textContent,text_indices:indices};
 });
"""


def task_markers(items: list[Any], path: str) -> dict[str, dict[str, Any]]:
    """Match only the leading marker of an actual list item. Keep the label as glyphs."""
    result = {}
    for i, item in enumerate(items):
        if not item or item[0]["t"] not in {"Plain", "Para"}:
            continue
        nodes = item[0]["c"]
        if len(nodes) < 3 or nodes[0] not in ({"t": "Str", "c": "☐"}, {"t": "Str", "c": "☒"}):
            continue
        if nodes[1] != {"t": "Space"} or any(node["t"] not in {"Str", "Space", "SoftBreak"} for node in nodes[2:]):
            raise ValueError("Task headings require an exact plain Pandoc label")
        label = "".join(node["c"] if node["t"] == "Str" else " " for node in nodes[2:])
        key = f"{path}/c/{i}/0/c/0"
        if not label.strip():
            raise ValueError("Task label is empty")
        result[key] = {"source_id": key, "checked": nodes[0]["c"] == "☒", "label": label}
    return result


def task_placements(expected: list[dict[str, Any]], dom: dict[str, Any]) -> list[dict[str, Any]]:
    """Require each authored task to be visible, usable, and next to its own label."""
    controls = dom.get("task_controls", [])
    if not isinstance(controls, list) or len(controls) != len(expected) or len(controls) > 4096:
        raise ValueError("HTML task control census differs from Source")
    result = []
    last = -1
    rows = dom["text"]
    for task, item in zip(expected, controls, strict=True):
        indices = item["text_indices"]
        box = item["box"]
        if (
            item["complete"] is not True
            or item["checked"] is not task["checked"]
            or item["hidden"] is not False
            or item["clipped"] is not False
            or item["label"].split() != task["label"].split()
            or not indices
            or any(type(i) is not int or not last < i < len(rows) for i in indices)
            or indices != list(range(indices[0], indices[-1] + 1))
            or len(box) != 4
            or any(type(n) not in (int, float) or not math.isfinite(n) for n in box)
        ):
            raise ValueError("HTML task control differs from its Source state or label")
        last = indices[-1]
        first = rows[indices[0]]
        x, y, width, height = box
        if (
            first.get("task_marker") != ("☒" if task["checked"] else "☐")
            or " ".join(rows[i]["text"] for i in indices).split() != task["label"].split()
            or any(rows[i]["hidden"] or rows[i]["clipped"] or not rows[i]["boxes"] for i in indices)
            or min(x, y) < 0
            or min(width, height) < 8
            or max(width, height) > 64
            or x + width > dom["width"]
            or y + height > dom["height"]
        ):
            raise ValueError("HTML task control lost its label or visible checkbox")
        left, top, _, line = first["boxes"][0]
        if not (0 < left - x - width <= line * 2 and top <= y + height / 2 <= top + line):
            raise ValueError("HTML checkbox moved away from the authored task")
        result.append({**task, "box": box})
    return result


def task_markup(tasks: list[dict[str, Any]]) -> str:
    """Position fresh native controls using only verified placement and original state."""
    parts = []
    for task in tasks:
        x, y, width, height = task["box"]
        checked = " checked" if task["checked"] else ""
        parts.append(
            f'<input type="checkbox"{checked} style="position:absolute;margin:0;'
            f'left:{x}px;top:{y}px;width:{width}px;height:{height}px">'
        )
    return "".join(parts)


def inspect_task_ink(
    tasks: list[dict[str, Any]], reference: Image.Image, candidate: Image.Image
) -> list[dict[str, str]]:
    """A hidden tick, covered input, or changed state must fail even when the DOM agrees."""
    findings = []
    for task in tasks:
        x, y, width, height = task["box"]
        box = math.floor(x), math.floor(y), math.ceil(x + width), math.ceil(y + height)
        original = reference.crop(box)
        if original.getcolors(1) is not None or original.tobytes() != candidate.crop(box).tobytes():
            findings.append({"code": "html.task.source-ink", "source_id": task["source_id"]})
    return findings
