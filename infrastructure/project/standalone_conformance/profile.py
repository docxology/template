"""Default profile, loading, and exemption handling for standalone conformance."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from infrastructure.project.standalone_conformance.models import STANDARD_NAME, STANDARD_VERSION

PUBLIC_REQUIRED_FILES: tuple[str, ...] = (
    "README.md",
    "LICENSE",
    "CITATION.cff",
    "CHANGELOG.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "pyproject.toml",
    "docs/README.md",
    "docs/documentation-index.md",
    "docs/repository-standard.md",
    "docs/verification.md",
    "docs/manuscript/README.md",
    "docs/manuscript/config.yaml",
    "docs/manuscript/references.bib",
    "docs/api/README.md",
)
PRIVATE_REQUIRED_FILES: tuple[str, ...] = tuple(item for item in PUBLIC_REQUIRED_FILES if item != "CITATION.cff")
DEFAULT_REQUIRED_DIRECTORIES: tuple[str, ...] = (
    "docs",
    "docs/manuscript",
    "docs/api",
    "docs/guides",
    "tests",
    ".github/workflows",
)
DEFAULT_RECOMMENDED_FILES: tuple[str, ...] = ("codemeta.json", "compliance_profile.yaml", "run.sh")

DEFAULT_PROFILE: dict[str, Any] = {
    "standard": STANDARD_NAME,
    "standard_version": STANDARD_VERSION,
    "visibility": "public",
    "required_files": list(PUBLIC_REQUIRED_FILES),
    "required_directories": list(DEFAULT_REQUIRED_DIRECTORIES),
    "recommended_files": list(DEFAULT_RECOMMENDED_FILES),
    "tests": {"minimum_test_files": 1},
    "manuscript": {
        "root": "docs/manuscript",
        "config": "docs/manuscript/config.yaml",
        "bibliography": "docs/manuscript/references.bib",
        "not_planned": False,
        "not_planned_reason": "",
    },
    "api_docs": {
        "directory": "docs/api",
        "readme": "docs/api/README.md",
        "generated_index": "docs/api/index.md",
        "agents": "docs/api/AGENTS.md",
    },
    "ci": {
        "local_only": False,
        "local_only_reason": "",
        "require_pinned_actions": False,
    },
    "links": {
        "exclude": ["docs/_generated/"],
        "generated_prefixes": ["output/"],
    },
    "exemptions": [],
}

_MERGE_DICT_KEYS = frozenset({"tests", "manuscript", "api_docs", "ci", "links"})
_VALID_VISIBILITIES = frozenset({"public", "private"})


@dataclass(frozen=True)
class ExemptionRule:
    """A parsed exemption entry from ``compliance_profile.yaml``."""

    check_id: str
    reason: str
    expires: date | None
    raw_expires: str
    valid: bool
    error: str


def default_profile(visibility: str = "public") -> dict[str, Any]:
    """Return a deep copy of the default profile for *visibility*."""
    profile = deepcopy(DEFAULT_PROFILE)
    normalized = visibility if visibility in _VALID_VISIBILITIES else "public"
    profile["visibility"] = normalized
    if normalized == "private":
        profile["required_files"] = list(PRIVATE_REQUIRED_FILES)
    return profile


def _profile_path(root: Path, profile_path: Path | None) -> Path:
    return Path(profile_path) if profile_path is not None else Path(root) / "compliance_profile.yaml"


def _parse_profile(text: str) -> Any:
    """Reject ambiguous version policy keys before constructing the profile."""
    loader = yaml.SafeLoader(text)
    try:
        root = loader.get_single_node()
        if root is None:
            return None
        if isinstance(root, yaml.MappingNode):
            loader.flatten_mapping(root)
            policies = [value for key, value in root.value if key.value == "versioning"]
            if len(policies) > 1:
                raise ValueError("duplicate versioning declaration")
            if policies and isinstance(policies[0], yaml.MappingNode):
                policy = policies[0]
                loader.flatten_mapping(policy)
                names = [key.value for key, _ in policy.value]
                for field in ("scheme", "package_json_format"):
                    if names.count(field) > 1:
                        raise ValueError(f"duplicate versioning.{field} declaration")
        return loader.construct_document(root)
    finally:
        loader.dispose()


def _read_profile_yaml(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.is_file():
        return None, None
    try:
        loaded = _parse_profile(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError, yaml.YAMLError) as exc:
        return None, f"cannot parse {path.name}: {exc}"
    if loaded is None:
        return {}, None
    if not isinstance(loaded, dict):
        return None, f"{path.name} must contain a YAML mapping"
    return loaded, None


def load_profile(
    root: Path | str,
    *,
    visibility: str | None = None,
    profile_path: Path | str | None = None,
) -> dict[str, Any]:
    """Load ``compliance_profile.yaml`` merged over defaults.

    The resolved profile carries two internal keys: ``_load_error`` (str or
    ``None``) and ``_source`` (path description).  Callers ignore them when
    serializing the profile.
    """
    root_path = Path(root)
    explicit_path = Path(profile_path) if profile_path is not None else None
    if visibility is not None and visibility not in _VALID_VISIBILITIES:
        profile = default_profile("public")
        profile["_load_error"] = f"invalid visibility {visibility!r}; expected one of public, private"
        profile["_source"] = "built-in"
        return profile
    path = _profile_path(root_path, explicit_path)
    loaded, error = _read_profile_yaml(path)
    profile = default_profile(visibility or "public")
    source = "built-in"
    json_profile = False
    if loaded is not None:
        source = str(path)
        json_profile = True
        had_required_files = "required_files" in loaded
        for key, value in loaded.items():
            if key in _MERGE_DICT_KEYS and isinstance(value, dict) and isinstance(profile.get(key), dict):
                profile[key].update(value)
            else:
                profile[key] = value
        if not had_required_files and "required_files" not in loaded:
            resolved_visibility = visibility or str(loaded.get("visibility", "public"))
            if resolved_visibility == "private":
                profile["required_files"] = list(PRIVATE_REQUIRED_FILES)
        if visibility is None:
            configured = loaded.get("visibility")
            if configured in _VALID_VISIBILITIES:
                profile["visibility"] = configured
    if visibility is not None:
        profile["visibility"] = visibility
        if json_profile and loaded is not None and "required_files" not in loaded and visibility != "public":
            profile["required_files"] = list(PRIVATE_REQUIRED_FILES)
    profile["_load_error"] = error
    profile["_source"] = source
    return profile


def parse_exemptions(profile: dict[str, Any]) -> tuple[list[ExemptionRule], list[str]]:
    """Parse and validate the profile's exemption list."""
    raw = profile.get("exemptions", [])
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["exemptions must be a list of mappings with id/check and reason"]
    rules: list[ExemptionRule] = []
    errors: list[str] = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            errors.append(f"exemption #{index} is not a mapping")
            continue
        check_id = str(item.get("id", item.get("check", ""))).strip()
        reason = str(item.get("reason", "")).strip()
        raw_expires = str(item.get("expires", "")).strip()
        expires: date | None = None
        error = ""
        if not check_id:
            error = "missing check id"
        elif not reason:
            error = "missing reason"
        else:
            if raw_expires:
                try:
                    expires = date.fromisoformat(raw_expires)
                except ValueError:
                    error = f"invalid expires date {raw_expires!r}; expected YYYY-MM-DD"
        if error:
            errors.append(f"exemption {check_id or '#' + str(index)}: {error}")
        rules.append(
            ExemptionRule(
                check_id=check_id,
                reason=reason,
                expires=expires,
                raw_expires=raw_expires,
                valid=not error,
                error=error,
            )
        )
    return rules, errors


def exemption_matches(check_id: str, rule: ExemptionRule) -> bool:
    """Return True when *rule* applies to *check_id* (exact id or ``prefix*``)."""
    if not rule.valid:
        return False
    pattern = rule.check_id
    if pattern == "*":
        return True
    if pattern.endswith("*"):
        return check_id.startswith(pattern[:-1])
    return check_id == pattern


def exemption_active(rule: ExemptionRule, as_of: date) -> bool:
    """Return True when a valid exemption has not expired on *as_of*."""
    if not rule.valid:
        return False
    return rule.expires is None or rule.expires >= as_of


__all__ = [
    "DEFAULT_PROFILE",
    "DEFAULT_RECOMMENDED_FILES",
    "DEFAULT_REQUIRED_DIRECTORIES",
    "ExemptionRule",
    "PRIVATE_REQUIRED_FILES",
    "PUBLIC_REQUIRED_FILES",
    "default_profile",
    "exemption_active",
    "exemption_matches",
    "load_profile",
    "parse_exemptions",
]
