"""Producer and portable reader adapters for body plus separate config metadata."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from infrastructure.reporting.native_html_crossref import HTMLFilterReplay
    from infrastructure.reporting.native_html_parse_cohort import HTMLParsePage

from infrastructure.core.files.secure_write import atomic_write_bytes_confined
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.reporting.native_format_acceptance_checks import native_tool_record
from infrastructure.reporting.native_format_acceptance_contracts import NativeArtifact
from infrastructure.reporting.native_format_acceptance_evidence import _file, _tool, _tools
from infrastructure.reporting.native_format_content_contracts import NativeContentContract, SemanticContentContract
from infrastructure.reporting.native_format_current_pandoc import current_pandoc_reader
from infrastructure.reporting.native_format_html_source_metadata import (
    HTML_WITNESS_SCHEMA,
    METADATA_OBSERVATION_SCHEMA,
    METADATA_PURPOSE,
    binding,
    html_metadata_plan,
    metadata_contract,
    portable_metadata_document,
    remaining_seconds,
)
from infrastructure.reporting.native_format_observer_source_replay import replay_html_source
from infrastructure.reporting.native_format_portable_custody import producer_path
from infrastructure.reporting.native_format_semantic_source import (
    observe_html_source,
    semantic_source_plan,
    semantic_parser_options,
)
from infrastructure.reporting.native_html_metadata_ownership import bind_projected_metadata, retained_inputs
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader


def _body_transcript(body: dict[str, Any], reader: SnapshotReader) -> dict[str, Any]:
    """Read the argv. Authenticate both events together before using their results."""
    transcript = _file(body["tool"]["artifact"], reader).json_object()
    command = transcript.get("command")
    if not isinstance(command, list) or len(command) < 4 or any(not isinstance(item, str) for item in command):
        raise ValueError("HTML body parse omitted its actual native argv")
    return transcript


def _metadata_transcript(
    body: dict[str, Any],
    transcript: dict[str, Any],
    tool: dict[str, Any],
    args: list[str],
    reader: SnapshotReader,
    run_id: str,
) -> dict[str, Any]:
    observed, actual = _tools(
        reader,
        run_id,
        (body["tool"]["artifact"], "pandoc", "semantic-pandoc", transcript["command"][1:]),
        (tool["artifact"], "pandoc", METADATA_PURPOSE, args),
    )
    if observed != transcript or any(actual[key] != observed[key] for key in ("executable", "executable_sha256")):
        raise ValueError("body and metadata source parses used different actual Pandoc bytes")
    return actual


def _argv_record(
    custody: dict[str, Any], consumed: dict[str, str], body: dict[str, Any], args: list[str]
) -> dict[str, Any]:
    """Bind exact source-derived CLI strings separately from manuscript bytes."""
    return {
        "schema_version": "template-native-html-config-argv-v1",
        "source_config": custody["consumed_config"],
        "consumed_config": consumed,
        "body_source": body["source"],
        "arguments": args,
    }


def _producer_bibliographies(
    root: Path, directory: Path, body: dict[str, Any], reader: SnapshotReader
) -> tuple[tuple[str, bytes], ...]:
    return tuple(
        (str(snapshot.path), snapshot.content)
        for index in range(len(body["bibliographies"]))
        for snapshot in [reader.read((directory / f"semantic-bibliography-{index}.bib").relative_to(root).as_posix())]
    )


def observe_html_source_witness(
    root: Path,
    directory: Path,
    scope: str,
    artifact: NativeArtifact,
    reader: SnapshotReader,
    *,
    env: dict[str, str],
    deadline: float,
    run_id: str,
    page: HTMLParsePage | None = None,
) -> tuple[SemanticContentContract, dict[str, Any], dict[str, Any] | None]:
    """Execute separately bound body/metadata parses with fresh filter children."""
    remaining_seconds(deadline)
    plan = html_metadata_plan(root, scope, artifact, reader)
    contract, body = observe_html_source(
        root, directory, scope, artifact, reader, env=env, deadline=deadline, run_id=run_id, page=page
    )
    if plan is None:
        remaining_seconds(deadline)
        return contract, {"schema_version": HTML_WITNESS_SCHEMA, "body": body, "source_metadata": None}, None
    config, source, custody = plan
    shared = page.metadata if page is not None and page.shared else None
    parser_directory = page.directory if page is not None else directory
    copied_path = parser_directory / "semantic-config.yaml"
    if shared is None:
        atomic_write_bytes_confined(root, copied_path, config.content, mode=0o600)
    copied = reader.read(copied_path.relative_to(root).as_posix())
    if copied.content != config.content:
        raise ValueError("HTML shared parser received different YAML bytes")
    transcript = _body_transcript(body, reader)
    if shared is None:
        # Authenticate the actual command before executing the second parser.
        transcript = _tool(
            body["tool"]["artifact"], reader, run_id, "pandoc", "semantic-pandoc", transcript["command"][1:]
        )
    # The body already uses the canonical config metadata. Repeating those
    # options would duplicate accumulating fields such as author.
    args = list(transcript["command"][1:])
    crossref_filter = None
    if shared is not None:
        tool = shared["tool"]
        crossref_filter = shared["crossref_filter"]
        if "--filter" in args:
            from infrastructure.reporting.native_crossref_pair import parent_launcher_binding, parent_observation

            graph = parent_observation(crossref_filter, reader)
            args[args.index("--filter") + 1] = str(_file(parent_launcher_binding(graph), reader).path)
        elif crossref_filter is not None:
            raise ValueError("HTML unfiltered metadata received a Crossref child")
    elif "--filter" in args:
        from infrastructure.reporting.native_crossref_pandoc import source_crossref_pandoc
        from infrastructure.reporting.native_pdf_citation_runtime import CitationRuntime

        from infrastructure.reporting.native_crossref_pair import parent_observation

        body_filter = parent_observation(body["crossref_filter"], reader)
        body_spec = _file(body_filter["specification"], reader).json_object()
        args[args.index("--filter") + 1] = body_spec["crossref"]["path"]
        runtime = CitationRuntime(
            root, directory / "metadata-crossref-owner", env=env, deadline=deadline, run_id=run_id
        )
        inputs = [
            _file(body["source"], reader).path,
            copied.path,
            *(_file(row["consumed"], reader).path for row in body["filters"]),
        ]
        inputs.extend(directory / f"semantic-bibliography-{index}.bib" for index in range(len(body["bibliographies"])))
        observed, crossref_filter = source_crossref_pandoc(
            runtime, scope, args, METADATA_PURPOSE, output_format="json", input_paths=tuple(inputs)
        )
        args = observed["command"][1:]
        tool = {
            "artifact": runtime.tools[-1],
            "exit_code": observed["exit_code"],
            "original_exit_code": observed["original_exit_code"],
        }
    else:
        tool = native_tool_record(
            root, directory, "pandoc", args, env=env, deadline=deadline, run_id=run_id, purpose=METADATA_PURPOSE
        )
    argv_path = parser_directory / "semantic-config-metadata-argv.json"
    expected = _argv_record(custody, binding(copied), body, args)
    if shared is not None:
        argv = shared["argv"]
        retained = _file(argv, reader)
        if retained.path != argv_path or retained.json_object() != expected:
            raise ValueError("HTML section config or metadata argv differs from the manuscript")
    else:
        argv = write_json(root, argv_path, expected)
    actual = _metadata_transcript(body, transcript, tool, args, reader, run_id)
    ast_path = parser_directory / "semantic-config-metadata-ast.json"
    if shared is None:
        atomic_write_bytes_confined(root, ast_path, actual["stdout"].encode(), mode=0o600)
    ast = reader.read(ast_path.relative_to(root).as_posix())
    if ast.content != actual["stdout"].encode():
        raise ValueError("HTML metadata AST differs from actual manuscript parser stdout")
    body_ast = _file(body["ast"], reader)
    metadata = metadata_contract(
        source,
        ast.content,
        body_ast.content,
        _producer_bibliographies(root, parser_directory, body, reader),
        inputs=retained_inputs(reader, body, crossref_filter, transcript["command"]),
    )
    contract = bind_projected_metadata(contract, metadata)
    observation = {
        "schema_version": METADATA_OBSERVATION_SCHEMA,
        "config_custody": custody,
        "consumed_config": binding(copied),
        "argv": argv,
        "ast": binding(ast),
        "tool": tool,
        "contract": metadata,
        "crossref_filter": crossref_filter,
    }
    if not reader.unchanged():
        raise ValueError("HTML body/config/metadata artifacts changed during genuine observation")
    remaining_seconds(deadline)
    return contract, {"schema_version": HTML_WITNESS_SCHEMA, "body": body, "source_metadata": observation}, metadata


def replay_html_source_witness(
    root: Path,
    directory: Path,
    scope: str,
    artifact: NativeArtifact,
    raw: dict[str, Any],
    reader: SnapshotReader,
    *,
    replay: HTMLFilterReplay,
    run_id: str,
    custody: dict[str, str],
    deadline: float,
    env: dict[str, str],
    page: HTMLParsePage | None = None,
) -> tuple[NativeContentContract, dict[str, Any] | None]:
    """Rebuild current YAML/hydration and genuinely reparse reader-local metadata."""
    remaining_seconds(deadline)
    if raw.get("schema_version") != HTML_WITNESS_SCHEMA or set(raw) != {"schema_version", "body", "source_metadata"}:
        raise ValueError("HTML source witness omitted separate body and metadata custody")
    plan = html_metadata_plan(root, scope, artifact, reader)
    body = raw["body"]
    contract = replay_html_source(
        root,
        directory,
        scope,
        artifact,
        body,
        reader,
        replay=replay,
        page=page,
        run_id=run_id,
        custody=custody,
        deadline=deadline,
        env=env,
    )
    observation = raw["source_metadata"]
    if plan is None:
        if observation is not None:
            raise ValueError("section/domain HTML received metadata argv the source renderer never consumes")
        remaining_seconds(deadline)
        return contract, None
    config, source, expected_custody = plan
    parser_directory = page.directory if page is not None else directory
    shared = page.metadata if page is not None and page.shared else None
    if (
        not isinstance(observation, dict)
        or set(observation)
        != {"schema_version", "config_custody", "consumed_config", "argv", "ast", "tool", "contract", "crossref_filter"}
        or observation.get("schema_version") != METADATA_OBSERVATION_SCHEMA
    ):
        raise ValueError("combined HTML omitted genuine separate config metadata evidence")
    if shared is not None and {key: value for key, value in observation.items() if key != "contract"} != shared:
        raise ValueError("HTML section metadata is not the held original manuscript parse")
    if observation.get("config_custody") != expected_custody:
        raise ValueError("HTML metadata source config/current hydration differs from reader evidence")
    copied = _file(observation.get("consumed_config"), reader)
    ast = _file(observation.get("ast"), reader)
    if copied.path != parser_directory / "semantic-config.yaml" or copied.content != config.content:
        raise ValueError("HTML metadata CLI was derived from different consumed YAML bytes")
    if ast.path != parser_directory / "semantic-config-metadata-ast.json":
        raise ValueError("HTML metadata AST belongs to another artifact/attempt")
    transcript = _body_transcript(body, reader)
    args = list(transcript["command"][1:])
    has_filter = False
    if "--filter" in args:
        from infrastructure.reporting.native_crossref_pair import parent_observation, parent_launcher_binding

        if shared is None:
            replay.authenticate(METADATA_PURPOSE, observation)
        has_filter = True
        graph = parent_observation(observation["crossref_filter"], reader)
        wrapper = _file(parent_launcher_binding(graph), reader)
        args[args.index("--filter") + 1] = str(producer_path(custody, root, wrapper.path))
    elif observation["crossref_filter"] is not None:
        raise ValueError("HTML metadata without a filter cannot claim a crossref child")
    argv = _file(observation.get("argv"), reader)
    expected_argv = _argv_record(expected_custody, binding(copied), body, args)
    # The copied/body bindings are repository-relative; only actual command paths
    # carry the authenticated producer label after portable transport.
    if argv.path != parser_directory / "semantic-config-metadata-argv.json" or argv.json_object() != expected_argv:
        raise ValueError("HTML config source values and actual consumed CLI argv differ")
    actual = _metadata_transcript(body, transcript, observation["tool"], args, reader, run_id)
    if actual["stdout"].encode() != ast.content:
        raise ValueError("HTML metadata AST differs from genuine original Pandoc stdout")
    content, _, bibliographies = semantic_source_plan(root, scope, artifact, reader)
    from infrastructure.reporting.native_web_mermaid_comparison import WEB_BODY_SCHEMA

    if body["schema_version"] == WEB_BODY_SCHEMA:
        # The main body replay already authenticated this exact writer input.
        content = _file(body["source"], reader).content
    original_bibs = tuple(
        (str(producer_path(custody, root, parser_directory / f"semantic-bibliography-{index}.bib")), data)
        for index, (_, data) in enumerate(bibliographies)
    )
    body_ast = _file(body["ast"], reader)
    metadata = metadata_contract(
        source,
        ast.content,
        body_ast.content,
        original_bibs,
        inputs=retained_inputs(reader, body, observation["crossref_filter"], transcript["command"]),
    )
    if observation.get("contract") != metadata:
        raise ValueError("HTML metadata source contract was not derived from retained current-source native AST")
    if shared is None:
        with current_pandoc_reader(
            root,
            reader,
            env=env,
            deadline=deadline,
            purpose="html-metadata-ast",
            crossref="--filter" in transcript["command"],
        ) as current:
            local_source = current.runtime.freeze("source.md", content)
            local_args = [str(local_source), *semantic_parser_options(root, scope)]
            for index, entry in enumerate(body["filters"]):
                local_filter = current.runtime.freeze(f"filter-{index}.lua", _file(entry["consumed"], reader).content)
                local_args.extend(["--lua-filter", str(local_filter)])
            if (current.crossref is None) != (not has_filter):
                raise ValueError("HTML metadata changed Crossref selection across parser roles")
            if current.crossref is not None:
                local_args.extend(["--filter", current.crossref])
            local_bibs: list[tuple[str, bytes]] = []
            for index, (_, data) in enumerate(bibliographies):
                path = current.runtime.freeze(f"bibliography-{index}.bib", data)
                local_args.append(f"--bibliography={path}")
                local_bibs.append((str(path), data))
            if bibliographies:
                local_args.extend(["--citeproc", "--metadata=link-citations:true"])
            if current.crossref is not None:
                result, current_filter = current.source_crossref_tool(
                    local_args, "current-html-metadata-ast", scope=scope, output_format="json"
                )
                replay.compare(
                    METADATA_PURPOSE,
                    current,
                    current_filter,
                    result,
                    original_bibs=original_bibs,
                    current_bibs=tuple(local_bibs),
                )
            else:
                result = current.tool("pandoc", local_args, "current-html-metadata-ast")
            independent = portable_metadata_document(result["stdout"].encode(), tuple(local_bibs))
            retained = portable_metadata_document(ast.content, original_bibs)
            from infrastructure.core.pipeline.fingerprints import canonical_digest

            if canonical_digest(independent) != canonical_digest(retained):
                raise ValueError("independent full native source/metadata AST occurrences differ")
    if not reader.unchanged():
        raise ValueError("HTML reader config/body/hydration/native evidence changed during replay")
    remaining_seconds(deadline)
    return bind_projected_metadata(contract, metadata), metadata
