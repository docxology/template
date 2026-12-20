"""Whole-body observations of genuine file handles in a supervised analysis scope."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from infrastructure.core.analysis_data_custody import MAX_FILE_BYTES

if TYPE_CHECKING:
    from infrastructure.core.analysis_file_observation import _Pending, _StageFiles


class _ObservedStream:
    """Delegate the real stream, retaining only accepted sequential bytes.

    Opening, touching, seeking or closing a file never by itself proves any
    write. Escaping through a raw handle, a descriptor or an unobserved data
    method disqualifies this stream without changing the real operation.
    """

    def __init__(self, scope: _StageFiles, handle: Any, path: Path, pending: _Pending | None) -> None:
        self._scope = scope
        self._handle = handle
        self._path = path
        self._pending = pending
        self._body: bytearray | None = bytearray()
        self._initial = os.fstat(handle.fileno())

    def __getattr__(self, name: str) -> Any:
        value = getattr(self._handle, name)
        if name in {
            "raw",
            "buffer",
            "detach",
            "reconfigure",
            "readinto",
            "readinto1",
            "read1",
            "truncate",
            "writelines",
            "peek",
        }:
            self._body = None
        return value

    def __enter__(self) -> _ObservedStream:
        self._handle.__enter__()
        return self

    def __exit__(self, kind: Any, value: Any, traceback: Any) -> None:
        if kind is not None:
            self._body = None
        self.close()

    def fileno(self) -> int:
        self._body = None
        return int(self._handle.fileno())

    def seek(self, *args: Any, **kwargs: Any) -> Any:
        self._body = None
        return self._handle.seek(*args, **kwargs)

    def _remember(self, data: Any) -> None:
        if self._body is None:
            return
        if not self._scope.active():
            self._body = None
            return
        chunk = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        if len(self._body) + len(chunk) > MAX_FILE_BYTES:
            self._body = None
            return
        self._body.extend(chunk)

    def _received(self, data: Any) -> Any:
        if self._pending is not None or data is None:
            self._body = None
            return data
        self._remember(data)
        if self._body is not None and len(self._body) == self._initial.st_size:
            status = os.fstat(self._handle.fileno())
            content, self._body = bytes(self._body), None
            if (status.st_dev, status.st_ino, status.st_mtime_ns, status.st_ctime_ns) != (
                self._initial.st_dev,
                self._initial.st_ino,
                self._initial.st_mtime_ns,
                self._initial.st_ctime_ns,
            ):
                raise ValueError("analysis input changed while returning its complete body")
            self._scope.returned(self._path, content, status)
        return data

    def read(self, *args: Any, **kwargs: Any) -> Any:
        # CSV parsers request sequential chunks. Pandas' C parser reads UTF-8
        # as bytes. Recognize its loaded caller without importing pandas or
        # registering unrelated binary checksum walks. _received still needs
        # every original byte and the same descriptor and path identity.
        size = args[0] if args else kwargs.get("size")
        if size is not None and (type(size) is not int or size >= 0):
            relative = self._path.relative_to(self._scope.reads.project)
            if not (
                type(size) is int
                and size > 0
                and relative.suffix.lower() == ".csv"
                and (relative.is_relative_to("data") or relative.as_posix() in self._scope.scientific_outputs)
                and (
                    isinstance(self._handle, io.TextIOBase)
                    or sys._getframe(1).f_globals
                    is getattr(sys.modules.get("pandas.io.parsers.c_parser_wrapper"), "__dict__", None)
                )
            ):
                self._body = None
        return self._received(self._handle.read(*args, **kwargs))

    def readline(self, *args: Any, **kwargs: Any) -> Any:
        return self._received(self._handle.readline(*args, **kwargs))

    def readlines(self, *args: Any, **kwargs: Any) -> Any:
        lines = self._handle.readlines(*args, **kwargs)
        for line in lines:
            self._received(line)
        return lines

    def __iter__(self) -> _ObservedStream:
        return self

    def __next__(self) -> Any:
        return self._received(next(self._handle))

    def write(self, data: Any, /) -> Any:
        try:
            count = self._handle.write(data)
        except BaseException:
            self._body = None
            raise
        if self._body is not None and not self._body and self._pending is not None:
            self._pending = self._scope.first_write(self._pending)
        if self._pending is None or count != (len(data) if isinstance(data, str) else memoryview(data).nbytes):
            self._body = None
        self._remember(data)
        return count

    def flush(self) -> None:
        try:
            self._handle.flush()
        except BaseException:
            self._body = None
            raise

    def close(self) -> None:
        body, self._body = self._body, None
        if not body or self._pending is None or not self._scope.active() or sys.exception() is not None:
            self._handle.close()
            return
        # Keep the native inode available until buffering, final flush and
        # close all succeed. A same-byte replacement is a different file.
        try:
            held = os.dup(self._handle.fileno())
        except (OSError, ValueError):
            self._handle.close()
            return
        try:
            self._handle.close()
            status = os.fstat(held)
            if (status.st_dev, status.st_ino) != (self._initial.st_dev, self._initial.st_ino):
                raise ValueError("analysis write descriptor no longer names the opened native inode")
            self._scope.closed(self._pending, bytes(body), status)
        finally:
            os.close(held)
