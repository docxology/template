"""Materialize a Spec into a complete runnable child project.

This module takes a resolved Spec and writes standalone analysis, primitives,
oracle tests, manuscript sources, and provenance under *out_root*. Its declared
core acceptance executes tests and numerical analysis. Child PDF rendering is
unsupported; dependency seams do not inherit acceptance from parent modules.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from ..core.expand import Spec
from ..manuscript.emit_templates import emit_all
from .integrity import tree_hash_from_content_hashes
from .custody_paths import confined_path
from .vendor_sources import include_dependencies, read_source, source_root

PROVENANCE_SCHEMA_VERSION = "autopoiesis/provenance/1"

# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class MaterializeResult:
    """Outcome of a materialize() call."""

    root: Path
    name: str
    files: dict[str, str]  # relative_path -> content
    tree_hash: str
    provenance_path: Path


# ---------------------------------------------------------------------------
# Child naming
# ---------------------------------------------------------------------------


def child_name(spec: Spec) -> str:
    """Derive a filesystem-safe name for the generated child project."""
    selections = dict(spec.selections)
    domain = selections.get("primitive_domain", "unknown")
    return f"child_{domain}_{spec.spec_hash}"


# ---------------------------------------------------------------------------
# Import rewriting
# ---------------------------------------------------------------------------


def _rewrite_kernel_imports(code: str) -> str:
    """Rewrite 'from src.primitives' imports to local 'from primitives'."""
    return (
        code.replace("from src.primitives", "from primitives")
        .replace("from .primitives", "from primitives")
        .replace("from template_autopoiesis.primitives", "from primitives")
    )


# ---------------------------------------------------------------------------
# Vendoring helpers
# ---------------------------------------------------------------------------

_VENDORABLE_MODULE_PATHS: dict[str, str] = {
    "logging": "infrastructure/core/logging/utils.py",
    "glossary_gen": "infrastructure/documentation/glossary_gen.py",
    "figure_manager": "infrastructure/documentation/figure_manager.py",
    "manuscript_injection": "infrastructure/rendering/manuscript_injection.py",
    "steganography": "infrastructure/steganography/__init__.py",
}

_VENDOR_CHECKS = {
    "logging": 'm.get_logger("child").name == "child"',
    "glossary_gen": '"`item`" in m.generate_markdown_table([m.ApiEntry("demo", "item", "function", "Example")])',
    "figure_manager": 'm.FigureMetadata("one", "one.png", "Example", "fig:one").to_dict()["label"] == "fig:one"',
    "manuscript_injection": 'm.substitute_manuscript_text("{{TITLE}}", {"TITLE": "Example"}) == ("Example", [])',
    "steganography": 'm.SteganographyConfig.from_dict({"enabled": False}).enabled is False',
}


def _vendor_kernel_sources(spec: Spec, template_root: Path) -> dict[str, str]:
    """Collect the primitive kernel sources for the selected domain."""
    domain = spec.primitive_domain
    files: dict[str, str] = {}

    # Copy base.py
    for fname in ["base.py", f"{domain}.py"]:
        src_path = confined_path(template_root, f"src/template_autopoiesis/primitives/{fname}", regular=True)
        content = src_path.read_text()
        files[f"primitives/{fname}"] = _rewrite_kernel_imports(content)

    # Write a minimal __init__.py that only imports the selected domain
    init_content = f'''"""Primitives package — generated for domain: {domain}."""
from __future__ import annotations

from .base import PrimitiveSpec


def collect_primitives() -> dict[str, tuple]:
    """Return registered primitive specs for the {domain} domain."""
    from . import {domain}
    return {{"{domain}": {domain}.PRIMITIVES}}


__all__ = ["PrimitiveSpec", "collect_primitives"]
'''
    files["primitives/__init__.py"] = init_content

    return files


def _vendor_infra_module(module: str, template_root: Path, *, resolved_root: Path | None = None) -> tuple[str, str]:
    """Read an advertised dependency's real entry point, never a placeholder."""
    if module not in _VENDORABLE_MODULE_PATHS:
        raise ValueError(f"Unknown vendor dependency {module!r}")
    root = resolved_root if resolved_root is not None else source_root(template_root)
    relative = _VENDORABLE_MODULE_PATHS[module]
    suffix = "/__init__.py" if relative.endswith("/__init__.py") else ".py"
    return f"vendored/{module}{suffix}", read_source(root, relative)


def _template_seam_file(template_modules: list[str]) -> str:
    """Generate the seam __init__.py that re-exports all vendored modules."""
    lines = ['"""Vendored infrastructure seam — auto-generated."""']
    for mod in template_modules:
        lines.append(f"from . import {mod}  # noqa: F401")
    return "\n".join(lines) + "\n"


def _infra_seam_test_file(template_modules: list[str]) -> str:
    """Generate a smoke test for the vendored seam."""
    lines = [
        '"""Smoke tests for vendored infrastructure seam."""',
        "import importlib",
        "",
        "",
    ]
    for mod in template_modules:
        lines.append(f"def test_vendored_{mod}_importable():")
        lines.append(f'    """Vendored {mod} must be importable."""')
        lines.append(f'    m = importlib.import_module("vendored.{mod}")')
        lines.append(f"    assert {_VENDOR_CHECKS[mod]}")
        if mod == "steganography":
            lines.extend(
                [
                    "    from xml.etree import ElementTree",
                    "    from vendored.steganography.config import DocumentMetadata",
                    "    from vendored.steganography.metadata import build_document_metadata, build_xmp_packet",
                    "    doc = DocumentMetadata(",
                    '        title="A & <B>", keywords=["A&B", "two"], timestamp="2026-01-01T00:00:00Z"',
                    "    )",
                    '    assert build_document_metadata(doc)["/Keywords"] == "A&B; two"',
                    "    packet = ElementTree.fromstring(build_xmp_packet(doc))",
                    '    assert packet.findtext(".//{*}title/{*}Alt/{*}li") == doc.title',
                ]
            )
        lines.append("")
    return "\n".join(lines)


def _resolve_deps(spec: Spec, template_root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve dependency vendoring.

    Returns (tree_additions, vendoring_manifest).
    """
    tree_additions: dict[str, str] = {}
    vendoring_manifest: dict[str, str] = {}

    if not spec.deps:
        return tree_additions, vendoring_manifest

    selections = dict(spec.selections)
    dep_mode = selections.get("dep_mode", "vendor")

    if dep_mode not in ("vendor", "template"):
        raise ValueError(f"Unknown dep_mode '{dep_mode}'. Known: ('vendor', 'template')")

    if dep_mode == "template":
        # A runtime import from the parent would break standalone child execution.
        raise NotImplementedError(
            "dep_mode='template' is a documented-but-unimplemented gap in "
            "materialize.py::_resolve_deps — see SYNTAX.md 'Deps Syntax' and "
            "the code comment at this raise site. Use dep_mode='vendor' "
            "instead, or implement the template seam contract before relying "
            "on this mode."
        )

    root = source_root(template_root)
    for dep in spec.deps:
        dest, content = _vendor_infra_module(dep, template_root, resolved_root=root)
        tree_additions[dest] = content
        vendoring_manifest[dep] = dest

    include_dependencies(root, tree_additions)
    mods = list(vendoring_manifest)
    tree_additions["vendored/__init__.py"] = _template_seam_file(mods)
    tree_additions["tests/test_vendored.py"] = _infra_seam_test_file(mods)
    return tree_additions, vendoring_manifest


# ---------------------------------------------------------------------------
# Tree builder
# ---------------------------------------------------------------------------


def _build_tree(spec: Spec, template_root: Path) -> dict[str, str]:
    """Assemble the full file tree for the child project."""
    tree: dict[str, str] = {}

    # Kernel / primitives
    tree.update(_vendor_kernel_sources(spec, template_root))

    # Deps
    dep_additions, _ = _resolve_deps(spec, template_root)
    tree.update(dep_additions)

    # The child-facing file bodies have one source of truth.  Keeping this
    # registry shared with ``emit_file`` prevents materialization from drifting
    # from the standalone template-emission API.
    tree.update(emit_all(spec))
    # Export the existing audited oracle tests, preserving every substantive
    # assertion while changing only the standalone package import prefix.
    oracle_tests = confined_path(
        template_root, f"tests/primitives/test_primitives_{spec.primitive_domain}.py", regular=True
    )
    tree["tests/test_primitives.py"] = oracle_tests.read_text(encoding="utf-8").replace(
        "from template_autopoiesis.primitives", "from primitives"
    )
    tree["tests/__init__.py"] = ""

    return tree


# ---------------------------------------------------------------------------
# Main materialize function
# ---------------------------------------------------------------------------


def materialize(
    spec: Spec,
    out_root: str | Path,
    template_root: str | Path,
    clean: bool = False,
) -> MaterializeResult:
    """Write a complete child project derived from *spec* under *out_root*.

    Parameters
    ----------
    spec:
        The expansion spec to materialize.
    out_root:
        Parent directory; the child will be created at out_root/child_name.
    template_root:
        Root of the template_autopoiesis project (contains src/, manuscript/).
    clean:
        If True, remove any existing child directory before writing.
    """
    out_root = Path(out_root)
    template_root = Path(template_root)
    name = child_name(spec)
    child_root = out_root / name

    if out_root.is_symlink() or child_root.is_symlink():
        raise ValueError("child materialization directories must not be symlinks")

    # Resolve every dependency before replacing a previous successful child.
    tree = _build_tree(spec, template_root)
    if clean and child_root.exists():
        shutil.rmtree(child_root)

    child_root.mkdir(parents=True, exist_ok=True)

    written: dict[str, str] = {}
    for rel_path, content in tree.items():
        abs_path = confined_path(child_root, rel_path)
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_text(content)
        written[rel_path] = content

    # Compute tree hash
    content_hashes = {k: v for k, v in written.items()}
    th = tree_hash_from_content_hashes({k: v for k, v in content_hashes.items()})

    # Provenance record
    provenance = {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "spec": spec.to_dict(),
        "tree_hash": th,
        "files": sorted(written.keys()),
    }
    prov_path = child_root / "provenance.json"
    prov_path.write_text(json.dumps(provenance, indent=2, sort_keys=True))

    return MaterializeResult(
        root=child_root,
        name=name,
        files=written,
        tree_hash=th,
        provenance_path=prov_path,
    )
