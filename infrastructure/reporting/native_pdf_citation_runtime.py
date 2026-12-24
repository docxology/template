"""Finite real citation tools and observed TeX dependency custody.

Discovery is diagnostic. Only the subsequent fresh compilation, with every
discovered immutable dependency observed before and after, supplies a reference.
Receipts preserve local observations; hashes do not authenticate remote origin.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TYPE_CHECKING

from infrastructure.core.files.secure_write import (
    atomic_write_bytes_confined,
    read_bytes_confined,
)
from infrastructure.core.pipeline.fingerprint_files import anchored_parent, digest_file
from infrastructure.core.pipeline.fingerprints import canonical_digest
from infrastructure.project.public_acceptance_evidence import write_json
from infrastructure.reporting.native_format_acceptance_checks import (
    NativeToolUnavailable,
)
from infrastructure.reporting.native_format_acceptance_contracts import (
    CITATION_TOOL_FIELDS,
    TOOL_SCHEMA,
    create_private_native_directory,
)
from infrastructure.reporting.native_citation_process_custody import (
    CitationOriginalInvocation,
    OriginalCitationToolObserver,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

if TYPE_CHECKING:
    from infrastructure.reporting.native_tool_process import NativeLiveToolProcess
    from typing import Callable
    from infrastructure.reporting.native_crossref_pair import SourceCrossrefPair
    from infrastructure.reporting.native_loader_observation import NativeLoaderObservation
    from infrastructure.reporting.native_tool_producer import NativeProducerOperation

DEPENDENCY_SCHEMA = "template-native-citation-dependency-observation-v1"
EXECUTABLE_SCHEMA = "template-native-executable-observation-v1"
NATIVE_OBSERVATION_CEILING_SECONDS = 600.0


def budget(deadline: float) -> float:
    """Use the caller's original clock and the shared native observation ceiling."""
    if type(deadline) not in {int, float} or not math.isfinite(deadline):
        raise ValueError("citation observation requires an original finite deadline")
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("citation observer exhausted its original finite deadline")
    return min(remaining, NATIVE_OBSERVATION_CEILING_SECONDS)


def file_observation(path: Path) -> dict[str, Any]:
    """Observe exact dependency versions through freshly confined no-follow paths."""
    selected = path.resolve(strict=True)
    with anchored_parent(selected) as parent:
        if parent is None:
            raise FileNotFoundError(selected)
        observed = os.stat(selected.name, dir_fd=parent, follow_symlinks=False)
        digest = digest_file(selected, parent, selected.name, observed, max_bytes=512 * 1024 * 1024)
        return {
            "path": str(selected),
            "name": selected.name,
            "sha256": digest,
            "bytes": observed.st_size,
        }


@dataclass(slots=True, repr=False)
class _CitationInputs:
    """One launch's physical input copies. These records grant no launch authority."""

    runtime: CitationRuntime
    paths: tuple[Path, ...]
    producer: NativeProducerOperation | None
    selected: str = field(init=False)
    executable: Path = field(init=False)
    before: dict[str, Any] = field(init=False)
    extra_before: list[dict[str, Any]] = field(init=False)
    consumed: list[dict[str, Any]] = field(init=False)

    def freeze(self, name: str, purpose: str, deadline: float) -> None:
        if hasattr(self, "selected"):
            raise ValueError("citation input observations cannot be reused across launches")
        runtime = self.runtime
        runtime._crossref_timing(purpose, "tool-executable-and-input-admission")
        selected = shutil.which(name, path=runtime.env.get("PATH"))
        if not selected:
            raise NativeToolUnavailable(f"{name} is not installed in the selected citation environment")
        self.selected = selected
        self.executable = Path(selected).resolve(strict=True)
        self.before = file_observation(self.executable)
        self.extra_before = [file_observation(path) for path in self.paths]
        self.consumed = []
        for index, (path, observation) in enumerate(zip(self.paths, self.extra_before, strict=True)):
            content = runtime.read(path)
            if hashlib.sha256(content).hexdigest() != observation["sha256"]:
                raise ValueError("citation generated input changed before original process admission")
            frozen = runtime.freeze(f"consumed-{purpose}-{index:02d}.input", content)
            self.consumed.append(
                {
                    "observation": observation,
                    "artifact": {
                        "path": frozen.relative_to(runtime.root).as_posix(),
                        "sha256": observation["sha256"],
                    },
                }
            )
        runtime._crossref_timing(purpose, "tool-native-launch")
        if time.monotonic() >= deadline:
            raise TimeoutError("citation tool Source admission exhausted its existing native ceiling")

    def prepare_loader(
        self,
        loader: NativeLoaderObservation,
        directory: Path,
        env: dict[str, str],
        name: str,
        purpose: str,
        deadline: float,
    ) -> None:
        """Bracket the fixed input copies and actual compiler with one fresh Source check."""
        from infrastructure.reporting.native_tool_producer import current_native_producer_operation

        runtime, owner, compiled = self.runtime, self.producer, loader.compiled
        if (
            type(runtime) is not CitationRuntime
            or type(self.paths) is not tuple
            or owner is None
            or current_native_producer_operation() is not owner
            or compiled.owner is not owner
            or directory != runtime.directory
            or env is not runtime.env
            or runtime.deadline != owner.deadline
            or deadline != loader.deadline
            or loader.purpose != purpose
        ):
            raise ValueError("citation loader lost its original Source owner, invocation or clock")
        reader = SnapshotReader(runtime.root)
        with owner._verification_guard(reader, run_id=runtime.run_id, deadline=deadline):
            compiled._verify_data(deadline=deadline)
            self.freeze(name, purpose, deadline)
            compiled._verify_data(deadline=deadline)
        if (
            loader.compiled is not compiled
            or compiled.owner is not owner
            or runtime.root != reader.root
            or runtime.run_id != owner.run_id
            or runtime.deadline != owner.deadline
            or runtime.directory != directory
            or env is not runtime.env
        ):
            raise ValueError("citation loader changed during input admission")


class CitationRuntime:
    """Private source inputs, real outcomes and immutable before/after records."""

    def __init__(
        self,
        root: Path,
        directory: Path,
        *,
        env: dict[str, str],
        deadline: float,
        run_id: str,
        on_original_tool: OriginalCitationToolObserver | None = None,
    ):
        budget(deadline)
        self.root = root.absolute()
        self.directory = directory.absolute()
        create_private_native_directory(self.root, self.directory)
        self.env, self.deadline, self.run_id = dict(env), deadline, run_id
        self.on_original_tool = on_original_tool
        self.inputs: dict[Path, dict[str, Any]] = {}
        self.tools: list[dict[str, Any]] = []

    def freeze(self, name: str, content: bytes) -> Path:
        if not name or Path(name).name != name or name in {".", ".."}:
            raise ValueError("citation private input name is invalid")
        path = self.directory / name
        if path.exists():
            raise ValueError("citation private inputs must be fresh")
        atomic_write_bytes_confined(self.root, path, content, mode=0o600)
        self.inputs[path] = file_observation(path)
        return path

    def unchanged(self) -> None:
        budget(self.deadline)
        if any(file_observation(path) != row for path, row in self.inputs.items()):
            raise ValueError("citation source/private input changed during original observation")

    def _crossref_timing(self, purpose: str, phase: str) -> None:
        """Retain a bounded timing marker for a fixed Crossref call site."""
        if purpose not in {"crossref-filter-version", "crossref-filter-json", "baseline-crossref-filter-json"}:
            return
        observed = time.monotonic()
        if observed >= self.deadline:
            return
        write_json(
            self.root,
            self.directory / f"{purpose}-timing-{phase}.json",
            {
                "schema_version": "template-crossref-timing-v1",
                "phase": phase,
                "observed_monotonic": observed,
                "original_deadline_monotonic": self.deadline,
            },
        )

    def tool(
        self,
        name: str,
        arguments: list[str],
        purpose: str,
        *,
        input_paths: tuple[Path, ...] = (),
        while_live: Callable[[NativeLiveToolProcess], None] | None = None,
        stdin_path: Path | None = None,
        loader: NativeLoaderObservation | None = None,
        cwd: Path | None = None,
        phase_deadline: float | None = None,
        _crossref_pair: SourceCrossrefPair | None = None,
        preserve_nominated_launcher: bool = False,
    ) -> dict[str, Any]:
        """Retain direct native OS custody and notify its actual Source owner."""
        from infrastructure.reporting.native_tool_process import run_native_tool_process
        from infrastructure.reporting.native_tool_producer import (
            current_native_producer_operation,
        )

        producer = current_native_producer_operation()
        observation_ceiling = NATIVE_OBSERVATION_CEILING_SECONDS
        if _crossref_pair is not None:
            from infrastructure.reporting.native_crossref_pair import SourceCrossrefPair

            if (
                type(_crossref_pair) is not SourceCrossrefPair
                or producer is None
                or _crossref_pair.owner is not producer
                or producer.run_id != self.run_id
                or producer.deadline != self.deadline
                or name != "pandoc"
                or phase_deadline != _crossref_pair.deadline
                or (purpose, loader)
                not in (
                    ("baseline-" + _crossref_pair.parent_loader.purpose, None),
                    (_crossref_pair.parent_loader.purpose, _crossref_pair.parent_loader),
                )
            ):
                raise ValueError("paired Pandoc clock requires the genuine Source qualification role")
            observation_ceiling = _crossref_pair.observation_ceiling_seconds
        operation_deadline = min(self.deadline, time.monotonic() + observation_ceiling)
        if phase_deadline is not None:
            budget(phase_deadline)
            if phase_deadline > operation_deadline:
                raise ValueError("citation Source-selected phase clock cannot extend the native tool ceiling")
            operation_deadline = phase_deadline
        if loader is not None:
            budget(loader.deadline)
            if loader.deadline > operation_deadline:
                raise ValueError("loader Source clock exceeds the actual native tool ceiling")
            operation_deadline = loader.deadline
        selected_cwd = self.directory if cwd is None else cwd.absolute()
        if (
            selected_cwd != selected_cwd.resolve(strict=True)
            or not selected_cwd.is_relative_to(self.root)
            or not selected_cwd.is_dir()
            or (stdin_path is not None and stdin_path.parent != selected_cwd)
        ):
            raise ValueError("citation cwd/stdin differs from a confined real Source-selected directory")
        if stdin_path is not None:
            if stdin_path not in self.inputs:
                raise ValueError("citation stdin must be a genuine runtime-frozen original input")
            if stdin_path not in input_paths:
                input_paths = (*input_paths, stdin_path)
        self._crossref_timing(purpose, "tool-input-verification")
        self.unchanged()
        if self.on_original_tool is not None and producer is None:
            raise ValueError("citation original callback requires the actual live Source owner before launch")
        inputs = _CitationInputs(self, input_paths, producer)
        if producer is not None:
            self._crossref_timing(purpose, "tool-owner-verification")
        if loader is None:
            if producer is not None:
                producer.verify(SnapshotReader(self.root), run_id=self.run_id, deadline=self.deadline)
            inputs.freeze(name, purpose, operation_deadline)
        result = run_native_tool_process(
            self.directory,
            name,
            arguments,
            cwd=selected_cwd,
            env=self.env,
            deadline=operation_deadline,
            purpose=purpose,
            while_live=while_live,
            stdin_path=stdin_path,
            loader=loader,
            _citation_inputs=inputs if loader is not None else None,
            preserve_nominated_launcher=preserve_nominated_launcher,
        )
        if result["nomination"] is None:
            raise NativeToolUnavailable("citation actual native tool nomination was unavailable")
        nominated = str(Path(inputs.selected).absolute())
        executable, before, extra_before = inputs.executable, inputs.before, inputs.extra_before
        if (
            result["nomination"] != {"tool": name, "path": nominated, "resolved_path": str(executable)}
            or result["launcher_preserved"] is not preserve_nominated_launcher
            or result["command"] != [nominated if preserve_nominated_launcher else str(executable), *arguments]
        ):
            raise ValueError("citation actual nominated native executable or selected launcher changed")
        after = file_observation(executable)
        original = result["original_exit_code"]
        complete = result["accepted"]
        code = 124 if result["timed_out"] else 75 if not complete and original in (None, 0, 75) else original
        reader = SnapshotReader(self.root)
        process = reader.read((self.directory / f"{purpose}.native-process.json").relative_to(self.root).as_posix())
        streams = {}
        for channel in ("stdout", "stderr"):
            raw = result.get(f"raw_{channel}")
            if raw is not None:
                snapshot = reader.read(Path(raw["path"]).relative_to(self.root).as_posix())
                if snapshot.sha256 != raw["sha256"] or len(snapshot.content) != raw["bytes"]:
                    raise ValueError("citation original raw native stream changed before retention")
                streams[channel] = {
                    "path": snapshot.relative,
                    "sha256": snapshot.sha256,
                    "bytes": len(snapshot.content),
                }
        payload = {
            "schema_version": TOOL_SCHEMA,
            "run_id": self.run_id,
            "tool": name,
            "purpose": purpose,
            "executable": str(executable),
            "executable_sha256": before["sha256"],
            "executable_observation_before": result["executable_observation_before"],
            "executable_observation_after": result["executable_observation_after"],
            "executable_identity_before": result.get("executable_identity_before"),
            "executable_identity_after": result.get("executable_identity_after"),
            "command": result["command"],
            "pid": result["pid"],
            "owner_pid": result["owner_pid"],
            "started_at_monotonic": result["operation_begin"]["monotonic"],
            "duration_seconds": result["operation_end"]["monotonic"] - result["operation_begin"]["monotonic"],
            "original_deadline_monotonic": operation_deadline,
            "caller_deadline_monotonic": self.deadline,
            "cwd": str(selected_cwd),
            "environment_digest": canonical_digest(self.env),
            "input_observations_before": [*self.inputs.values(), *extra_before],
            "consumed_input_artifacts": inputs.consumed,
            "exit_code": code,
            "original_exit_code": original,
            "timed_out": result["timed_out"],
            "custody_refused": not complete,
            "diagnostic": "; ".join(result["diagnostics"]),
            "stdout": result.get("stdout", ""),
            "stderr": result.get("stderr", ""),
            "raw_stdout": streams.get("stdout"),
            "raw_stderr": streams.get("stderr"),
            "native_process_artifact": {
                "path": process.relative,
                "sha256": process.sha256,
            },
        }
        budget(self.deadline)
        extra_after = [file_observation(path) for path in input_paths]
        inputs_after = []
        for path, expected in self.inputs.items():
            actual = file_observation(path)
            if actual != expected:
                raise ValueError("citation source/private input changed during original observation")
            inputs_after.append(actual)
        payload["input_observations_after"] = [*inputs_after, *extra_after]
        if set(payload) != CITATION_TOOL_FIELDS:
            raise ValueError("citation ToolAPI differs from the exact shared original fieldset")
        binding = write_json(self.root, self.directory / f"{purpose}.json", payload)
        self.tools.append(binding)
        if before != after or extra_before != extra_after or not reader.unchanged():
            raise ValueError("citation executable/input/original native artifacts changed during execution")
        if producer is not None and complete:
            producer._retain_actual_tool(
                self.root,
                binding,
                payload["native_process_artifact"],
                result,
                run_id=self.run_id,
                deadline=self.deadline,
            )
            if self.on_original_tool is not None:
                self.on_original_tool(
                    CitationOriginalInvocation(
                        producer,
                        self.root,
                        binding["path"],
                        binding["sha256"],
                        operation_deadline,
                        time.monotonic(),
                    )
                )
        if not complete:
            if result["timed_out"]:
                raise TimeoutError("actual citation tool exhausted its original finite deadline")
            raise NativeToolUnavailable(
                "citation original native guardian/evidence custody refused: " + payload["diagnostic"]
            )
        if code != 0 or original != 0 or payload["diagnostic"]:
            raise ValueError(
                f"actual citation {name} failed ({code}/{original}): "
                f"{payload['diagnostic'] or payload['stderr'] or payload['stdout']}"
            )
        self.unchanged()
        if producer is not None and self.on_original_tool is not None:
            producer.verify(SnapshotReader(self.root), run_id=self.run_id, deadline=self.deadline)
        if time.monotonic() >= operation_deadline:
            raise TimeoutError("citation original ToolAPI/callback retention exceeded its existing tool clock")
        return payload

    def read(self, path: Path) -> bytes:
        budget(self.deadline)
        snapshot = SnapshotReader(self.root).read(path.relative_to(self.root).as_posix())
        return snapshot.content


def _dependency(runtime: CitationRuntime, path: Path, *, local_pngs: bool) -> bool:
    """Include private whole-reference graphics while excluding generated local diagnostics."""
    return not path.is_relative_to(runtime.directory) or (local_pngs and path.suffix.lower() == ".png")


def tex_dependencies(runtime: CitationRuntime, fls: Path, *, local_pngs: bool = False) -> tuple[dict[str, Any], ...]:
    """Every external INPUT from XeTeX's actual recorder, plus selected local graphics."""
    external: dict[str, dict[str, Any]] = {}
    total = 0
    for line in runtime.read(fls).decode("utf-8").splitlines():
        budget(runtime.deadline)
        if not line.startswith("INPUT "):
            continue
        path = Path(line[6:])
        if not path.is_absolute():
            path = runtime.directory / path
        path = path.resolve(strict=True)
        if not _dependency(runtime, path, local_pngs=local_pngs):
            continue
        if str(path) in external:
            continue
        row = file_observation(path)
        total += row["bytes"]
        if len(external) >= 10000 or total > 2 * 1024 * 1024 * 1024:
            raise ValueError("citation dependency inventory exceeds existing native runtime bounds")
        external[str(path)] = row
    if not external:
        raise ValueError("actual TeX recorder omitted external dependency observations")
    return tuple(external[key] for key in sorted(external))


def dependency_identity(
    rows: tuple[dict[str, Any], ...] | list[dict[str, Any]],
) -> list[list[Any]]:
    """Content identities survive relocation without reopening producer paths."""
    return sorted([[row["name"], row["sha256"], row["bytes"]] for row in rows])


def _backend_dependencies(
    runtime: CitationRuntime, transcript: str, phase: str, *, local_pngs: bool = False
) -> tuple[dict[str, Any], ...]:
    selected: set[Path] = set()
    opened = re.findall(r"kdebug:fopen\(([^,\n]+), r(?:b)?\) => (0x[0-9a-fA-F]+)", transcript)
    if not opened:
        raise ValueError("actual native backend omitted successful file-open observations")
    for name, pointer in opened:
        if int(pointer, 16) == 0:
            continue
        path = Path(name)
        path = (path if path.is_absolute() else runtime.directory / path).resolve(strict=True)
        if _dependency(runtime, path, local_pngs=local_pngs):
            selected.add(path)
    rows = tuple(file_observation(path) for path in sorted(selected, key=str))
    if not any(row["name"].endswith((".otf", ".ttf", ".pfb")) for row in rows):
        raise ValueError("actual native backend omitted font file custody")
    return rows


def require_uncited_source(ast: bytes, *, deadline: float) -> None:
    """Only proven Crossref roles can be excluded from the complete original AST."""
    from infrastructure.reporting.native_pdf_citations import citation_occurrences
    from infrastructure.reporting.native_pdf_whole_semantic_references import source_crossref_keys

    budget(deadline)
    keys = source_crossref_keys(ast, deadline=deadline)
    _, occurrences, nonvisible, blockers = citation_occurrences(ast, deadline=deadline, crossref_keys=keys)
    if occurrences or blockers or any(row["kind"] != "declared-crossref" for row in nonvisible):
        raise ValueError("citation-free compilation contradicts Source citations, nocite or unresolved roles")


def require_uncited_aux(aux: bytes, databases: tuple[str, ...]) -> None:
    """Reject missing bibliography instructions and nested or late citation requests."""
    if (
        not databases
        or re.search(rb"\\(?:citation|nocite|bibcite|@input)\b", aux)
        or re.findall(rb"\\(?:bibstyle|bibdata)\b[^\r\n]*", aux)
        != [rb"\bibstyle{plainnat}", rb"\bibdata{" + ",".join(databases).encode() + b"}"]
    ):
        raise ValueError("citation-free auxiliary differs from the complete plainnat bibliography request")


def compile_reference(
    runtime: CitationRuntime,
    tex: bytes,
    *,
    source_ast: bytes | None = None,
    math_bindings: tuple[dict[str, Any], ...] = (),
) -> tuple[bytes, dict[str, Any]]:
    """Discover, then freshly compile under observed unchanged dependencies."""
    runtime.freeze("oracle.tex", tex)
    databases = tuple(path.stem for path in runtime.inputs if path.suffix == ".bib")
    first_pass: dict[str, dict[str, str]] = {}

    def compile_chain(phase: str) -> tuple[dict[str, Any], ...]:
        def xelatex(number: int) -> None:
            runtime.tool(
                "xelatex",
                [
                    "-fmt=xelatex",
                    "-progname=xelatex",
                    "-no-pdf",
                    "-recorder",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-no-shell-escape",
                    "oracle.tex",
                ],
                f"{phase}-{number:02d}-xelatex",
                preserve_nominated_launcher=True,
            )

        xelatex(1)
        auxiliary = runtime.directory / "oracle.aux"
        body = runtime.read(auxiliary)
        # Custom TeX may request a bibliography even when the AST has no Cite.
        # The standalone natbib projection always requires a real BibTeX pass.
        if source_ast is not None and not re.search(rb"\\(?:citation|@input)\b", body):
            require_uncited_source(source_ast, deadline=runtime.deadline)
            require_uncited_aux(body, databases)
            held = runtime.freeze(f"{phase}-first-pass.aux", body)
            first_pass[phase] = {
                "path": held.relative_to(runtime.root).as_posix(),
                "sha256": runtime.inputs[held]["sha256"],
            }
        else:
            runtime.tool("bibtex", ["oracle"], f"{phase}-02-bibtex", input_paths=(auxiliary,))
        uncited = phase in first_pass
        if uncited != ("discovery" in first_pass) or (
            uncited and first_pass[phase]["sha256"] != first_pass["discovery"]["sha256"]
        ):
            raise ValueError("fresh reference bibliography request differs from discovery")
        for number in (2, 3) if uncited else (3, 4):
            xelatex(number)
            if uncited:
                require_uncited_aux(runtime.read(auxiliary), databases)
        # Production renders up to four LaTeX passes; a bibliography plus
        # longtable/table-of-contents page numbering can require the fourth
        # pass to converge even when the final log carries no rerun warning.
        if not uncited:
            xelatex(5)
        if uncited:
            if any(os.path.lexists(runtime.directory / name) for name in ("oracle.bbl", "oracle.blg")):
                raise ValueError("citation-free reference contains unexpected BibTeX outputs")
        elif "The style file: plainnat.bst" not in runtime.read(runtime.directory / "oracle.blg").decode("utf-8"):
            raise ValueError("actual BibTeX did not consume the admitted plainnat style")
        backend_input = "oracle.xdv"
        if math_bindings:
            from infrastructure.reporting.native_format_pdf_positions import source_math_positions_from_aux
            from infrastructure.reporting.native_pdf_math_trace import math_position_xdv

            positions = source_math_positions_from_aux(runtime.read(auxiliary), math_bindings)
            raw = runtime.directory / backend_input
            shipout = runtime.read(raw)
            visual = math_position_xdv(shipout, tuple(p["mcid"] for p in positions), deadline=runtime.deadline)
            trace = runtime.tool(
                "xdvipdfmx",
                ["--kpathsea-debug=4", "-vv", "-o", "oracle.trace.pdf", backend_input],
                f"{phase}-math-trace",
                input_paths=(raw,),
            )
            if runtime.read(raw) != shipout:
                raise ValueError("math trace XDV changed while producing marked paint")
            backend_input = "oracle.position.xdv"
            atomic_write_bytes_confined(runtime.root, runtime.directory / backend_input, visual, mode=0o600)
        backend = runtime.tool(
            "xdvipdfmx",
            ["--kpathsea-debug=4", "-vv", "-o", "oracle.pdf", backend_input],
            f"{phase}-native-backend",
            input_paths=(runtime.directory / backend_input,),
        )
        transcript = str(backend["stdout"]) + "\n" + str(backend["stderr"])
        dependencies = _backend_dependencies(runtime, transcript, phase, local_pngs=source_ast is not None)
        if math_bindings:
            tagged = str(trace["stdout"]) + "\n" + str(trace["stderr"])
            if (
                runtime.read(runtime.directory / backend_input) != visual
                or _backend_dependencies(runtime, tagged, phase, local_pngs=True) != dependencies
            ):
                raise ValueError("math trace and position backend inputs diverged")
        return dependencies

    def observed(phase: str) -> tuple[dict[str, Any], ...]:
        backend = compile_chain(phase)
        local_pngs = source_ast is not None
        recorder = tex_dependencies(runtime, runtime.directory / "oracle.fls", local_pngs=local_pngs)
        if local_pngs:
            expected = {str(path): row for path, row in runtime.inputs.items() if path.suffix == ".png"}
            for observations in (recorder, backend):
                images = {row["path"]: row for row in observations if Path(row["path"]).suffix.lower() == ".png"}
                if images != expected:
                    raise ValueError("whole PDF recorder or backend omitted or substituted a frozen image")
        combined = {row["path"]: row for row in (*recorder, *backend)}
        return tuple(combined[key] for key in sorted(combined))

    before = observed("discovery")
    # Include BibTeX's actual resolved style, absent from XeTeX's .fls.
    style = runtime.tool("kpsewhich", ["plainnat.bst"], "style-resolution")["stdout"].strip()
    if not style or "\n" in style:
        raise ValueError("actual plainnat style resolution is absent or ambiguous")
    style_before = file_observation(Path(style))
    retained = []
    for number, row in enumerate((*before, style_before)):
        path = Path(row["path"])
        content = read_bytes_confined(path.parent, path, max_bytes=512 * 1024 * 1024)
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ValueError("citation dependency changed before final reference admission")
        frozen = runtime.freeze(f"dependency-{number:06d}.input", content)
        retained.append(
            {
                **row,
                "artifact": {
                    "path": frozen.relative_to(runtime.root).as_posix(),
                    "sha256": row["sha256"],
                },
            }
        )
    # This stem is entirely observer-owned. Remove only generated discovery outputs.
    for suffix in ("aux", "bbl", "blg", "log", "out", "fls", "pdf", "xdv", "toc", "trace.pdf", "position.xdv"):
        (runtime.directory / f"oracle.{suffix}").unlink(missing_ok=True)
    after = observed("reference")
    if before != after or style_before != file_observation(Path(style)):
        raise ValueError("citation dependency/font/style changed or final recorder inventory diverged")
    log = runtime.read(runtime.directory / "oracle.log").decode("utf-8")
    if "undefined" in log.lower() or "Citation(s) may have changed" in log or "Missing character" in log:
        raise ValueError("independent natbib reference retains undefined or unstable citations")
    runtime.unchanged()
    pdf = runtime.read(runtime.directory / "oracle.pdf")
    custody: dict[str, Any] = {
        "schema_version": DEPENDENCY_SCHEMA,
        "before": list(before),
        "after": list(after),
        "style_before": style_before,
        "style_after": file_observation(Path(style)),
        "dependency_identity": dependency_identity(before),
        "phase": "fresh-reference-after-discovery",
        "retained": retained,
        "diagnostic_outputs": {},
    }
    if first_pass:
        custody["uncited_first_pass"] = first_pass
    suffixes = ("tex", "aux", "log", "fls", "pdf") if first_pass else ("tex", "aux", "bbl", "blg", "log", "fls", "pdf")
    for suffix in suffixes:
        content = runtime.read(runtime.directory / f"oracle.{suffix}")
        custody["diagnostic_outputs"][suffix] = {
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
        }
    return pdf, custody
