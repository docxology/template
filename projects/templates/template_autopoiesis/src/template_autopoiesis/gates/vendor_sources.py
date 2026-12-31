"""Collect the Python sources required by a child's declared infrastructure modules."""

from __future__ import annotations

import ast
import re
import tomllib
from collections.abc import Iterator
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from .._platform import required_platform_version
from .custody_paths import confined_path


def _installed_sdk_root(required: str) -> Path:
    """Require a real SDK distribution containing its own infrastructure sources."""
    try:
        sdk = distribution("research-project-template")
    except PackageNotFoundError as exc:
        raise FileNotFoundError("vendoring requires the declared SDK wheel") from exc
    if sdk.version != required:
        raise ValueError(f"installed SDK version {sdk.version} differs from the required {required}")
    if not any(str(item) == "infrastructure/__init__.py" for item in sdk.files or ()):
        raise FileNotFoundError("vendoring requires the declared SDK wheel with infrastructure sources")
    return Path(str(sdk.locate_file("")))


def source_root(template_root: Path) -> Path:
    """Use the selected checkout or the SDK pinned by both standalone project and generator."""
    root = template_root.absolute()
    if root.parent.name == "templates" and root.parent.parent.name == "projects":
        return root.parents[2]
    if (root / "infrastructure").exists():
        return root
    if not (root / "pyproject.toml").is_file():
        raise FileNotFoundError("vendoring requires an infrastructure source tree or the declared standalone SDK")
    try:
        metadata = tomllib.loads(read_source(root, "pyproject.toml"))
        required = metadata["tool"]["template"]["platform_version"]
    except (tomllib.TOMLDecodeError, KeyError, TypeError) as exc:
        raise ValueError("standalone project must declare platform_version") from exc
    if not isinstance(required, str) or not required.strip():
        raise ValueError("standalone project must declare platform_version")
    project = metadata.get("project")
    dependencies = project.get("dependencies") if isinstance(project, dict) else None
    pins = (
        [
            match.group(1)
            for dep in dependencies
            if isinstance(dep, str)
            if (match := re.fullmatch(r"research[-_]project[-_]template\s*==\s*([A-Za-z0-9.!+_-]+)", dep))
        ]
        if isinstance(dependencies, list)
        else []
    )
    if pins != [required]:
        raise ValueError("standalone SDK dependency must match platform_version")
    if required != required_platform_version():
        raise ValueError("standalone project and generator require different platform versions")
    return _installed_sdk_root(required)


def read_source(root: Path, relative: str) -> str:
    """Admit only confined regular source files within the child verifier's size limit."""
    try:
        source = confined_path(root, relative, regular=True)
        if source.stat().st_size > 1_048_576:
            raise ValueError("source exceeds the child custody limit")
        return source.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot vendor {relative}: {exc}") from exc


def _runtime_imports(node: ast.AST) -> Iterator[ast.ImportFrom]:
    """Follow lazy imports too, excluding dependencies used only by type checkers."""
    if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING":
        for statement in node.orelse:
            yield from _runtime_imports(statement)
        return
    if isinstance(node, ast.Import) and any(alias.name.split(".")[0] == "infrastructure" for alias in node.names):
        raise ValueError(f"unsupported SDK import in vendored source: {ast.unparse(node)}")
    if isinstance(node, ast.ImportFrom):
        if node.level or node.module == "infrastructure":
            raise ValueError(f"unsupported package import in vendored source: {ast.unparse(node)}")
        if node.module and node.module.startswith("infrastructure."):
            yield node
    for child in ast.iter_child_nodes(node):
        yield from _runtime_imports(child)


def include_dependencies(root: Path, files: dict[str, str]) -> None:
    """Relocate internal imports and include their sources without importing the SDK.

    Internal modules retain their qualified paths under the child's vendored
    namespace. Only requested package entry points need an initializer, so
    importing a logging helper never executes unrelated SDK package initializers.
    """
    pending = list(files)
    while pending:
        destination = pending.pop()
        source = files[destination]
        try:
            tree = ast.parse(source, filename=destination)
        except SyntaxError as exc:
            raise ValueError(f"invalid Python source for {destination}") from exc
        if not any(not isinstance(item, (ast.Expr, ast.Pass)) for item in tree.body):
            raise ValueError(f"cannot vendor empty module {destination}")
        lines = source.splitlines(keepends=True)
        for statement in _runtime_imports(tree):
            assert statement.module is not None
            module = statement.module
            local = module.replace("infrastructure.", "vendored.", 1)
            index = statement.lineno - 1
            prefix = f"from {module} import"
            if prefix not in lines[index]:
                raise ValueError(f"cannot relocate {module} in {destination}")
            lines[index] = lines[index].replace(prefix, f"from {local} import", 1)
            path = local.replace(".", "/") + ".py"
            if path not in files:
                files[path] = read_source(root, module.replace(".", "/") + ".py")
                pending.append(path)
        files[destination] = "".join(lines)
