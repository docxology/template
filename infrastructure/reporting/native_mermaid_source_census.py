"""Exact current manuscript Mermaid fences, source positions and document order.

Discovery obeys the existing render source/hydration policy. SourceJSON never
selects manuscript inputs, and repeated fence bytes retain distinct occurrences.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_reference_git import remaining
from infrastructure.project.public_scope import PUBLIC_PROJECT_NAMES
from infrastructure.rendering._combined_exports import combined_source_files
from infrastructure.rendering._pdf_mermaid import _MERMAID_BLOCK_RE
from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
from infrastructure.reporting.native_source_external_admission import NativeSourceContext
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader
from infrastructure.validation.output.render_formats import render_config_manuscript_dir
from infrastructure.validation.publication.rendered_provenance import validate_current_rendered_provenance

SCHEMA = "template-native-current-source-mermaid-fence-census-v1"
MAX_MANUSCRIPT_BYTES = 64 * 1024 * 1024
MAX_SOURCE_FENCES = 100


class SourceMermaidInputRefusal(ValueError):
    """An admitted selected manuscript failed the original-byte invariant."""

    def __init__(
        self,
        scope: str,
        source_path: str,
        reason: Literal["original_size_limit", "byte_mismatch"],
    ) -> None:
        self.scope = scope
        self.source_path = source_path
        self.reason = reason
        super().__init__(f"Mermaid manuscript {reason} for {scope!a} at {source_path!a}")


def _require_original_manuscript(scope: str, relative: str, original: bytes, consumed: bytes) -> None:
    if len(original) > MAX_MANUSCRIPT_BYTES:
        raise SourceMermaidInputRefusal(scope, relative, "original_size_limit")
    if consumed != original:
        raise SourceMermaidInputRefusal(scope, relative, "byte_mismatch")


def _authored_source_relative(scope: str, relative: str) -> str | None:
    """Map a generated output/manuscript input to its authored source path."""
    prefix = f"projects/{scope}/output/manuscript/"
    if not relative.startswith(prefix):
        return None
    return f"projects/{scope}/manuscript/{relative[len(prefix) :]}"


def _selected_source_bytes(
    scope: str,
    relative: str,
    original: bytes,
    consumed: bytes,
    authored: tuple[bytes, bytes] | None,
) -> bytes:
    """Require the stable original identity and return the fence-scan bytes.

    A regenerated deliverable embeds run-derived values (for example a build
    timestamp) that legitimately differ from the delivered bytes; its stable
    identity is the authored manuscript it was hydrated from. The current
    snapshot remains the exact bytes scanned for fences.
    """
    if len(original) > MAX_MANUSCRIPT_BYTES or len(consumed) > MAX_MANUSCRIPT_BYTES:
        raise SourceMermaidInputRefusal(scope, relative, "original_size_limit")
    authored_relative = _authored_source_relative(scope, relative)
    if authored is not None and authored_relative is not None:
        _require_original_manuscript(scope, authored_relative, authored[0], authored[1])
        return consumed
    _require_original_manuscript(scope, relative, original, consumed)
    return original


@dataclass(frozen=True)
class SourceMermaidFence:
    """One exact lexical position in one genuine current document source."""

    scope: str
    source_path: str
    source_file_sha256: str
    document_input_ordinal: int
    source_file_fence_ordinal: int
    document_fence_ordinal: int
    opening_line: int
    raw_start_byte: int
    raw_end_byte: int
    raw_source: bytes
    source_prefix_sha256: str
    source_suffix_sha256: str

    @property
    def identity(self) -> str:
        # The occurrence is a source location; raw-equivalent fences are never
        # rebased onto one another or given one shared occurrence identity.
        return f"{self.source_path}:{self.opening_line}"

    def data(self) -> dict[str, Any]:
        return {
            "identity": self.identity,
            "scope": self.scope,
            "source_path": self.source_path,
            "source_file_sha256": self.source_file_sha256,
            "document_input_ordinal": self.document_input_ordinal,
            "source_file_fence_ordinal": self.source_file_fence_ordinal,
            "document_fence_ordinal": self.document_fence_ordinal,
            "opening_line": self.opening_line,
            "raw_start_byte": self.raw_start_byte,
            "raw_end_byte": self.raw_end_byte,
            "raw_source_sha256": hashlib.sha256(self.raw_source).hexdigest(),
            "raw_source_bytes": len(self.raw_source),
            "source_prefix_sha256": self.source_prefix_sha256,
            "source_suffix_sha256": self.source_suffix_sha256,
        }


@dataclass(frozen=True)
class SourceMermaidCensus:
    """Held original raw bytes and independently rebuilt complete source order."""

    source: NativeSourceContext
    occurrences: tuple[SourceMermaidFence, ...]
    document_inputs: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]

    def sources(self) -> tuple[tuple[str, bytes], ...]:
        return tuple((row.identity, row.raw_source) for row in self.occurrences)

    def data(self) -> dict[str, Any]:
        body = {
            "schema_version": SCHEMA,
            "source_commit": self.source.reference.commit,
            "source_identity": self.source.reference.source_identity,
            "document_inputs": [
                {"scope": scope, "ordered_inputs": [{"path": path, "sha256": digest} for path, digest in items]}
                for scope, items in self.document_inputs
            ],
            "occurrences": [row.data() for row in self.occurrences],
        }
        return {**body, "content_digest": canonical_digest(body)}


def collect_current_source_mermaid_fences(source: NativeSourceContext, *, deadline: float) -> SourceMermaidCensus:
    """The standalone all-project observer requires a nonempty global census."""
    if not isinstance(source, NativeSourceContext):
        raise ValueError("Mermaid fence census needs genuine independently admitted Source")
    remaining(deadline)
    root = source.bindings.current_root
    reader = SnapshotReader(root)
    source.verify_correspondence(source.reference, root, reader, deadline)
    census = _read_source_mermaid_fences(source, reader, None, deadline=deadline)
    source.verify_correspondence(source.reference, root, reader, deadline)
    return census


def collect_scope_source_mermaid_fences(
    source: NativeSourceContext, scope: str, *, deadline: float
) -> SourceMermaidCensus:
    """Observe every selected input of one public native run, including proven absence."""
    if not isinstance(scope, str) or scope not in PUBLIC_PROJECT_NAMES:
        raise ValueError("native Mermaid census requires one explicit public scope")
    if not isinstance(source, NativeSourceContext):
        raise ValueError("Mermaid fence census needs genuine independently admitted Source")
    root = source.bindings.current_root
    reader = SnapshotReader(root)
    # Only fixed Source discovery and reads occur under this guard. It opens
    # and closes the full Git, SDK, reference and selected snapshot checks.
    with source._correspondence_guard(source.reference, root, reader, deadline):
        census = _read_source_mermaid_fences(source, reader, scope, deadline=deadline)
    remaining(deadline)
    return census


def _ordered_manuscripts(root: Path, scope: str) -> tuple[Path, ...]:
    if not validate_current_rendered_provenance(root, scope).valid:
        raise ValueError("Mermaid source census requires current consumed hydration provenance: " + scope)
    manuscript = render_config_manuscript_dir(root / "projects" / scope)
    paths = tuple(combined_source_files(discover_manuscript_files(manuscript)))
    if not paths or len(set(paths)) != len(paths):
        raise ValueError("Mermaid document source ordering is empty or repeated: " + scope)
    return paths


def _append_input_fences(
    occurrences: list[SourceMermaidFence],
    scope: str,
    snapshot: ArtifactSnapshot,
    input_ordinal: int,
    document_start: int,
    *,
    deadline: float,
) -> None:
    content_bytes = snapshot.content
    content = content_bytes.decode("utf-8")
    for file_ordinal, match in enumerate(_MERMAID_BLOCK_RE.finditer(content)):
        remaining(deadline)
        start = len(content[: match.start("source")].encode("utf-8"))
        end = len(content[: match.end("source")].encode("utf-8"))
        raw = match.group("source").encode("utf-8")
        if content_bytes[start:end] != raw or not raw or len(raw) > 1024 * 1024:
            raise ValueError("Mermaid exact lexical fence body differs/empty/unbounded")
        opening_line = content[: match.start()].count("\n") + 1
        occurrences.append(
            SourceMermaidFence(
                scope,
                snapshot.relative,
                snapshot.sha256,
                input_ordinal,
                file_ordinal,
                len(occurrences) - document_start,
                opening_line,
                start,
                end,
                raw,
                hashlib.sha256(content_bytes[:start]).hexdigest(),
                hashlib.sha256(content_bytes[end:]).hexdigest(),
            )
        )
        if len(occurrences) > MAX_SOURCE_FENCES:
            raise ValueError("complete Mermaid Source fence census exceeds existing observer bound")


def _read_source_mermaid_fences(
    source: NativeSourceContext, reader: SnapshotReader, selected_scope: str | None, *, deadline: float
) -> SourceMermaidCensus:
    root = reader.root
    occurrences: list[SourceMermaidFence] = []
    documents = []
    scopes = sorted(PUBLIC_PROJECT_NAMES) if selected_scope is None else (selected_scope,)
    for scope in scopes:
        remaining(deadline)
        paths = _ordered_manuscripts(root, scope)
        inputs = []
        document_start = len(occurrences)
        for input_ordinal, path in enumerate(paths):
            remaining(deadline)
            relative = path.relative_to(root).as_posix()
            original = source.reference.read(relative)
            snapshot = reader.read(relative)
            authored_relative = _authored_source_relative(scope, relative)
            authored = None
            if authored_relative is not None and (root / authored_relative).is_file():
                authored_snapshot = reader.read(authored_relative)
                if source.reference.root / authored_relative in source.reference.reader.snapshots:
                    authored = (source.reference.read(authored_relative), authored_snapshot.content)
            _selected_source_bytes(scope, relative, original, snapshot.content, authored)
            inputs.append((relative, snapshot.sha256))
            _append_input_fences(occurrences, scope, snapshot, input_ordinal, document_start, deadline=deadline)
        documents.append((scope, tuple(inputs)))
    if (
        (selected_scope is None and not occurrences)
        or len({row.identity for row in occurrences}) != len(occurrences)
        or not reader.unchanged()
    ):
        raise ValueError("Mermaid original Source census is absent/duplicate/changed")
    return SourceMermaidCensus(source, tuple(occurrences), tuple(documents))


def require_exact_mermaid_census(retained: object, observed: dict[str, Any]) -> None:
    """Check both the full freshly observed DATA and its JSON types (notably bool vs int)."""
    if retained != observed or canonical_digest(retained) != canonical_digest(observed):
        raise ValueError("retained Mermaid census differs from its own complete observed Source")


def _require_ordered_hydration_inputs(
    scope: str, inputs: tuple[tuple[str, str], ...], hydration: dict[str, Any]
) -> None:
    rows = hydration["ordered_inputs"]
    if (
        not inputs
        or hydration["scope"] != scope
        or any(type(row["ordinal"]) is not int or row["ordinal"] != index for index, row in enumerate(rows, 1))
        or tuple((row["consumed"]["path"], row["consumed"]["sha256"]) for row in rows) != inputs
    ):
        raise ValueError("Mermaid inputs differ from this run's exact ordered hydration bodies")


def require_scope_mermaid_census_match(
    original_source: NativeSourceContext,
    original_reader: SnapshotReader,
    current: SourceMermaidCensus,
    raw: dict[str, Any],
    comparison: dict[str, Any],
    current_artifacts: dict[str, Any],
    *,
    deadline: float,
) -> SourceMermaidCensus:
    """Compare the independently checked Office Original and recompiled Current.

    The Office reader has already rebuilt the held Original in its own root.
    On exact equality no additional Source walk is needed. Only Code supports
    contextual projection, which itself requires a diagram-free manuscript.
    Keep both runs' actual bytes and digests in their own requirements.
    """
    remaining(deadline)
    scope = raw["scope"]
    if (
        scope not in PUBLIC_PROJECT_NAMES
        or len(current.document_inputs) != 1
        or current.document_inputs[0][0] != scope
        or not current.document_inputs[0][1]
        or any(row.scope != scope for row in current.occurrences)
        or current.source.reference.commit != original_source.reference.commit
        or current.source.reference.source_identity != original_source.reference.source_identity
        or current.source.bindings.current_root_identity == original_source.bindings.current_root_identity
    ):
        raise ValueError("Mermaid comparison lost its independent roots or exact public Source scope")
    held = raw["office_mermaid_census"]
    if scope != "templates/template_code_project" or held == current.data():
        require_exact_mermaid_census(held, current.data())
        return current

    from infrastructure.reporting.native_analysis_semantic_compare import require_native_analysis_equivalence
    from infrastructure.reporting.native_code_contextual_compare import code_contextual_semantics
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    original = collect_scope_source_mermaid_fences(original_source, scope, deadline=deadline)
    require_exact_mermaid_census(held, original.data())
    current_reader = SnapshotReader(current.source.bindings.current_root)
    graph = _file(comparison["current_graph"], current_reader).json_object()
    hydration = _file(comparison["current_hydration"], current_reader).json_object()
    joins = comparison.get("code_consumed_value_join")
    if (
        original.occurrences
        or current.occurrences
        or not isinstance(joins, dict)
        or set(joins) != {"original", "current"}
        or comparison["scope"] != scope
        or comparison["current_run_id"] != current_artifacts["current_run_id"]
        or any(
            item["pipeline_run_id"] != current_artifacts["current_pipeline_run_id"]
            or item["plan_digest"] != current_artifacts["current_plan_digest"]
            for item in (graph, hydration)
        )
    ):
        raise ValueError("Code Mermaid comparison needs its own diagram-free authenticated runs")
    # Bind every unprojected path and hash before comparing the two complete
    # projections. The fixed Code predicate rereads the actual bodies and
    # authenticates each metadata observation against its registered writer.
    _require_ordered_hydration_inputs(scope, original.document_inputs[0][1], raw["hydration_reconstruction"])
    _require_ordered_hydration_inputs(scope, current.document_inputs[0][1], hydration)
    before = code_contextual_semantics(
        original_source,
        original_reader,
        raw["analysis_data_graph"],
        raw["hydration_reconstruction"],
        joins["original"],
        deadline=deadline,
    )
    after = code_contextual_semantics(
        current.source, current_reader, graph, hydration, joins["current"], deadline=deadline
    )
    for original_graph, current_graph in zip(before, after, strict=True):
        require_native_analysis_equivalence(original_graph, current_graph)
    return original
