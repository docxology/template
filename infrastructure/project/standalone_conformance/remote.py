"""Optional GitHub workflow-state checks for standalone repositories."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from infrastructure.project.standalone_conformance.metadata import read_text

_GITHUB_REMOTE = re.compile(
    r"(?:(?:https?|git|ssh|git\+ssh)://)?(?:[^/\s@]+@)?github\.com[:/](?P<slug>[^/\s]+/[^/\s]+?)(?:\.git)?"
)


def parse_github_slug(remote_url: str) -> str | None:
    """Extract ``owner/repo`` from a GitHub remote URL."""
    match = _GITHUB_REMOTE.fullmatch(remote_url.strip())
    if not match:
        return None
    return match.group("slug")


def is_git_checkout(root: Path) -> bool:
    """Require an actual checkout root, including a linked Git worktree."""
    resolved_root = Path(root).resolve()
    if not (resolved_root / ".git").exists():
        return False
    try:
        top_level = subprocess.run(
            ["git", "-C", str(resolved_root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        return top_level.returncode == 0 and Path(top_level.stdout.rstrip("\n")).resolve() == resolved_root
    except (OSError, subprocess.SubprocessError):
        return False


def repository_slug(root: Path, repository_url: str | None = None) -> str | None:
    """Resolve ``owner/repo`` from an explicit URL or the top-level repository's ``origin``."""
    if repository_url:
        slug = parse_github_slug(repository_url)
        if slug:
            return slug
    resolved_root = Path(root).resolve()
    if not is_git_checkout(resolved_root):
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(resolved_root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return parse_github_slug(proc.stdout)


@dataclass(frozen=True)
class RepositoryIdentity:
    """One checkout per audit. A profile override can never prove publication ownership."""

    root: Path

    @cached_property
    def origin(self) -> str | None:
        """Look up the real Git remote once, including an absent remote."""
        return repository_slug(self.root)

    def expected(self, configured: object) -> str | None:
        """Prefer a valid profile URL for URL consistency checks only."""
        if configured and (slug := parse_github_slug(str(configured))):
            return slug
        return self.origin


def workflow_states_from_payload(payload: Any) -> dict[str, dict[str, str]]:
    """Map workflow paths to ``{"name", "state"}`` from a GitHub API payload."""
    if not isinstance(payload, dict):
        return {}
    workflows = payload.get("workflows", [])
    if not isinstance(workflows, list):
        return {}
    states: dict[str, dict[str, str]] = {}
    for item in workflows:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path", "")).strip()
        if path.startswith("./"):
            path = path[2:]
        if not path:
            continue
        states[path] = {
            "name": str(item.get("name", "")),
            "state": str(item.get("state", "")),
        }
    return states


def actions_permissions_from_payload(payload: Any) -> dict[str, Any] | None:
    """Normalize repository Actions permissions from a GitHub API payload."""
    if not isinstance(payload, dict):
        return None
    return {
        "enabled": payload.get("enabled") is True,
        "allowed_actions": str(payload.get("allowed_actions", "")),
        "sha_pinning_required": payload.get("sha_pinning_required") is True,
    }


def fetch_actions_permissions(slug: str) -> tuple[dict[str, Any] | None, str | None]:
    """Query ``gh api`` for repository Actions permissions; return ``(permissions, error)``."""
    try:
        proc = subprocess.run(
            ["gh", "api", f"repos/{slug}/actions/permissions"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"gh invocation failed: {exc}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        return None, f"gh api failed for {slug}: {detail[0] if detail else 'unknown error'}"
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return None, f"gh api returned invalid JSON: {exc}"
    return actions_permissions_from_payload(payload), None


def fetch_workflow_states(slug: str) -> tuple[dict[str, dict[str, str]] | None, str | None]:
    """Query ``gh api`` for workflow states; return ``(states, error)``."""
    try:
        proc = subprocess.run(
            ["gh", "api", f"repos/{slug}/actions/workflows?per_page=100"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"gh invocation failed: {exc}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        return None, f"gh api failed for {slug}: {detail[0] if detail else 'unknown error'}"
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return None, f"gh api returned invalid JSON: {exc}"
    return workflow_states_from_payload(payload), None


def workflow_files(root: Path) -> list[Path]:
    """Return sorted workflow YAML files under ``.github/workflows``."""
    directory = Path(root) / ".github" / "workflows"
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir() if path.is_file() and path.suffix in {".yml", ".yaml"})


def workflow_file_texts(root: Path) -> list[tuple[str, str]]:
    """Return ``(relative_path, text)`` pairs for all workflow files."""
    root = Path(root)
    pairs: list[tuple[str, str]] = []
    for path in workflow_files(root):
        text = read_text(path)
        if text is not None:
            pairs.append((path.relative_to(root).as_posix(), text))
    return pairs


__all__ = [
    "RepositoryIdentity",
    "actions_permissions_from_payload",
    "fetch_actions_permissions",
    "fetch_workflow_states",
    "is_git_checkout",
    "parse_github_slug",
    "repository_slug",
    "workflow_file_texts",
    "workflow_files",
    "workflow_states_from_payload",
]
