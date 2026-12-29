"""ProjectInfo dataclass for representing discovered projects.

This module defines the data structure used to represent a discovered
project and its directory layout within the repository.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from infrastructure.core.project_paths import resolve_source_manuscript_dir

from infrastructure.project.metadata import get_project_metadata


@dataclass
class ProjectInfo:
    """Information about a discovered project.

    Attributes:
        name: Project directory name
        path: Absolute path to project directory
        has_src: Whether project has src/ directory
        has_tests: Whether project has tests/ directory
        has_scripts: Whether project has scripts/ directory
        has_manuscript: Whether project has manuscript/ directory
        metadata: Raw metadata dict from pyproject.toml or config.yaml
        program: Parent program directory name (empty for standalone projects)
    """

    name: str
    path: Path
    has_src: bool
    has_tests: bool
    has_scripts: bool
    has_manuscript: bool
    metadata: dict[str, Any] = field(default_factory=dict)
    program: str = ""

    @property
    def is_valid(self) -> bool:
        """Check if project has minimum required structure."""
        return self.has_src and self.has_tests

    @property
    def qualified_name(self) -> str:
        """Full path-like name for display and selection.

        Returns:
            For standalone projects: just the name (e.g., "example_project")
            For nested projects: program/name (e.g., "cognitive_integrity/cogsec_multiagent_1_theory")
        """
        if self.program:
            return f"{self.program}/{self.name}"
        return self.name


def build_project_info(project_dir: Path, program: str = "") -> "ProjectInfo":
    """Build a ProjectInfo from a validated project directory.

    Centralises the concern of constructing a ProjectInfo from a directory path
    so that discovery.py focuses solely on filesystem walking.

    Args:
        project_dir: Path to the project directory.
        program: Parent program directory name (empty for standalone projects).

    Returns:
        Populated ProjectInfo instance.
    """
    metadata = get_project_metadata(project_dir)
    return ProjectInfo(
        name=project_dir.name,
        path=project_dir,
        has_src=(project_dir / "src").exists(),
        has_tests=(project_dir / "tests").exists(),
        has_scripts=(project_dir / "scripts").exists(),
        has_manuscript=resolve_source_manuscript_dir(project_dir).is_dir(),
        metadata=metadata,
        program=program,
    )
