"""Tests for dependency vendoring in materialize."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import pytest

from template_autopoiesis.core.grammar import KNOWN_DOMAINS, VENDORABLE_DEPS, force_domain, parse_grammar
from template_autopoiesis.core.expand import expand
from template_autopoiesis.gates.materialize import (
    child_name,
    materialize,
    _resolve_deps,
    _template_seam_file,
    _infra_seam_test_file,
    _vendor_infra_module,
)
from template_autopoiesis.gates.vendor_sources import _installed_sdk_root, source_root
from template_autopoiesis.gates.verify import verify_child_full


def _make_grammar(domain=None, seed=42, dep_mode="vendor", deps=None):
    block = {
        "seed": seed,
        "slots": [
            {"name": "primitive_domain", "options": list(KNOWN_DOMAINS)},
            {"name": "dep_mode", "options": [dep_mode]},
            {"name": "figure_profile", "options": ["minimal"]},
            {"name": "qr_profile", "options": ["off"]},
            {"name": "integrity_profile", "options": ["sha256"]},
        ],
        "deps": deps or [],
    }
    g = parse_grammar(block)
    if domain:
        g = force_domain(g, domain)
    return g


@pytest.fixture
def template_root():
    return Path(__file__).parent.parent.parent


# ---------------------------------------------------------------------------
# _vendor_infra_module
# ---------------------------------------------------------------------------


def test_vendor_infra_module_returns_tuple():
    template_root = Path(__file__).parent.parent.parent
    dest, content = _vendor_infra_module("glossary_gen", template_root)
    assert isinstance(dest, str)
    assert isinstance(content, str)


def test_vendor_infra_module_dest_under_vendored():
    template_root = Path(__file__).parent.parent.parent
    dest, _ = _vendor_infra_module("glossary_gen", template_root)
    assert dest.startswith("vendored/")


@pytest.mark.parametrize(
    ("module", "destination", "declaration"),
    [
        ("glossary_gen", "vendored/glossary_gen.py", "def build_api_index("),
        ("figure_manager", "vendored/figure_manager.py", "class FigureManager:"),
        ("steganography", "vendored/steganography/__init__.py", "from infrastructure.steganography.config import"),
    ],
)
def test_vendor_infra_module_uses_real_entry_point(template_root, module, destination, declaration):
    path, content = _vendor_infra_module(module, template_root)
    assert path == destination
    assert declaration in content


# ---------------------------------------------------------------------------
# _template_seam_file
# ---------------------------------------------------------------------------


def test_template_seam_file_imports_all():
    mods = ["logging", "glossary_gen"]
    seam = _template_seam_file(mods)
    assert "from . import logging" in seam
    assert "from . import glossary_gen" in seam


def test_template_seam_file_has_docstring():
    seam = _template_seam_file(["logging"])
    assert "Vendored" in seam


# ---------------------------------------------------------------------------
# _infra_seam_test_file
# ---------------------------------------------------------------------------


def test_infra_seam_test_file_has_test_functions():
    content = _infra_seam_test_file(["logging", "glossary_gen"])
    assert "def test_vendored_logging_importable" in content
    assert "def test_vendored_glossary_gen_importable" in content


def test_infra_seam_test_file_uses_importlib():
    content = _infra_seam_test_file(["logging"])
    assert "importlib" in content


# ---------------------------------------------------------------------------
# _resolve_deps — vendor mode
# ---------------------------------------------------------------------------


def test_resolve_deps_vendor_mode_adds_files(template_root):
    g = _make_grammar(domain="optimization", dep_mode="vendor", deps=["glossary_gen"])
    spec = expand(g)
    additions, manifest = _resolve_deps(spec, template_root)
    assert len(additions) > 0


def test_resolve_deps_vendor_mode_manifest_has_dep(template_root):
    g = _make_grammar(domain="optimization", dep_mode="vendor", deps=["glossary_gen"])
    spec = expand(g)
    _, manifest = _resolve_deps(spec, template_root)
    assert "glossary_gen" in manifest


def test_resolve_deps_vendor_mode_seam_init(template_root):
    g = _make_grammar(domain="optimization", dep_mode="vendor", deps=["glossary_gen"])
    spec = expand(g)
    additions, _ = _resolve_deps(spec, template_root)
    assert "vendored/__init__.py" in additions


def test_resolve_deps_empty_no_files(template_root):
    g = _make_grammar(domain="optimization", dep_mode="vendor", deps=[])
    spec = expand(g)
    additions, manifest = _resolve_deps(spec, template_root)
    assert len(additions) == 0
    assert len(manifest) == 0


# ---------------------------------------------------------------------------
# _resolve_deps — "template" dep_mode is a documented-but-unimplemented gap
# (SYNTAX.md describes a per-dependency template/vendor seam; the code only
# reads one scalar dep_mode). Rather than silently no-op (produce zero files
# and zero seam, indistinguishable from a bug), _resolve_deps must fail
# loudly so a fork cannot mistake the gap for a working feature.
# ---------------------------------------------------------------------------


def test_resolve_deps_template_mode_raises_not_implemented(template_root):
    g = _make_grammar(domain="optimization", dep_mode="template", deps=["glossary_gen"])
    spec = expand(g)
    with pytest.raises(NotImplementedError, match="dep_mode='template'"):
        _resolve_deps(spec, template_root)


def test_resolve_deps_template_mode_empty_deps_does_not_raise(template_root):
    # No deps requested → nothing to resolve, regardless of dep_mode.
    g = _make_grammar(domain="optimization", dep_mode="template", deps=[])
    spec = expand(g)
    additions, manifest = _resolve_deps(spec, template_root)
    assert additions == {}
    assert manifest == {}


def test_resolve_deps_unknown_dep_mode_raises_value_error(template_root):
    g = _make_grammar(domain="optimization", dep_mode="bogus_mode", deps=["glossary_gen"])
    spec = expand(g)
    with pytest.raises(ValueError, match="Unknown dep_mode"):
        _resolve_deps(spec, template_root)


def test_materialize_template_mode_raises_not_implemented(tmp_path, template_root):
    g = _make_grammar(domain="optimization", dep_mode="template", deps=["glossary_gen"])
    spec = expand(g)
    with pytest.raises(NotImplementedError):
        materialize(spec, out_root=tmp_path, template_root=template_root)


# ---------------------------------------------------------------------------
# Materialize with deps
# ---------------------------------------------------------------------------


def test_materialize_with_glossary_dep(tmp_path, template_root):
    g = _make_grammar(domain="optimization", dep_mode="vendor", deps=["glossary_gen"])
    spec = expand(g)
    result = materialize(spec, out_root=tmp_path, template_root=template_root)
    assert result.root.is_dir()
    # Should have vendored/__init__.py
    assert (result.root / "vendored" / "__init__.py").exists()


def test_missing_vendor_source_preserves_previous_child(tmp_path, template_root):
    repo = tmp_path / "repo"
    project = repo / "projects/templates/template_autopoiesis"
    for relative in ("src/template_autopoiesis/primitives", "tests/primitives"):
        shutil.copytree(template_root / relative, project / relative, ignore=shutil.ignore_patterns("__pycache__"))
    spec = expand(_make_grammar(domain="optimization", deps=["glossary_gen"]))
    output = tmp_path / "children"
    previous = output / child_name(spec)
    previous.mkdir(parents=True)
    marker = previous / "previous.txt"
    marker.write_text("preserved", encoding="utf-8")

    with pytest.raises(ValueError, match="infrastructure/documentation/glossary_gen.py"):
        materialize(spec, out_root=output, template_root=project, clean=True)
    assert marker.read_text(encoding="utf-8") == "preserved"
    assert not (previous / "provenance.json").exists()

    # Supply the true entry point alone. Missing transitive imports still block publication.
    source = repo / "infrastructure/documentation/glossary_gen.py"
    source.parent.mkdir(parents=True)
    _, content = _vendor_infra_module("glossary_gen", template_root)
    source.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="infrastructure/core/logging/utils.py"):
        materialize(spec, out_root=output, template_root=project, clean=True)
    assert marker.is_file()


@pytest.mark.parametrize(
    ("invalid_source", "message"),
    [
        ('"""Placeholder."""', "empty module"),
        ("def incomplete(", "invalid Python source"),
        ("import infrastructure.core.logging.utils", "unsupported SDK import"),
        ("from infrastructure import reporting", "unsupported package import"),
    ],
)
def test_vendor_rejects_unusable_source(tmp_path, invalid_source, message):
    spec = expand(_make_grammar(domain="optimization", deps=["figure_manager"]))
    source = tmp_path / "infrastructure/documentation/figure_manager.py"
    source.parent.mkdir(parents=True)
    source.write_text(invalid_source, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        _resolve_deps(spec, tmp_path)


def test_missing_standalone_infrastructure_does_not_use_an_ambient_import(tmp_path):
    with pytest.raises(FileNotFoundError, match="infrastructure"):
        _vendor_infra_module("steganography", tmp_path)
    with pytest.raises(ValueError, match="Unknown vendor dependency"):
        _vendor_infra_module("undeclared", tmp_path)


def test_standalone_requires_its_own_sdk_pin(tmp_path, template_root):
    metadata = (template_root / "pyproject.toml").read_text(encoding="utf-8")
    declared = tomllib.loads(metadata)["tool"]["template"]["platform_version"]
    other = declared + ".post1"
    supplied = tmp_path / "pyproject.toml"
    supplied.write_text(metadata.replace(declared, other), encoding="utf-8")
    with pytest.raises(ValueError, match="generator"):
        source_root(tmp_path)
    supplied.write_text(metadata.replace(f"template=={declared}", f"template=={other}"), encoding="utf-8")
    with pytest.raises(ValueError, match="dependency"):
        source_root(tmp_path)
    supplied.write_text("[project]\nname = 'missing-pin'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="platform_version"):
        source_root(tmp_path)


def test_standalone_without_installed_sdk_refuses_vendoring(tmp_path, template_root):
    shutil.copyfile(template_root / "pyproject.toml", tmp_path / "pyproject.toml")
    # Import the actual generator first, then limit discovery to the standard library.
    probe = """
import sys, sysconfig
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from template_autopoiesis.gates.vendor_sources import source_root
sys.path[:] = [sysconfig.get_path("stdlib")]
source_root(Path.cwd())
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", probe, str(template_root / "src")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "FileNotFoundError: vendoring requires the declared SDK" in result.stderr


@pytest.fixture
def installed_sdk():
    try:
        return distribution("research-project-template")
    except PackageNotFoundError:
        pytest.skip("Requires the genuine standalone SDK in the selected environment")


def test_standalone_rejects_incompatible_installed_sdk(installed_sdk):
    with pytest.raises(ValueError, match="installed SDK version"):
        _installed_sdk_root(installed_sdk.version + ".post1")


def test_standalone_uses_only_a_matching_installed_sdk_wheel(tmp_path, template_root, installed_sdk):
    sdk = installed_sdk
    if not any(str(item) == "infrastructure/__init__.py" for item in sdk.files or ()):
        pytest.skip("Editable checkout cannot exercise installed SDK wheel vendoring")
    shutil.copyfile(template_root / "pyproject.toml", tmp_path / "pyproject.toml")
    sdk_root = source_root(tmp_path)
    assert sdk_root == Path(str(sdk.locate_file("")))
    _, body = _vendor_infra_module("glossary_gen", tmp_path)
    assert body == (sdk_root / "infrastructure/documentation/glossary_gen.py").read_text(encoding="utf-8")


def test_vendor_rejects_linked_source(tmp_path):
    spec = expand(_make_grammar(domain="optimization", deps=["figure_manager"]))
    source = tmp_path / "infrastructure/documentation/figure_manager.py"
    source.parent.mkdir(parents=True)
    source.symlink_to(Path(__file__))
    with pytest.raises(ValueError, match="symlinks"):
        _resolve_deps(spec, tmp_path)


def test_all_declared_deps_work_without_parent_or_site_packages(tmp_path, template_root):
    spec = expand(_make_grammar(domain="optimization", deps=list(VENDORABLE_DEPS)))
    result = materialize(spec, out_root=tmp_path, template_root=template_root)
    assert verify_child_full(result.root).all_passed
    for module in VENDORABLE_DEPS:
        dest, source = _vendor_infra_module(module, template_root)
        assert result.files[dest].replace("from vendored.", "from infrastructure.") == source

    # Run the child's own checks with only its tree and the standard library.
    probe = """
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
checks = runpy.run_path("tests/test_vendored.py")
for name in sys.argv[1:]:
    checks[f"test_vendored_{name}_importable"]()
from vendored import figure_manager, glossary_gen
assert "vendored.steganography.metadata" in sys.modules
assert any(entry.name == "PrimitiveSpec" for entry in glossary_gen.build_api_index("primitives"))
registry = figure_manager.FigureManager("output/registry.json")
registry.register_figure("demo.png", "Example")
assert figure_manager.FigureManager("output/registry.json").get_figure("fig:demo").caption == "Example"
assert not any(name == "infrastructure" or name.startswith("infrastructure.") for name in sys.modules)
"""
    process = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", probe, *VENDORABLE_DEPS],
        cwd=result.root,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    (result.root / "vendored/steganography/config.py").unlink()
    assert not verify_child_full(result.root).all_passed
