"""Compatibility imports for fixed native stage launch, owned by reporting."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from infrastructure.reporting.native_tool_producer import NativeStageLaunch, launch_owned_native_stage

__all__ = ["NativeStageLaunch", "launch_owned_native_stage"]


def verified_native_stage_cache(repo: Path, scratch: Path) -> Path:
    """Select a native cache only for the admitted worker's own request directory."""
    from infrastructure.reporting.native_source_provider_bootstrap import stage_bytecode_prefix
    from infrastructure.reporting.native_stage_child_scope import current_native_stage_directory

    directory = current_native_stage_directory()
    if directory is None or directory != scratch:
        raise ValueError("native stage cache requires its actual live worker directory")
    return stage_bytecode_prefix(repo, directory)


def __getattr__(name: str) -> Any:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    from infrastructure.reporting import native_tool_producer

    return getattr(native_tool_producer, name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
