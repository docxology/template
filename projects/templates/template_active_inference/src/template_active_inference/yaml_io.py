"""Shared YAML artifact read helpers with content-safe memoization."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


_HELD_INPUTS: ContextVar[dict[Path, bytes] | None] = ContextVar("held_yaml_inputs", default=None)


def _source_inputs(root: Path) -> dict[Path, bytes]:
    inputs: dict[Path, bytes] = {}
    for name in ("figures.yaml", "tracks.yaml", "data/claim_ledger.yaml"):
        path = root / name
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError(f"YAML input cannot use a symlink: {path}")
        if path.is_file():
            inputs[path] = path.read_bytes()
    return inputs


@contextmanager
def hold_yaml_inputs(root: Path) -> Iterator[None]:
    """Share exact authored inputs only during one manuscript generation pass."""
    root = root.resolve()
    inputs = _source_inputs(root)
    token = _HELD_INPUTS.set(inputs)
    try:
        yield
        if inputs != _source_inputs(root):
            raise RuntimeError("authored YAML changed during manuscript generation")
    finally:
        # Copied contexts share this dictionary even after the local reset.
        inputs.clear()
        _HELD_INPUTS.reset(token)


def held_yaml_bytes(path: Path) -> bytes | None:
    inputs = _HELD_INPUTS.get()
    return None if inputs is None else inputs.get(path.absolute())


@lru_cache(maxsize=256)
def _parse_yaml_cached(path_str: str, payload: bytes) -> dict[str, Any]:
    """Parse exact YAML bytes, memoized on (path, content)."""
    del path_str
    try:
        data = yaml.safe_load(payload.decode("utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return {}
    if not isinstance(data, dict):
        return {}
    return dict(data)


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping from ``path``; return ``{}`` when missing or invalid."""
    if not path.is_file():
        return {}
    try:
        payload = held_yaml_bytes(path)
        if payload is None:
            payload = path.read_bytes()
        loaded = copy.deepcopy(_parse_yaml_cached(str(path.resolve()), payload))
    except (OSError, ValueError):
        return {}
    if not isinstance(loaded, dict):
        return {}
    return dict(loaded)


def read_yaml(path: Path) -> dict[str, Any]:
    """Alias for :func:`load_yaml`."""
    return load_yaml(path)


__all__ = ["held_yaml_bytes", "hold_yaml_inputs", "load_yaml", "read_yaml"]
