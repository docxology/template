"""Read repository metadata files without executing project code."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml
from markdown_it import MarkdownIt

_CITATION_HEADING = re.compile(r"^##\s+\[?([^\]\s]+)\]?", re.MULTILINE)
_PACKAGE_VERSION = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
VERSION_PATTERN = re.compile(r"^(?:\d{4}\.\d{1,2}\.\d{1,2}(?:\.\d+)?|\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)$")
CITATION_REQUIRED_FIELDS: tuple[str, ...] = (
    "cff-version",
    "title",
    "authors",
    "license",
    "repository-code",
    "version",
    "date-released",
)
_CITATION_FIELD_PATTERNS: dict[str, re.Pattern[str]] = {
    "cff-version": re.compile(r"^cff-version:\s*\S", re.MULTILINE),
    "title": re.compile(r"^title:\s*\S", re.MULTILINE),
    "authors": re.compile(r"^authors:\s*$", re.MULTILINE),
    "license": re.compile(r"^license:\s*\S", re.MULTILINE),
    "repository-code": re.compile(r"^repository-code:\s*\S", re.MULTILINE),
    "version": re.compile(r"^version:\s*\S", re.MULTILINE),
    "date-released": re.compile(r"^date-released:\s*\S", re.MULTILINE),
}


def read_text(path: Path) -> str | None:
    """Return UTF-8 text for *path*, or ``None`` when unavailable."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def load_metadata_yaml(text: str, *, citation: bool = True) -> object:
    """Reject ambiguous release fields before PyYAML collapses duplicate keys.

    Check only the software identity or manuscript publication data. Unrelated
    rendering defaults and bibliographic entries retain normal YAML semantics.
    """
    try:
        loader = yaml.SafeLoader(text)
    except yaml.YAMLError as exc:
        raise ValueError("invalid metadata YAML") from exc
    active: set[yaml.Node] = set()
    checked: set[yaml.Node] = set()

    def check(node: yaml.Node, *, root: bool = False, paper: bool = False) -> None:
        if node in active:
            raise ValueError("recursive YAML alias in release metadata")
        if not paper and node in checked:
            return
        active.add(node)
        if isinstance(node, yaml.MappingNode):
            loader.flatten_mapping(node)
            keys: set[str] = set()
            for key, child in node.value:
                name = key.value
                if (root and not citation and name not in ("paper", "publication")) or (paper and name != "version"):
                    continue
                if not isinstance(name, str) or name in keys:
                    raise ValueError("duplicate or non-scalar release metadata key")
                keys.add(name)
                if not root or not citation or name in ("authors", "identifiers"):
                    check(child, paper=root and not citation and name == "paper")
        elif isinstance(node, yaml.SequenceNode):
            for child in node.value:
                check(child)
        active.remove(node)
        if not paper:
            checked.add(node)

    try:
        node = loader.get_single_node()
        if node is None:
            return None
        if isinstance(node, yaml.MappingNode):
            check(node, root=True)
        try:
            return loader.construct_document(node)
        except (AttributeError, KeyError, IndexError) as exc:
            # Malformed explicit !!timestamp, !!bool and !!int tags can escape PyYAML's error hierarchy.
            raise ValueError("invalid tagged YAML scalar") from exc
    except (RecursionError, OverflowError, yaml.YAMLError) as exc:
        raise ValueError("invalid metadata YAML") from exc
    finally:
        loader.dispose()


def normalize_version(value: object) -> str | None:
    """Normalize a version scalar to a stripped string without a leading ``v``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        return None
    if not text:
        return None
    if text[:1] in {"v", "V"} and text[1:2].isdigit():
        text = text[1:]
    return text


def is_valid_version(version: str | None) -> bool:
    """Return True when *version* is SemVer- or CalVer-shaped."""
    return bool(version and VERSION_PATTERN.match(version))


def is_valid_calver(version: str | None) -> bool:
    """Check a normalized YYYY.MM.DD[.N] against the Gregorian calendar."""
    if not version or not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?", version):
        return False
    try:
        date.fromisoformat(version[:10].replace(".", "-"))
    except ValueError:
        return False
    return True


def pyproject_version(root: Path) -> tuple[str | None, str | None, bool]:
    """Return ``(version, error, file_present)`` for ``pyproject.toml``."""
    path = Path(root) / "pyproject.toml"
    if not path.is_file():
        return None, None, False
    text = read_text(path)
    if text is None:
        return None, "pyproject.toml is unreadable", True
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return None, f"cannot parse pyproject.toml: {exc}", True
    project = data.get("project")
    if not isinstance(project, dict):
        return None, "pyproject.toml has no [project] table", True
    version = normalize_version(project.get("version"))
    if version is None:
        return None, "pyproject.toml [project].version is missing", True
    return version, None, True


def _reject_json_constant(token: str) -> None:
    """The JSON format does not include NaN or infinity."""
    raise ValueError(f"invalid JSON constant {token}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject repeated JSON keys before an npm manifest loses their original values."""
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate JSON key")
    return values


def package_json_info(root: Path, *, exact: bool = False) -> tuple[str | None, str | None, bool]:
    """Return ``(version, error, file_present)`` for ``package.json``."""
    path = Path(root) / "package.json"
    if not path.is_file():
        return None, None, False
    if exact:
        try:
            data = json.loads(
                path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_json_constant
            )
        except (OSError, ValueError, RecursionError):
            data = None
    else:
        data = json_object(path)
    if not isinstance(data, dict):
        return None, "package.json is unreadable or invalid JSON", True
    raw = data.get("version")
    if exact:
        if not isinstance(raw, str) or not raw:
            return None, "package.json version must be a nonempty string", True
        return raw, None, True
    version = normalize_version(raw)
    if version is None:
        return None, "package.json version is missing", True
    return version, None, True


def json_object(path: Path) -> dict[str, Any] | None:
    """Read a JSON object from *path*; return ``None`` when invalid or not an object."""
    text = read_text(path)
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def version_file_info(root: Path) -> tuple[str | None, str | None, bool]:
    """Return ``(version, error, file_present)`` for a ``VERSION`` file."""
    path = Path(root) / "VERSION"
    if not path.is_file():
        return None, None, False
    version = normalize_version(read_text(path))
    if version is None:
        return None, "VERSION file is empty", True
    return version, None, True


def codemeta_version(root: Path) -> tuple[str | None, str | None, bool]:
    """Return ``(version, error, file_present)`` for ``codemeta.json``."""
    path = Path(root) / "codemeta.json"
    if not path.is_file():
        return None, None, False
    data = json_object(path)
    if data is None:
        return None, "codemeta.json is unreadable or invalid JSON", True
    return normalize_version(data.get("version")), None, True


def zenodo_version(root: Path) -> tuple[str | None, str | None, bool]:
    """Return ``(version, error, file_present)`` for ``.zenodo.json``."""
    path = Path(root) / ".zenodo.json"
    if not path.is_file():
        return None, None, False
    data = json_object(path)
    if data is None:
        return None, ".zenodo.json is unreadable or invalid JSON", True
    return normalize_version(data.get("version")), None, True


def software_doi(identifier: dict[str, Any]) -> str | None:
    """Recognize declared DOIs, bare DOI values and DOI links in software identifiers."""
    value = str(identifier.get("value", "")).strip()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", value, flags=re.I)
    if (
        str(identifier.get("type", "")).strip().lower() == "doi"
        or doi != value
        or re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi)
    ):
        return doi
    return None


def software_identifiers_match(citation: dict[str, Any], pub: dict[str, Any]) -> bool:
    """Only check software identifiers, never DOIs in citations of other works."""
    identifiers = citation.get("identifiers", [])
    if not isinstance(identifiers, list):
        return False
    for item in identifiers:
        if not isinstance(item, dict):
            return False
        kind, value = item.get("type"), item.get("value")
        if not isinstance(kind, str) or not kind.strip() or not isinstance(value, str) or not value.strip():
            return False
        doi = software_doi(item)
        if doi is not None and doi not in (pub["doi"], pub["version_doi"]):
            return False
    return True


def _citation_claims_release(parsed: dict[str, Any]) -> bool:
    """Check the cited software itself, leaving DOIs of referenced works alone."""
    if "date-released" in parsed or "doi" in parsed:
        return True
    identifiers = parsed.get("identifiers", [])
    return not isinstance(identifiers, list) or any(
        not isinstance(item, dict) or software_doi(item) is not None for item in identifiers
    )


def _citation_license_url(parsed: dict[str, Any]) -> bool:
    """Accept a CFF 1.2.0 nonstandard license reference without fetching it."""
    if "license" in parsed or parsed.get("cff-version") != "1.2.0":
        return False
    value = parsed.get("license-url")
    if not isinstance(value, str) or not re.fullmatch(r"(?:https?|s?ftp)://[!-~]+", value):
        return False
    if re.search(r'%(?![0-9a-fA-F]{2})|[<>"{}|\\^\x60]', value):
        return False
    try:
        parts = urlsplit(value)
        # Accessing port also validates its range and syntax.
        _ = parts.port
        return bool(parts.hostname)
    except ValueError:
        return False


def citation_info(root: Path) -> dict[str, Any]:
    """Parse ``CITATION.cff`` fields without requiring a full CFF validator."""
    path = Path(root) / "CITATION.cff"
    if not path.is_file():
        return {"present": False, "parsed": False, "version": None, "fields": {}, "missing": ()}
    text = read_text(path)
    if text is None:
        return {
            "present": True,
            "parsed": False,
            "version": None,
            "fields": {},
            "missing": CITATION_REQUIRED_FIELDS,
            "error": "CITATION.cff is unreadable",
        }
    parsed: dict[str, Any] | None = None
    error: str | None = None
    try:
        loaded = load_metadata_yaml(text)
        if isinstance(loaded, dict):
            parsed = loaded
        else:
            error = "CITATION.cff is not a YAML mapping"
    except ValueError as exc:
        error = f"cannot parse CITATION.cff: {exc}"
    fields: dict[str, bool] = {}
    if parsed is not None:
        for key in _CITATION_FIELD_PATTERNS:
            if key == "version":
                fields[key] = normalize_version(parsed.get(key)) is not None
            elif key == "authors":
                authors = parsed.get(key)
                fields[key] = isinstance(authors, list) and bool(authors)
            else:
                value = parsed.get(key)
                fields[key] = value is not None and str(value).strip() != ""
    else:
        for key, pattern in _CITATION_FIELD_PATTERNS.items():
            fields[key] = bool(pattern.search(text))
    alternate_license = parsed is not None and _citation_license_url(parsed)
    missing = tuple(
        key
        for key in CITATION_REQUIRED_FIELDS
        if not fields.get(key, False) and not (key == "license" and alternate_license)
    )
    version = normalize_version(parsed.get("version")) if parsed is not None else None
    if parsed is None:
        match = re.search(r"^version:\s*[\"']?([^\"'\s#]+)", text, re.MULTILINE)
        version = normalize_version(match.group(1)) if match else None
    return {
        "present": True,
        "parsed": parsed is not None,
        "claims_release": parsed is None or _citation_claims_release(parsed),
        "error": error,
        "version": version,
        "fields": fields,
        "missing": missing,
    }


def _version_headings(text: str) -> list[tuple[str, str]]:
    """Read top-level version headings, excluding comments and code examples."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    versions: list[tuple[str, str]] = []
    for token in MarkdownIt("commonmark").disable("inline").parse(text):
        if token.type != "heading_open" or token.tag != "h2" or token.level != 0 or not token.map:
            continue
        heading = lines[token.map[0]].rstrip()
        match = _CITATION_HEADING.match(heading.lstrip())
        if match:
            value = normalize_version(match.group(1))
            if value and value.lower() != "unreleased":
                versions.append((value, heading))
    return versions


def changelog_versions(root: Path) -> list[str]:
    """Return planned and released CHANGELOG versions, newest first."""
    text = read_text(Path(root) / "CHANGELOG.md")
    return [version for version, _ in _version_headings(text)] if text else []


def planned_calver(changelog: str, primary: str) -> bool:
    """Require one exact first version heading and no release entry for that edition."""
    if not is_valid_calver(primary):
        return False
    headings = _version_headings(changelog)
    if not headings or headings[0] != (primary, f"## [{primary}] (planned)"):
        return False
    return all(version != primary for version, _ in headings[1:])


def package_versions(root: Path) -> list[tuple[str, str]]:
    """Return ``(relative_init_path, version)`` pairs for ``__version__`` declarations."""
    found: list[tuple[str, str]] = []
    candidates: list[Path] = []
    src = Path(root) / "src"
    if src.is_dir():
        candidates.extend(sorted(p for p in src.glob("*/__init__.py") if p.is_file()))
        flat = src / "__init__.py"
        if flat.is_file():
            candidates.append(flat)
    for candidate in candidates:
        text = read_text(candidate)
        if text is None:
            continue
        match = _PACKAGE_VERSION.search(text)
        if match:
            version = normalize_version(match.group(1))
            if version:
                found.append((candidate.relative_to(root).as_posix(), version))
    return found


def manuscript_config(root: Path, profile: dict[str, Any]) -> dict[str, Any]:
    """Load the configured manuscript config YAML."""
    manuscript = profile.get("manuscript", {}) if isinstance(profile.get("manuscript"), dict) else {}
    config_rel = str(manuscript.get("config", "docs/manuscript/config.yaml"))
    path = Path(root) / config_rel
    if not path.is_file():
        return {"present": False, "path": config_rel, "data": None, "error": None, "missing": True}
    text = read_text(path)
    if text is None:
        return {
            "present": True,
            "path": config_rel,
            "data": None,
            "error": "config.yaml is unreadable",
            "missing": False,
        }
    try:
        loaded = load_metadata_yaml(text, citation=False)
    except ValueError as exc:
        return {
            "present": True,
            "path": config_rel,
            "data": None,
            "error": f"cannot parse manifest config: {exc}",
            "missing": False,
        }
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        return {
            "present": True,
            "path": config_rel,
            "data": None,
            "error": "manifest config must be a YAML mapping",
            "missing": False,
        }
    return {"present": True, "path": config_rel, "data": loaded, "error": None, "missing": False}


def tracked_markdown_files(root: Path, exclude_prefixes: tuple[str, ...] = ()) -> list[Path]:
    """Return tracked Markdown files (or filesystem walk outside Git)."""
    resolved = Path(root).resolve()
    rels: list[str] | None = None
    # A directory with its own standalone manifest may live inside a larger
    # checkout. Do not adopt the enclosing repository's index in that case.
    if (resolved / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "ls-files", "-z", "--", "*.md"],
                cwd=resolved,
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            if proc.returncode == 0:
                # A valid empty index must not expose untracked manuscripts.
                rels = [item for item in proc.stdout.split("\0") if item]
        except (OSError, subprocess.SubprocessError):
            rels = None
    candidates: list[Path]
    if rels is not None:
        candidates = [resolved / rel for rel in rels]
    else:
        candidates = list(resolved.rglob("*.md"))
    excluded_parts = {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "output",
        "dist",
        "build",
        "__pycache__",
        ".pytest_cache",
    }
    files: list[Path] = []
    for path in candidates:
        try:
            relative = path.relative_to(resolved)
        except ValueError:
            continue
        if any(part in excluded_parts for part in relative.parts):
            continue
        rel = relative.as_posix()
        if any(
            rel == prefix.rstrip("/") or rel.startswith(prefix if prefix.endswith("/") else prefix + "/")
            for prefix in exclude_prefixes
        ):
            continue
        if path.is_file():
            files.append(path)
    return sorted(set(files))


def profile_markdown_files(root: Path, profile: dict[str, Any]) -> tuple[Path, ...]:
    """Snapshot one audit's filtered inventory for links, hygiene and shipping checks."""
    links = profile.get("links", {}) if isinstance(profile.get("links"), dict) else {}
    exclude = tuple(str(item) for item in links.get("exclude", []) or [])
    return tuple(tracked_markdown_files(root, exclude))


__all__ = [
    "CITATION_REQUIRED_FIELDS",
    "VERSION_PATTERN",
    "changelog_versions",
    "citation_info",
    "codemeta_version",
    "is_valid_calver",
    "is_valid_version",
    "json_object",
    "manuscript_config",
    "normalize_version",
    "package_json_info",
    "package_versions",
    "planned_calver",
    "profile_markdown_files",
    "pyproject_version",
    "read_text",
    "tracked_markdown_files",
    "version_file_info",
    "zenodo_version",
]
