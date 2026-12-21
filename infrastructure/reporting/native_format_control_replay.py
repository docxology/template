"""Independent source-owned control replay retaining original supervised exits."""

from __future__ import annotations

import copy
import json
import math
import stat
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from defusedxml.ElementTree import fromstring

from infrastructure.reporting.native_format_acceptance_checks import parse_native_bytes
from infrastructure.reporting.native_format_portable_custody import producer_path
from infrastructure.reporting.release_readiness_snapshot import ArtifactSnapshot, SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_format_acceptance_evidence import _ToolRequest

_CheckMember = Callable[[dict[str, Any], dict[str, Any]], None]

SCHEMA = "template-native-observer-controls-v2"


def _keys(raw: object, keys: set[str]) -> dict[str, Any]:
    if not isinstance(raw, dict) or set(raw) != keys:
        raise ValueError("unknown, missing or malformed native control fields")
    return raw


@contextmanager
def _current_fixture(reader: SnapshotReader, deadline: float) -> Iterator[tuple[Path, Path, str]]:
    """Keep fresh tools in the current reader's admitted root, run and clock."""
    from infrastructure.reporting.native_tool_producer import current_native_producer_operation

    owner = current_native_producer_operation()
    if (
        owner is None
        or reader.native_operation is None
        or owner.source is not reader.native_operation.source
        or owner.run_id != owner.source.bindings.run_id
        or owner.deadline != deadline
    ):
        raise ValueError("native control reconstruction requires the current reader's live Source owner")
    root = owner.source.bindings.current_root
    with tempfile.TemporaryDirectory(prefix="native-control-replay-", dir=root / "output/readiness") as private:
        yield root, Path(private), owner.run_id


def _check_fixture(
    item: dict[str, Any],
    raw: dict[str, Any],
    specification: dict[str, Any],
    kind: str,
    name: str,
    code: str | None,
    reader: SnapshotReader,
    custody: dict[str, str],
) -> None:
    """Match the signed child to this source-defined fixture and original engine."""
    schema_kind = "office" if kind in {"docx", "pptx"} else kind
    expected = 0 if code is None else 1
    if (
        specification["kind"] != kind
        or specification["name"] != name
        or specification["expected_exit"] != expected
        or type(item["original_exit_code"]) is not int
        or item["original_exit_code"] != expected
        or raw.get("schema_version") != f"template-native-{schema_kind}-valid-control-v1"
        or raw.get("name") != name
        or raw.get("expected_code") != code
        or (schema_kind == "office" and raw.get("kind") != kind)
    ):
        raise ValueError("native control source contract identity or original outcome differs")
    arguments: list[str] = []
    if kind == "docx":
        from infrastructure.reporting.native_format_acceptance_evidence import _file

        binding = _file(raw.get("producer_artifact"), reader)
        if binding.path != reader.root / specification["directory"] / "docx-control-producer.json":
            raise ValueError("DOCX control producer belongs to another original child")
    if kind == "epub":
        conversion = raw["conversion"]
        engine = conversion["engine"]
        private = Path(conversion["consumed_jar"]["path"]).parent
        arguments = [
            "--epubcheck-jar",
            engine["jar"],
            "--java-executable",
            engine["java"],
            "--frozen-engine",
            str(producer_path(custody, reader.root, reader.root / private)),
        ]
    if specification["epub_arguments"] != arguments:
        raise ValueError("native control original engine arguments differ from the signed child")


def _outcome(raw: dict[str, Any], observations: list[dict[str, Any]], code: str | None) -> None:
    expected = 0 if code is None else 1
    if type(raw.get("oracle_exit_code")) is not int or raw["oracle_exit_code"] != expected:
        raise ValueError("control oracle result identity changed")
    findings = {finding["code"] for observation in observations for finding in observation["findings"]}
    if any(observation["blockers"] for observation in observations):
        raise ValueError("unsupported control cannot substitute for an actual negative result")
    if code is None:
        if findings or any(observation["status"] != "pass" for observation in observations):
            raise ValueError("source-owned baseline did not pass")
    elif code not in findings or not any(observation["status"] == "fail" for observation in observations):
        raise ValueError("actual mutant omitted its source-defined diagnostic")


def _projection_pixels(
    pdf: bytes,
    pixels: tuple[bytes, ...],
    pages: tuple[Any, ...],
    recorded: dict[str, Any],
    reader: SnapshotReader,
    leaf: Path,
    *,
    run_id: str,
    custody: dict[str, str],
    deadline: float,
    env: dict[str, str],
) -> dict[str, Any]:
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_projection_checks import inspect_projection
    from infrastructure.reporting.native_qr_runtime import replay_projection_qr_runtime

    if not isinstance(recorded.get("pages"), list) or len(recorded["pages"]) != len(pixels):
        raise ValueError("projected control omitted its complete native pages")
    for ordinal, page in enumerate(recorded["pages"], 1):
        if "qr" in page:
            qr = _keys(
                page["qr"],
                {
                    "raster_sha256",
                    "target",
                    "decoded",
                    "tool_artifact",
                    "runtime_artifact",
                    "original_exit_code",
                    "findings",
                    "status",
                },
            )
            runtime_file = _file(qr["runtime_artifact"], reader)
            decoded_file = _file(qr["tool_artifact"], reader)
            if (
                runtime_file.path != leaf / f"qr-runtime-{ordinal}.json"
                or decoded_file.path != leaf / f"qr-decode-{ordinal}.json"
            ):
                raise ValueError("QR control runtime belongs to another original attempt/page")
            consumed = reader.read((leaf / f"qr-page-{ordinal}.png").relative_to(reader.root).as_posix())
            if consumed.content != pixels[ordinal - 1] or qr["raster_sha256"] != consumed.sha256:
                raise ValueError("original QR decoder consumed different native raster bytes")
            replay_projection_qr_runtime(
                page["qr"],
                read_artifact=lambda binding: _file(binding, reader).content,
                producer_path=lambda relative: str(producer_path(custody, reader.root, reader.root / relative)),
                run_id=run_id,
            )
    with _current_fixture(reader, deadline) as (root, directory, current_run_id):
        independent = inspect_projection(
            pdf, pixels, pages, deadline=deadline, native_context=(root, directory, env, current_run_id)
        )
    left, right = copy.deepcopy(recorded), copy.deepcopy(independent)
    for observation in (left, right):
        for page in observation["pages"]:
            if "qr" in page:
                page["qr"].pop("tool_artifact", None)
                page["qr"].pop("runtime_artifact", None)
    if left != right:
        raise ValueError("independent projected control geometry/decoded pixels differ")
    # The independent QR scratch has been retired. Only the verified Original
    # contains durable links to its authenticated decoder and runtime.
    return copy.deepcopy(recorded)


def _validate_control_candidate_run_diagnostic(raw: dict[str, Any], run_id: str) -> None:
    """Check candidate DATA only, after the caller's unchanged custody gate."""
    if raw["run_id"] != run_id or raw["diagnostic"] != "":
        raise ValueError("native control tool run or custody diagnostic changed")


def _shared_fixture_members(
    raw: object, reader: SnapshotReader, run_id: str, frozen_epub_engine: str | None
) -> tuple[object, ...]:
    """Read only the named shared members of the signed conversion.

    The identity of each returned field is used only to exclude that field
    from the generic leaf walk. Conversion replay still independently checks
    the entire engine, runtime, package inventory and native commands.
    """
    from infrastructure.project.native_linux_calibre_custody import SCHEMA as CALIBRE
    from infrastructure.project.native_reader_runtime_custody import SCHEMA as APP
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    if not isinstance(raw, dict):
        return ()
    original = raw.get("schema_version")
    shared: list[object] = []
    if original == "template-native-epub-valid-control-v1":
        conversion = raw["conversion"]
        runtime_schemas = {CALIBRE} if conversion["schema_version"] == "template-native-epub-reader-v3" else {APP}
        engine = conversion["engine"]
        rows = [row for row in engine["files"] if row["category"] == "epubcheck-bundle"]
        if not rows or not frozen_epub_engine:
            raise ValueError("EPUB fixture lacks the original frozen bundle")
        base = Path(frozen_epub_engine)
        bindings = [{"path": (base / row["path"]).as_posix(), "sha256": row["sha256"]} for row in rows]
        main = conversion["consumed_jar"]
        if (
            conversion["consumed_jars"] != bindings
            or main not in bindings
            or main["path"] != (base / Path(engine["jar"]).name).as_posix()
        ):
            raise ValueError("EPUB fixture differs from the exact shared bundle roster")
        for row, binding in zip(rows, bindings, strict=True):
            snapshot = _file(binding, reader)
            if not snapshot.path.is_relative_to(reader.root / base) or len(snapshot.content) != row["bytes"]:
                raise ValueError("EPUB fixture escaped or changed its shared bundle")
        shared.extend((main, conversion["consumed_jars"]))
    elif original == "template-native-office-valid-control-v1" and "layout" in raw:
        conversion = raw["layout"]["conversion"]
        runtime_schemas = {APP, "template-native-linux-office-runtime-v1"}
    else:
        return ()
    for key in ("reader_runtime_before", "reader_runtime_after"):
        binding = conversion[key]
        snapshot = _file(binding, reader)
        manifest = snapshot.json_object()
        expected = reader.root / "output/readiness/native-reader-runtimes" / run_id / f"{manifest.get('digest')}.json"
        if snapshot.path != expected or manifest.get("schema_version") not in runtime_schemas:
            raise ValueError("native fixture shared runtime belongs to another platform, format or run")
        shared.append(binding)
    return tuple(shared)


def _closure(
    raw: object, reader: SnapshotReader, directory: Path, run_id: str, *, frozen_epub_engine: str | None = None
) -> _CheckMember:
    """Admit every retained binding and verify the child's tool roster together."""
    from infrastructure.reporting.native_format_acceptance_contracts import (
        TOOL_SCHEMA,
        TOOL_FIELDS,
        CITATION_TOOL_FIELDS,
        HTML_TOOL_FIELDS,
    )
    from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool_data
    from infrastructure.reporting.native_tool_replay import validate_original_native_tools

    seen: set[str] = set()
    tools: list[tuple[dict[str, str], dict[str, Any]]] = []
    strict = {
        "template-native-qr-core-v2": set(
            "schema_version ordinal executable executable_sha256 core_path "
            "linked_core_path core_sha256 core_bytes core_observation_before core_observation_after "
            "version_artifact loader_artifact".split()
        ),
        "template-native-epubcheck-engine-v1": {"schema_version", "java", "jar", "files"},
        "template-native-epub-reader-v2": set(
            "schema_version input pdf observation engine consumed_jar "
            "consumed_jars tool_artifacts reader_environment_artifact "
            "reader_runtime_before reader_runtime_after status blockers".split()
        ),
        "template-native-epub-reader-v3": set(
            "schema_version input pdf observation engine consumed_jar "
            "consumed_jars tool_artifacts reader_environment_artifact "
            "reader_runtime_before reader_runtime_after status blockers linux_calibre_selection".split()
        ),
    }

    shared_members = _shared_fixture_members(raw, reader, run_id, frozen_epub_engine)

    def visit(value: object, binding: dict[str, str] | None = None) -> None:
        if any(value is field for field in shared_members):
            return
        if isinstance(value, list):
            for item in value:
                visit(item)
            return
        if not isinstance(value, dict):
            return
        schema = value.get("schema_version")
        if isinstance(schema, str) and schema in strict:
            _keys(value, strict[schema])
        if schema == "template-native-epubcheck-engine-v1":
            for row in value["files"]:
                _keys(row, {"category", "path", "sha256", "bytes"})
        if schema == TOOL_SCHEMA:
            if frozenset(value) not in {TOOL_FIELDS, CITATION_TOOL_FIELDS, HTML_TOOL_FIELDS} or binding is None:
                raise ValueError("native control tool lacks its exact shared original receipt fields/binding")
            tools.append(
                _tool_data(
                    binding,
                    reader,
                    run_id,
                    value["tool"],
                    value["purpose"],
                    value["command"][1:],
                    value["original_exit_code"],
                )
            )
            return
        if set(value) == {"path", "sha256"}:
            snapshot = _file(value, reader)
            if not snapshot.path.is_relative_to(directory):
                raise ValueError("native control binding escaped original confined control closure")
            if snapshot.relative not in seen and snapshot.path.suffix == ".json":
                seen.add(snapshot.relative)
                visit(snapshot.json_object(), value)
        else:
            for item in value.values():
                visit(item)

    owner = reader.native_control_operation
    operation = reader.native_operation
    visit(raw)
    events = tuple(tools)
    if events:
        validate_original_native_tools(events, reader, run_id=run_id)
        for _, tool in events:
            _validate_control_candidate_run_diagnostic(tool, run_id)
    if reader.native_control_operation is not owner:
        raise ValueError("native control child owner changed while verifying nested tools")

    # Use value copies. Reconstructed argv and freshly parsed tool records must
    # match an exact pair in this one sealed child, including JSON scalar types.
    roster = frozenset(json.dumps(event, sort_keys=True, allow_nan=False) for event in events)

    def authenticate(binding: dict[str, Any], tool: dict[str, Any]) -> None:
        # The EPUB reader reconstructs each argv separately. Bind those reads
        # back to this same authenticated child without reopening each launch.
        if (
            owner is None
            or reader.native_control_operation is not owner
            or reader.native_operation is not operation
            or reader.native_producer_operation is not None
            or json.dumps((binding, tool), sort_keys=True, allow_nan=False) not in roster
        ):
            raise ValueError("native control tool differs from the authenticated child roster")

    return authenticate


def _fixture_tools(
    reader: SnapshotReader,
    run_id: str,
    check_member: _CheckMember,
    *requests: _ToolRequest,
) -> tuple[dict[str, Any], ...]:
    """Reconstruct required argv and match each result to the authenticated child."""
    from infrastructure.reporting.native_format_acceptance_evidence import _tool_data

    if len(requests) not in (1, 2):
        raise ValueError("a native fixture requires one producer or an exact tool pair")
    checked = []
    for binding, name, purpose, arguments in requests:
        selected, tool = _tool_data(binding, reader, run_id, name, purpose, arguments, 0)
        check_member(selected, tool)
        checked.append(tool)
    return tuple(checked)


def _fixture_raster(
    raster: dict[str, Any],
    snapshot: ArtifactSnapshot,
    leaf: Path,
    reader: SnapshotReader,
    run_id: str,
    versions: dict[str, dict[str, Any]],
    custody: dict[str, str],
    check_member: _CheckMember,
) -> None:
    from infrastructure.reporting.native_format_acceptance_evidence import _check_raster_pages, _raster_requests

    requests = _raster_requests({"raster": raster}, snapshot, 0, leaf, reader, custody)
    checked = _fixture_tools(reader, run_id, check_member, *requests)
    _check_raster_pages(raster, snapshot, 0, leaf, reader, versions, checked)


def _pixels(raster: dict[str, Any], reader: SnapshotReader) -> tuple[bytes, ...]:
    from infrastructure.reporting.native_format_acceptance_evidence import _file

    _keys(raster, {"dpi", "input_artifact", "rasters", "tool_artifacts"})
    for row in raster["rasters"]:
        _keys(row, {"path", "sha256", "width_px", "height_px", "variance"})
    return tuple(_file({"path": row["path"], "sha256": row["sha256"]}, reader).content for row in raster["rasters"])


def _office_members(content: bytes) -> dict[str, bytes]:
    """Exact uncompressed member bytes; ZIP envelope time/compression are transport."""
    with zipfile.ZipFile(BytesIO(content)) as archive:
        names = archive.namelist()
        for item in archive.infolist():
            path = PurePosixPath(item.filename)
            if (
                not item.filename
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in item.filename
                or "\0" in item.filename
                or str(path) != item.filename.rstrip("/")
                or stat.S_ISLNK(item.external_attr >> 16)
            ):
                raise ValueError("unsafe Office fixture member")
        if len(names) != len(set(names)) or sum(row.file_size for row in archive.infolist()) > 64 * 1024 * 1024:
            raise ValueError("ambiguous or oversized Office fixture")
        return {name: archive.read(name) for name in names}


def _office(
    kind: str,
    name: str,
    leaf: Path,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    run_id: str,
    custody: dict[str, str],
    versions: dict[str, dict[str, Any]],
    deadline: float,
    env: dict[str, str],
    check_member: _CheckMember,
) -> dict[str, Any]:
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_format_observer_source_replay import _check_office_runtime, _office_requests
    from infrastructure.reporting.native_format_pdf_oracles import inspect_pdf_content
    from infrastructure.reporting.native_office_observer import reconstruct_office_control_fixture

    fields = {"schema_version", "kind", "name", "expected_code", "parser", "layout", "oracle_exit_code"}
    _keys(raw, fields | ({"producer_artifact"} if kind == "docx" else set()))
    layout = _keys(raw["layout"], {"conversion", "raster", "observation", "status"})
    _keys(
        layout["conversion"],
        {
            "schema_version",
            "kind",
            "input",
            "pdf",
            "observation",
            "tool_artifacts",
            "reader_runtime_before",
            "reader_runtime_after",
            "status",
            "blockers",
        },
    )
    if layout["conversion"]["status"] != "blocked" or layout["conversion"]["blockers"] != [
        "complete source/layout and valid visual controls required"
    ]:
        raise ValueError("Office conversion-only result was improperly promoted")
    consumed = _file(layout["conversion"]["input"], reader)
    fixture = reader.read((leaf / f"fixture.{kind}").relative_to(reader.root).as_posix())
    if fixture.content != consumed.content or raw["parser"] != parse_native_bytes(kind, fixture.content):
        raise ValueError("Office control consumed another fixture or parser result")
    fixture_env = dict(env)
    if kind == "docx":
        # Pandoc's source-defined clock fields are reconstructed at the retained
        # original instant; every XML/media/relationship byte is still compared.
        core = fromstring(_office_members(fixture.content)["docProps/core.xml"])
        if core.tag != "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}coreProperties":
            raise ValueError("DOCX core clock namespace differs")
        for node in core:
            if node.tag in {"{http://purl.org/dc/terms/}created", "{http://purl.org/dc/terms/}modified"}:
                if node.attrib != {"{http://www.w3.org/2001/XMLSchema-instance}type": "dcterms:W3CDTF"}:
                    raise ValueError("DOCX source clock attributes differ")
        times = [
            node.text
            for node in core
            if node.tag in {"{http://purl.org/dc/terms/}created", "{http://purl.org/dc/terms/}modified"}
        ]
        if len(times) != 2 or times[0] != times[1] or not isinstance(times[0], str):
            raise ValueError("invalid original Pandoc clock metadata")
        instant = datetime.strptime(times[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if instant.strftime("%Y-%m-%dT%H:%M:%SZ") != times[0]:
            raise ValueError("DOCX source clock timestamp is not canonical UTC")
        fixture_env["SOURCE_DATE_EPOCH"] = str(int(instant.timestamp()))
    with _current_fixture(reader, deadline) as (root, directory, current_run_id):
        regenerated, contract, pages, producer = reconstruct_office_control_fixture(
            root, directory, kind, name, env=fixture_env, deadline=deadline, run_id=current_run_id
        )
        if _office_members(regenerated) != _office_members(fixture.content):
            raise ValueError("Office mutant package differs from exact source-owned fixture members")
        if kind == "docx":
            if producer is None:
                raise ValueError("reader did not actually reconstruct source DOCX")
            # Source text includes only the original producer overlay path.
            original_source = reader.read((leaf / "fixture.md").relative_to(reader.root).as_posix())
            source = (directory / "fixture.md").read_bytes()
            local_overlay = str(directory / "native-overlay.png").encode()
            original_overlay = str(producer_path(custody, reader.root, leaf / "native-overlay.png")).encode()
            if source.replace(local_overlay, original_overlay) != original_source.content:
                raise ValueError("DOCX fixture source differs from original source-defined input")
            if name == "opaque-overlay":
                retained = reader.read((leaf / "native-overlay.png").relative_to(reader.root).as_posix())
                if retained.content != (directory / "native-overlay.png").read_bytes():
                    raise ValueError("DOCX producer overlay input differs from source-owned exact pixels")
            _fixture_tools(
                reader,
                run_id,
                check_member,
                (
                    raw["producer_artifact"],
                    "pandoc",
                    "docx-control-producer",
                    [
                        str(producer_path(custody, reader.root, original_source.path)),
                        "--standalone",
                        "-o",
                        str(producer_path(custody, reader.root, fixture.path)),
                    ],
                ),
            )
    pdf, requests = _office_requests(reader.root, leaf, fixture, layout["conversion"], reader, custody)
    checked = _fixture_tools(reader, run_id, check_member, *requests)
    _check_office_runtime(layout["conversion"], reader, run_id, checked)
    _fixture_raster(layout["raster"], pdf, leaf, reader, run_id, versions, custody, check_member)
    pixels = _pixels(layout["raster"], reader)
    if kind == "docx":
        if contract is None or layout["observation"] != (
            fresh_observation := inspect_pdf_content(pdf.content, pixels, contract, deadline=deadline)
        ):
            raise ValueError("independent DOCX source/glyph/layout/pixel control differs")
    else:
        fresh_observation = _projection_pixels(
            pdf.content,
            pixels,
            pages,
            layout["observation"],
            reader,
            leaf,
            run_id=run_id,
            custody=custody,
            deadline=deadline,
            env=env,
        )
    if layout["status"] != layout["observation"]["status"]:
        raise ValueError("Office control layout summary differs")
    return fresh_observation


def validate_format_controls(
    rawcontrols: dict[str, Any],
    formats: tuple[str, ...],
    reader: SnapshotReader,
    directory: Path,
    *,
    run_id: str,
    scope: str | None = None,
    custody: dict[str, str],
    runtime: dict[str, Any],
    versions: dict[str, dict[str, Any]],
    deadline: float,
    env: dict[str, str],
    original_deadline: float,
    frozen_epub_engine: str | None = None,
) -> dict[str, Any]:
    """Replay complete ordered source suites, independently from original process exits."""
    from infrastructure.reporting.native_format_acceptance_evidence import _file
    from infrastructure.reporting.native_epub_observer import (
        EPUB_CONTROL_CODES,
        epub_control_bytes,
        inspect_epub_spine,
        inspect_epub_reader_layout,
    )
    from infrastructure.reporting.native_epub_replay import replay_epub_conversion
    from infrastructure.reporting.native_fixture_control import replay_fixture
    from infrastructure.reporting.native_office_observer import OFFICE_CONTROL_CODES, PPTX_CONTROL_CODES
    from infrastructure.reporting.native_projection_checks import PROJECTION_CONTROL_CODES, projection_control_fixture

    if type(original_deadline) not in {int, float} or not math.isfinite(original_deadline) or original_deadline <= 0:
        raise ValueError("original native control deadline lacks admitted specification custody")
    if (
        not formats
        or len(set(formats)) != len(formats)
        or set(formats) - {"pdf", "html", "docx", "epub", "pptx", "slides"}
    ):
        raise ValueError("unknown or duplicate native format selection")
    selected = {"schema_version"}
    if "html" in formats:
        selected.update({"html", "html_semantic"})
    for kind in ("docx", "epub"):
        if kind in formats:
            selected.add(kind)
    if "slides" in formats or "pptx" in formats:
        selected.update({"projection", "pptx"})
    if "slides" in formats:
        selected.add("slide_source")
    _keys(rawcontrols, selected)
    if rawcontrols["schema_version"] != SCHEMA or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise ValueError("invalid or exhausted native control replay contract")
    # HTML control replay is independently owned and invoked by the enclosing
    # reader; this module owns Office, EPUB and projected native controls.
    results: dict[str, Any] = {}
    if "slide_source" in selected:
        if scope is None:
            raise ValueError("slide control replay requires the exact enclosing public Source scope")
        from infrastructure.reporting.native_slide_control_adapter import replay_slide_source_controls

        results["manuscript_slides"] = replay_slide_source_controls(
            rawcontrols["slide_source"],
            reader,
            directory,
            scope=scope,
            run_id=run_id,
            custody=custody,
            runtime=runtime,
            versions=versions,
            original_deadline=original_deadline,
            deadline=deadline,
            env=env,
        )
    suites = {
        "docx": OFFICE_CONTROL_CODES,
        "epub": EPUB_CONTROL_CODES,
        "projection": PROJECTION_CONTROL_CODES,
        "pptx": PPTX_CONTROL_CODES,
    }
    for kind, codes in suites.items():
        if kind not in selected:
            continue
        records = rawcontrols[kind]
        if (
            not isinstance(records, list)
            or any(not isinstance(row, dict) for row in records)
            or [row.get("name") for row in records] != list(codes)
        ):
            raise ValueError("incomplete, duplicated, unknown or reordered native control suite")
        if scope is None:
            raise ValueError("native control replay requires the exact enclosing public Source scope")
        frozen = None
        if kind == "epub":
            from infrastructure.reporting.native_format_acceptance_contracts import shared_epub_engine_label

            frozen = shared_epub_engine_label(directory.relative_to(reader.root), scope, frozen_epub_engine)
        checked: list[dict[str, Any]] = []
        for ordinal, (item, (name, code)) in enumerate(zip(records, codes.items(), strict=True)):
            _keys(
                item,
                {
                    "name",
                    "artifact",
                    "process_artifact",
                    "specification_artifact",
                    "closure_artifact",
                    "original_exit_code",
                },
            )
            leaf = directory / f"{kind}-control-{ordinal}"
            with replay_fixture(
                item,
                reader,
                directory,
                scope,
                kind,
                ordinal,
                run_id=run_id,
                deadline=deadline,
                original_deadline=original_deadline,
            ) as (child, raw, specification):
                _check_fixture(item, raw, specification, kind, name, code, child, custody)
                authenticate_tool = _closure(raw, child, leaf, run_id, frozen_epub_engine=frozen)
                if kind in {"docx", "pptx"}:
                    fresh_observation = _office(
                        kind,
                        name,
                        leaf,
                        raw,
                        child,
                        run_id=run_id,
                        custody=custody,
                        versions=versions,
                        deadline=deadline,
                        env=env,
                        check_member=authenticate_tool,
                    )
                    _outcome(raw, [raw["layout"]["observation"]], code)
                elif kind == "projection":
                    _keys(
                        raw,
                        {
                            "schema_version",
                            "name",
                            "expected_code",
                            "input",
                            "parser",
                            "raster",
                            "observation",
                            "oracle_exit_code",
                        },
                    )
                    source = _file(raw["input"], child)
                    fixture, pages = projection_control_fixture(name)
                    if (
                        source.path != leaf / "control.pdf"
                        or source.content != fixture
                        or raw["parser"] != parse_native_bytes("pdf", fixture)
                    ):
                        raise ValueError("projection mutant differs from exact source fixture/parser")
                    _fixture_raster(raw["raster"], source, leaf, child, run_id, versions, custody, authenticate_tool)
                    pixels = _pixels(raw["raster"], child)
                    fresh_observation = _projection_pixels(
                        fixture,
                        pixels,
                        pages,
                        raw["observation"],
                        child,
                        leaf,
                        run_id=run_id,
                        custody=custody,
                        deadline=deadline,
                        env=env,
                    )
                    _outcome(raw, [raw["observation"]], code)
                else:
                    _keys(
                        raw,
                        {
                            "schema_version",
                            "name",
                            "expected_code",
                            "conversion",
                            "raster",
                            "spine",
                            "layout",
                            "oracle_exit_code",
                        },
                    )
                    fixture, chapters = epub_control_bytes(name)
                    conversion = raw["conversion"]
                    if conversion["status"] != "blocked" or conversion["blockers"] != [
                        "complete spine/source/layout and valid reader visual controls required"
                    ]:
                        raise ValueError("EPUB conversion-only result was improperly promoted")
                    source = _file(conversion["input"], child)
                    if source.path != leaf / "input.epub" or source.content != fixture:
                        raise ValueError("EPUB mutant differs from exact source fixture")
                    replay_epub_conversion(
                        conversion,
                        fixture,
                        read_artifact=lambda binding: _file(binding, child).content,
                        authenticate_tool=authenticate_tool,
                        producer_path=lambda relative: str(producer_path(custody, child.root, child.root / relative)),
                        run_id=run_id,
                    )
                    pdf = _file(conversion["pdf"], child)
                    _fixture_raster(raw["raster"], pdf, leaf, child, run_id, versions, custody, authenticate_tool)
                    pixels = _pixels(raw["raster"], child)
                    fresh_spine = inspect_epub_spine(fixture, chapters)
                    fresh_layout = inspect_epub_reader_layout(pdf.content, pixels, chapters, deadline=deadline)
                    if raw["spine"] != fresh_spine or raw["layout"] != fresh_layout:
                        raise ValueError("independent EPUB ordered spine/layout/pixel control differs")
                    _outcome(raw, [raw["spine"], raw["layout"]], code)
                    fresh_observation = {"spine": fresh_spine, "layout": fresh_layout}
            checked.append(
                {
                    "name": name,
                    "original_exit_code": item["original_exit_code"],
                    "reconstructed_exit_code": 0 if code is None else 1,
                    "intended_diagnostic": code,
                    "targets": [{"fixture": kind, "name": name}],
                    "artifact": item["artifact"],
                    "observation": fresh_observation,
                }
            )
        results[kind] = {"suite_id": kind, "scope": scope, "original_run_id": run_id, "outcomes": checked}
    if not reader.unchanged():
        raise ValueError("native control closure changed during independent replay")
    return results
