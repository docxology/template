"""Configuration schema types for manuscript metadata.

Defines TypedDict and dataclass types used across the config subsystem.
These are pure data definitions with no I/O or logic dependencies.

Type selection rationale:
- ``TypedDict``: used for external/YAML-sourced shapes where partial keys are
  normal (``total=False``) and dict compatibility matters (e.g., subscript access
  after ``yaml.safe_load``).
- ``@dataclass(frozen=True)``: used for internally-resolved value objects where
  all fields have defaults, immutability is required, and attribute access is
  preferred over dict subscript.

Per-project schema extensions
-----------------------------
Projects may register additional valid top-level keys via
:func:`register_project_schema_extension`. Once registered for a project,
those keys are accepted by :func:`infrastructure.core.config.loader.validate_config_keys`
without emitting "unknown config key" warnings. The registry is process-local
(a module-level dict) and is not persisted to disk; tests that mutate it
should call :func:`clear_project_schema_extensions` in a fixture.

Part of the infrastructure layer (Layer 1) - reusable across all projects.
"""

from dataclasses import dataclass
from typing import Any, Literal, Mapping, TypedDict


class AuthorConfig(TypedDict, total=False):
    """Configuration for a manuscript author."""

    name: str
    corresponding: bool
    orcid: str
    email: str


class _CoverConfig(TypedDict, total=False):
    """Configured title-page artwork and its plain-text alternative."""

    image: str
    alt: str


class PaperConfig(TypedDict, total=False):
    """Configuration for a paper's base metadata."""

    title: str
    frontmatter: list[str]
    cover: _CoverConfig


class _BookConfig(TypedDict, total=False):
    """Configuration for book-specific title-page metadata."""

    title: str
    cover: _CoverConfig


class _MetadataConfig(TypedDict, total=False):
    """Cross-format manuscript metadata and PDF accessibility opt-ins."""

    language: str
    license: str
    tagged_pdf: bool


class PublicationConfig(TypedDict, total=False):
    """Configuration for a paper's publication details."""

    doi: str
    software_doi: str | None


class TranslationsConfig(TypedDict, total=False):
    """Configuration for LLM translation settings."""

    enabled: bool
    languages: list[str]


class ReviewsConfig(TypedDict, total=False):
    """Configuration for LLM review settings."""

    enabled: bool
    types: list[str]


class LLMYAMLConfig(TypedDict, total=False):
    """YAML config schema for the ``llm:`` section of config.yaml."""

    translations: TranslationsConfig
    reviews: ReviewsConfig


class TestingConfig(TypedDict, total=False):
    """Configuration for test thresholds and coverage."""

    max_test_failures: int
    max_infra_test_failures: int
    max_project_test_failures: int
    infra_coverage_threshold: int
    project_coverage_threshold: int


class SteganographyConfigYAML(TypedDict, total=False):
    """YAML schema for the steganography config section."""

    enabled: bool
    overlays: bool
    overlays_enabled: bool
    barcodes: bool
    barcodes_enabled: bool
    metadata: bool
    metadata_enabled: bool
    hashing: bool
    hashing_enabled: bool
    encryption: bool
    encryption_enabled: bool
    overlay_text: str
    overlay_opacity: float
    pdf_password: str
    pdf_encryption_algorithm: str
    kmyth_enabled: bool
    kmyth_required: bool
    kmyth_binary_dir: str
    kmyth_source_dir: str
    kmyth_pcrs: list[int] | str
    kmyth_cipher: str
    kmyth_seal_artifacts: list[str] | str
    kmyth_output_suffix: str
    kmyth_overwrite: bool
    kmyth_timeout_seconds: int


class RenderFormatsConfig(TypedDict, total=False):
    """YAML schema for enabled manuscript render formats."""

    pdf: bool
    html: bool
    slides: bool
    docx: bool
    epub: bool


class RenderSlidesConfig(TypedDict, total=False):
    """YAML schema for semantic presentation composition."""

    profile: Literal["archive", "accessible"]
    max_prose_words: int
    max_table_rows: int
    min_figure_area_percent: int
    title_font_pt: int
    body_font_pt: int
    figure_label_font_pt: int
    reader_href: str


class RenderConfig(TypedDict, total=False):
    """YAML schema for the ``render:`` section of config.yaml."""

    link_color: str
    use_file_list: bool
    formats: RenderFormatsConfig
    slides: RenderSlidesConfig


class AnalysisConfig(TypedDict, total=False):
    """YAML schema for the ``analysis:`` section of config.yaml."""

    scripts: list[str]


@dataclass(frozen=True)
class ResolvedTestingConfig:
    """Immutable, fully-resolved testing configuration with defaults applied."""

    max_test_failures: int = 0
    max_infra_test_failures: int = 0
    max_project_test_failures: int = 0
    infra_coverage_threshold: int = 60
    project_coverage_threshold: int = 90


class ManuscriptConfig(TypedDict, total=False):
    """Full manuscript configuration combining all sections."""

    paper: PaperConfig
    authors: list[AuthorConfig]
    publication: PublicationConfig
    llm: LLMYAMLConfig
    testing: TestingConfig
    steganography: SteganographyConfigYAML
    render: RenderConfig
    analysis: AnalysisConfig
    validation: dict[str, Any]
    manuscript_dir: str
    files: list[str]
    prose: dict[str, Any]
    bibliography: dict[str, Any]
    report: dict[str, Any]
    book: _BookConfig
    layout: dict[str, Any]
    typography: dict[str, Any]
    front_matter: dict[str, Any]
    rendering: dict[str, Any]
    units: list[dict[str, Any]]
    appendices: dict[str, Any]
    accessibility: dict[str, Any]
    content_notes: dict[str, Any]
    chapter_metadata: dict[str, Any]
    export: dict[str, Any]
    keywords: list[str]
    metadata: _MetadataConfig
    project_config: dict[str, Any]  # passthrough for project-specific config sections
    experiment: dict[str, Any]  # passthrough for project experimental parameters
    sheaf: dict[str, Any]  # manifest-indexed manuscript composition configuration


def generate_manuscript_config_schema(
    project_name: str = "",
    *,
    include_registered_extensions: bool = True,
) -> dict[str, Any]:
    """Return a JSON Schema for top-level manuscript config keys.

    The schema is intentionally permissive inside each known block because
    projects can add domain-specific knobs. Strictness is applied at the
    top-level key boundary, where misspellings are easiest to catch.
    """
    properties: dict[str, Any] = {
        "paper": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "frontmatter": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "uniqueItems": True,
                    "description": "Ordered single-page paper sources between cover and contents",
                },
                "cover": {
                    "type": "object",
                    "properties": {
                        "image": {"type": "string"},
                        "alt": {
                            "type": "string",
                            "description": "Plain-text alternative for meaningful title-page artwork",
                        },
                    },
                    "additionalProperties": True,
                },
            },
            "additionalProperties": True,
        },
        "authors": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "corresponding": {"type": "boolean"},
                    "orcid": {"type": "string"},
                    "email": {"type": "string"},
                },
                "additionalProperties": True,
            },
        },
        "publication": {
            "type": "object",
            "properties": {
                "doi": {"type": "string"},
                "software_doi": {"type": ["string", "null"]},
            },
            "additionalProperties": True,
        },
        "llm": {"type": "object", "additionalProperties": True},
        "testing": {"type": "object", "additionalProperties": True},
        "steganography": {"type": "object", "additionalProperties": True},
        "render": {
            "type": "object",
            "properties": {
                "use_file_list": {"type": "boolean"},
                "link_color": {
                    "type": "string",
                    "minLength": 7,
                    "maxLength": 7,
                    "pattern": "^#[0-9A-Fa-f]{6}$",
                    "description": "Quoted RGB color shared by manuscript PDF and HTML links",
                },
                "formats": {
                    "type": "object",
                    "properties": {
                        "pdf": {"type": "boolean"},
                        "html": {"type": "boolean"},
                        "slides": {"type": "boolean"},
                        "docx": {"type": "boolean"},
                        "epub": {"type": "boolean"},
                    },
                    "additionalProperties": False,
                },
                "slides": {
                    "type": "object",
                    "properties": {
                        "profile": {"type": "string", "enum": ["archive", "accessible"]},
                        "max_prose_words": {"type": "integer", "minimum": 1, "maximum": 80},
                        "max_table_rows": {"type": "integer", "minimum": 1, "maximum": 8},
                        "min_figure_area_percent": {"type": "integer", "minimum": 70, "maximum": 100},
                        "title_font_pt": {"type": "integer", "minimum": 28, "maximum": 96},
                        "body_font_pt": {"type": "integer", "minimum": 20, "maximum": 72},
                        "figure_label_font_pt": {"type": "integer", "minimum": 16, "maximum": 48},
                        "reader_href": {"type": "string", "minLength": 1},
                    },
                    "additionalProperties": False,
                },
            },
            "additionalProperties": True,
        },
        "analysis": {
            "type": "object",
            "properties": {
                "scripts": {"type": "array", "items": {"type": "string"}},
            },
            "additionalProperties": True,
        },
        "validation": {"type": "object", "additionalProperties": True},
        "manuscript_dir": {"type": "string"},
        "files": {"type": "array", "items": {"type": "string"}, "minItems": 1, "uniqueItems": True},
        "prose": {"type": "object", "additionalProperties": True},
        "bibliography": {"type": "object", "additionalProperties": True},
        "report": {"type": "object", "additionalProperties": True},
        "book": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "cover": {
                    "type": "object",
                    "properties": {
                        "image": {"type": "string"},
                        "alt": {
                            "type": "string",
                            "description": "Plain-text alternative for meaningful title-page artwork",
                        },
                    },
                    "additionalProperties": True,
                },
            },
            "additionalProperties": True,
        },
        "layout": {"type": "object", "additionalProperties": True},
        "typography": {"type": "object", "additionalProperties": True},
        "front_matter": {"type": "object", "additionalProperties": True},
        "rendering": {"type": "object", "additionalProperties": True},
        "units": {"type": "array", "items": {"type": "object", "additionalProperties": True}},
        "appendices": {"type": "object", "additionalProperties": True},
        "accessibility": {"type": "object", "additionalProperties": True},
        "content_notes": {"type": "object", "additionalProperties": True},
        "chapter_metadata": {"type": "object", "additionalProperties": True},
        "export": {"type": "object", "additionalProperties": True},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "metadata": {
            "type": "object",
            "properties": {
                "language": {"type": "string"},
                "license": {"type": "string"},
                "tagged_pdf": {
                    "type": "boolean",
                    "default": False,
                    "description": "Opt into the compatible LuaLaTeX tagged-PDF path",
                },
            },
            "additionalProperties": {"type": "string"},
        },
        "project_config": {"type": "object", "additionalProperties": True},
        "experiment": {"type": "object", "additionalProperties": True},
        "sheaf": {"type": "object", "additionalProperties": True},
    }
    if include_registered_extensions:
        extensions: dict[str, Any] = {}
        extensions.update(get_project_schema_extensions(""))
        if project_name:
            extensions.update(get_project_schema_extensions(project_name))
        for key in extensions:
            properties.setdefault(key, {"description": "Registered project-specific extension"})

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://docxology.github.io/template/manuscript-config.schema.json",
        "title": "Research Template Manuscript Config",
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Per-project schema extensions
#
# Projects can register additional valid top-level keys without disabling
# global validation. The registry is module-local (process-scoped); tests must
# use ``clear_project_schema_extensions()`` in a fixture to avoid leakage.
# ─────────────────────────────────────────────────────────────────────────────

_PROJECT_SCHEMA_EXTENSIONS: dict[str, dict[str, Any]] = {}


def register_project_schema_extension(project_name: str, schema: Mapping[str, Any]) -> None:
    """Register additional valid top-level config keys for a project.

    Keys present in ``schema`` are accepted as valid top-level keys in
    ``manuscript/config.yaml`` for the named project; the validator
    won't warn on them. Schema values describe the expected type
    (e.g. ``dict``, ``list``, ``str``) — they are recorded for
    documentation purposes and not currently enforced beyond
    membership.

    Calling this function twice for the same ``project_name`` merges
    the new mapping into the existing one (later keys override
    earlier ones with the same name).

    Args:
        project_name: Name of the project (matches the directory name
            under ``projects/``). Empty string registers a global
            extension that applies to all projects.
        schema: Mapping of extra top-level key name to a type or
            description. Stored as-is.
    """
    if not isinstance(project_name, str):
        raise TypeError(f"project_name must be str, got {type(project_name).__name__}")
    bucket = _PROJECT_SCHEMA_EXTENSIONS.setdefault(project_name, {})
    bucket.update(dict(schema))


def get_project_schema_extensions(project_name: str) -> Mapping[str, Any]:
    """Return registered extensions for a project (or empty mapping).

    Args:
        project_name: Name of the project to look up.

    Returns:
        A read-only view of the per-project extension mapping. Empty
        mapping if nothing has been registered for the project.
    """
    return dict(_PROJECT_SCHEMA_EXTENSIONS.get(project_name, {}))


def clear_project_schema_extensions() -> None:
    """Test helper. Clears the registry.

    Use in a pytest fixture (autouse or explicit) to keep registry
    state from leaking between tests.
    """
    _PROJECT_SCHEMA_EXTENSIONS.clear()


__all__ = [
    "AnalysisConfig",
    "AuthorConfig",
    "LLMYAMLConfig",
    "ManuscriptConfig",
    "PaperConfig",
    "PublicationConfig",
    "RenderConfig",
    "RenderFormatsConfig",
    "RenderSlidesConfig",
    "ResolvedTestingConfig",
    "ReviewsConfig",
    "SteganographyConfigYAML",
    "TestingConfig",
    "TranslationsConfig",
    "clear_project_schema_extensions",
    "generate_manuscript_config_schema",
    "get_project_schema_extensions",
    "register_project_schema_extension",
]
