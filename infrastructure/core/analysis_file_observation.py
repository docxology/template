"""Capture selected project I/O in the isolated, already admitted analysis worker.

Only successful, complete operations can become v2 read/write events. These
observations bind bytes, source frames, OS identities and temporal order. The
consumer must separately establish run ownership and scientific dependencies.
"""

from __future__ import annotations

import builtins
import hashlib
import io
import os
import stat
import threading
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterator

from infrastructure.core.analysis_data_custody import (
    ACTIVE_FIGURE_FILES,
    DATA_ROOTS,
    MAX_FILE_BYTES,
    data_files,
    scientific_outputs,
)
from infrastructure.core.analysis_read_custody import _CHAPTER_INPUTS, _identity, _project_frame, _record_read
from infrastructure.core.analysis_stream import _ObservedStream
from infrastructure.core.analysis_write_custody import _WriteCapture, _prior_body, _record_write
from infrastructure.core.files.secure_write import _FILE_OBSERVER, _without_observation, read_bytes_confined

_FIGURE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".pdf", ".webp", ".gif"}
_ACTIVE_FIGURE_INPUTS = {
    *ACTIVE_FIGURE_FILES,
    "manuscript/sheaf/manifest.yaml",
    "manuscript/sheaf/tracks.yaml",
    "manuscript/sheaf/coverage.yaml",
    "manuscript/sections/imrad/methods_analytical/ontology.yaml",
    "manuscript/references.bib",
}
_DATA_EXTENSIONS = {".csv", ".tsv", ".yaml", ".yml"}
_CONFIG_INPUTS = {
    "manuscript/config.yaml",
    "manuscript/config.yml",
    "docs/manuscript/config.yaml",
    "docs/manuscript/config.yml",
}


@dataclass(frozen=True)
class _Pending:
    path: Path
    previous: dict[str, Any] | None
    producer: dict[str, Any]
    prefix: int


def _native_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class _StageFiles:
    def __init__(self, writes: _WriteCapture) -> None:
        self.writes = writes
        self.reads = writes.reads
        self.data_files = frozenset(data_files(self.reads.project))
        self.scientific_outputs = frozenset(scientific_outputs(self.reads.project))
        self.thread = threading.get_ident()
        self._source_inputs: set[tuple[Any, ...]] = set()
        self._write_boundary = 0

    def active(self) -> bool:
        return (
            _FILE_OBSERVER.get() is self
            and self.thread == threading.get_ident()
            and self.reads.owner_pid == os.getpid()
        )

    def selected(self, path: Path, *, writing: bool) -> bool:
        project = self.reads.project
        if not path.is_relative_to(project):
            return False
        relative = path.relative_to(project)
        if not relative.parts or any(part.startswith(".") for part in relative.parts):
            return False
        # The same exact scientific paths must survive boundary capture.
        # Nested validators also scan unrelated auxiliary indexes.
        if relative.as_posix() in self.scientific_outputs:
            return True
        if relative.is_relative_to("output/data"):
            return relative.suffix.lower() in _DATA_EXTENSIONS
        if writing:
            return relative.is_relative_to("output/figures") and relative.suffix.lower() in _FIGURE_EXTENSIONS
        if project.name == "template_active_inference" and relative.as_posix() in _ACTIVE_FIGURE_INPUTS:
            return self.reads.stage_key == "analysis:scripts/generate_figures.py"
        if project.name == "template_textbook" and relative.as_posix() == "manuscript/assets/data/sample_dataset.csv":
            return self.reads.stage_key == "analysis:scripts/generate_figures.py"
        if (
            project.name == "template_storybook"
            and self.reads.stage_key == "analysis:scripts/90_build_storybook_pdf.py"
            and relative.parent == Path("output/figures/storybook_pages")
            and relative.suffix == ".png"
        ):
            return True
        # Register actual prose measurement, excluding composition and
        # validation scans. The independent boundary retains the whole tree.
        for manuscript in ("manuscript", "docs/manuscript"):
            if relative.is_relative_to(manuscript):
                return relative.as_posix() in _CONFIG_INPUTS or (
                    _CHAPTER_INPUTS.get() and relative.suffix.lower() == ".md"
                )
        return relative.as_posix() in self.data_files or any(relative.is_relative_to(root) for root in DATA_ROOTS)

    def prepare_write(self, target: Path) -> _Pending | None:
        path = target.absolute()
        if not self.active() or not self.selected(path, writing=True):
            return None
        with _without_observation():
            producer = _project_frame(self.reads.repo, self.reads.project, exclude_copies=True)
            if producer is None:
                return None
            self.writes.verify()
            try:
                prior = _prior_body(self.writes, path)
            except (OSError, ValueError):
                # Unsupported targets (e.g. a directory) must still see their
                # native open result or exception. Never qualify such a stream.
                return None
            return _Pending(path, prior, producer, len(self.reads.rows))

    def first_write(self, pending: _Pending) -> _Pending | None:
        """The producer of the bytes may differ from the opener of the file."""
        if not self.active():
            return None
        with _without_observation():
            producer = _project_frame(self.reads.repo, self.reads.project, exclude_copies=True)
            if producer is None:
                return None
            return replace(pending, producer=producer, prefix=len(self.reads.rows))

    def written(self, pending: _Pending, body: bytes, identity: tuple[int, ...]) -> None:
        if self.active():
            with _without_observation():
                _record_write(
                    self.writes, pending.path, body, identity, pending.previous, pending.producer, pending.prefix
                )

    def closed(self, pending: _Pending, body: bytes, status: os.stat_result) -> None:
        if stat.S_ISREG(status.st_mode) and status.st_nlink == 1:
            self.written(pending, body, _native_identity(status))

    def returned(self, target: Path, content: bytes, status: os.stat_result) -> None:
        path = target.absolute()
        if (
            not self.active()
            or not self.selected(path, writing=False)
            or not stat.S_ISREG(status.st_mode)
            or status.st_size != len(content)
            or len(content) > MAX_FILE_BYTES
        ):
            return
        with _without_observation():
            consumer = _project_frame(self.reads.repo, self.reads.project, exclude_copies=True)
            if consumer is None:
                return
            project = self.reads.project
            identity = _native_identity(status)
            if _identity(path) != identity:
                raise ValueError("analysis read no longer names the held descriptor")
            held = read_bytes_confined(project, path, max_bytes=MAX_FILE_BYTES)
            if _identity(path) != identity or content != held:
                raise ValueError("analysis returned bytes differ from the held input")
            relative = path.relative_to(project)
            if relative.as_posix() in _CONFIG_INPUTS:
                # Register each distinct Source input at its first use within
                # a single write interval. Composition repeatedly consults
                # identical configuration at the same Source location. Verify
                # every read above and never carry an observation past a write.
                if self._write_boundary != len(self.writes.rows):
                    self._source_inputs.clear()
                    self._write_boundary = len(self.writes.rows)
                key = (relative, identity, hashlib.sha256(content).digest(), tuple(consumer.items()))
                if key in self._source_inputs:
                    return
                self._source_inputs.add(key)
            _record_read(self.reads, relative.as_posix(), content, identity, consumer)

    def open(self, original: Any, *args: Any, **kwargs: Any) -> Any:
        """Preserve native file-opening semantics, observing only supported path streams."""
        file = args[0] if args else kwargs.get("file")
        mode = args[1] if len(args) > 1 else kwargs.get("mode", "r")
        opener = args[7] if len(args) > 7 else kwargs.get("opener")
        if (
            not self.active()
            or not isinstance(file, (str, Path))
            or opener is not None
            or not isinstance(mode, str)
            or mode not in {"r", "rt", "rb", "w", "wt", "wb", "w+b", "wb+", "x", "xb", "xt"}
        ):
            return original(*args, **kwargs)
        path = Path(file).absolute()
        writing = mode[0] != "r"
        if not self.selected(path, writing=writing):
            return original(*args, **kwargs)
        pending = self.prepare_write(path) if writing else None
        handle = original(*args, **kwargs)
        if writing and pending is None:
            return handle
        if isinstance(handle, io.TextIOBase):
            encoding = handle.encoding.lower().replace("-", "")
            newline = args[5] if len(args) > 5 else kwargs.get("newline")
            if encoding not in {"utf8", "ascii"} or handle.errors != "strict" or newline not in (None, "", "\n"):
                return handle
        return _ObservedStream(self, handle, path, pending)


@contextmanager
def observe_analysis_files(writes: _WriteCapture) -> Iterator[None]:
    """Bracket only the real script inside its process-isolated analysis worker."""
    writes.verify()
    if _FILE_OBSERVER.get() is not None:
        raise ValueError("analysis file observation already has an owner")
    scope = _StageFiles(writes)
    original_open, original_io_open = builtins.open, io.open

    def project_open(*args: Any, **kwargs: Any) -> Any:
        return scope.open(original_open, *args, **kwargs)

    def project_io_open(*args: Any, **kwargs: Any) -> Any:
        return scope.open(original_io_open, *args, **kwargs)

    token = _FILE_OBSERVER.set(scope)
    try:
        builtins.open = project_open
        io.open = project_io_open
        yield
        if builtins.open is not project_open or io.open is not project_io_open or not scope.active():
            raise ValueError("analysis script changed the supervised file API")
        writes.verify()
    finally:
        builtins.open, io.open = original_open, original_io_open
        _FILE_OBSERVER.reset(token)
