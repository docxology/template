"""Doc import resolution checks."""

from __future__ import annotations

import ast
import importlib
import importlib.util
import re
from importlib.machinery import PathFinder
from pathlib import Path

from infrastructure.validation.docs._io import read_markdown
from infrastructure.validation.docs.consistency._shared import (
    Inconsistency,
    SHELL_NOQA_RE,
    iter_long_lived_docs,
    line_has_noqa,
)

_ANY_FENCE_RE = re.compile(
    r"^[ \t]*(?P<fence>`{3,}|~{3,})[ \t]*(?P<lang>[A-Za-z0-9_+-]*)[ \t]*\n"
    r"(?P<body>.*?)\n[ \t]*(?P=fence)[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_CODE_LANGS: frozenset[str] = frozenset({"python", "py", "python3", "", "text", "console", "bash", "sh", "shell"})
_DASH_M_RE = re.compile(r"\bpython(?:3(?:\.\d+)?)?\s+-m\s+(?P<mod>infrastructure(?:\.[A-Za-z_]\w*)+)")
_IMPORT_START_RE = re.compile(r"^\s*(?:from\s+infrastructure|import\s+infrastructure)\b")


def _module_member_exists(module: str, name: str) -> bool:
    """True if ``name`` is an attribute of ``module`` or an importable submodule."""
    try:
        mod = importlib.import_module(module)
    except BaseException:  # noqa: BLE001 - any import failure = unresolved
        return False
    if name == "*" or hasattr(mod, name):
        return True
    try:
        importlib.import_module(f"{module}.{name}")
        return True
    except BaseException:  # noqa: BLE001
        return False


def _strip_line_comment(line: str) -> str:
    """Strip a trailing ``# ...`` comment for paren-balance purposes only.

    Doc examples routinely annotate each imported name with an inline
    comment such as ``PUBLIC_FOND_NAMES,  # ('templates/x', ...)`` — a
    balanced paren pair *inside the comment* must not be mistaken for the
    import statement's own closing paren, or multi-line accumulation stops
    one line too early and the truncated fragment fails to parse.
    """
    idx = line.find("#")
    return line if idx == -1 else line[:idx]


def _needs_continuation(stmt: str) -> bool:
    """True if ``stmt`` is an incomplete multi-line import (unbalanced parens or `\\` EOL)."""
    balance_check = "\n".join(_strip_line_comment(ln) for ln in stmt.splitlines())
    return ("(" in balance_check and ")" not in balance_check) or stmt.rstrip().endswith("\\")


def _resolve_import_statement(stmt: str) -> str | None:
    """Return an error string if an ``infrastructure`` import does not resolve, else None."""
    try:
        tree = ast.parse(stmt.strip())
    except SyntaxError as e:
        return f"unparseable import: {e.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if not mod.startswith("infrastructure"):
                continue
            try:
                importlib.import_module(mod)
            except BaseException as e:  # noqa: BLE001
                return f"module '{mod}' not importable ({type(e).__name__})"
            for alias in node.names:
                if not _module_member_exists(mod, alias.name):
                    return f"cannot import '{alias.name}' from '{mod}'"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("infrastructure"):
                    try:
                        importlib.import_module(alias.name)
                    except BaseException as e:  # noqa: BLE001
                        return f"module '{alias.name}' not importable ({type(e).__name__})"
    return None


def check_doc_imports_resolve(repo_root: Path) -> list[Inconsistency]:
    """Flag ``infrastructure`` imports / ``-m infrastructure.X`` in docs that don't resolve."""
    issues: list[Inconsistency] = []
    for md in iter_long_lived_docs(repo_root):
        raw = read_markdown(md)
        if raw is None:
            continue
        # Commands also occur in inline examples and YAML run steps. A package
        # needs an executable __main__ module even when importing it works.
        changelog = md == repo_root / "CHANGELOG.md"
        released = False
        for line_no, line in enumerate(raw.splitlines(), 1):
            if changelog and line.startswith("## "):
                released = bool(re.match(r"^## \[\d+\.\d+\.\d+\]", line))
            if "-m" not in line or line_has_noqa(line) or SHELL_NOQA_RE.search(line):
                continue
            for match in _DASH_M_RE.finditer(line):
                mod = match.group("mod")
                if mod == "infrastructure.X":  # module placeholder in ISA.md
                    continue
                # The 3.8.0 release notes record the former flat publishing shim.
                # Still check this exact command in current guides and Unreleased.
                if released and mod == "infrastructure.publishing.metadata_export_cli":
                    continue
                try:
                    spec = importlib.util.find_spec(mod)
                    if spec is not None and spec.submodule_search_locations is not None:
                        spec = PathFinder.find_spec(f"{mod}.__main__", spec.submodule_search_locations)
                except (ImportError, AttributeError, ValueError):
                    spec = None
                if spec is None:
                    issues.append(
                        Inconsistency(
                            file=md,
                            line=line_no,
                            category="doc-import",
                            detail=f"`python -m {mod}` has no executable module",
                        )
                    )

        for fence in _ANY_FENCE_RE.finditer(raw):
            if fence.group("lang").lower() not in _CODE_LANGS:
                continue
            body = fence.group("body")
            base_line = raw[: fence.start("body")].count("\n") + 1
            body_lines = body.splitlines()
            i = 0
            while i < len(body_lines):
                line = body_lines[i]
                line_no = base_line + i
                if line_has_noqa(line) or SHELL_NOQA_RE.search(line):
                    i += 1
                    continue
                if _IMPORT_START_RE.match(line):
                    stmt = line
                    j = i
                    while _needs_continuation(stmt):
                        j += 1
                        if j >= len(body_lines):
                            break
                        stmt += "\n" + body_lines[j]
                    if not (line_has_noqa(stmt) or SHELL_NOQA_RE.search(stmt)):
                        err = _resolve_import_statement(stmt.replace("\\\n", "\n"))
                        if err:
                            issues.append(
                                Inconsistency(
                                    file=md,
                                    line=line_no,
                                    category="doc-import",
                                    detail=f"{err} (append `# noqa: docs-lint` for an intentional example)",
                                )
                            )
                    i = j
                i += 1
    return issues
