"""Observe real detached Root probes and fail before launch when observation is unavailable."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
import uuid


def _live(pid: int, token: str | None) -> bool:
    """An absent process or a zombie is no longer executable. An observation error is fatal."""
    observation = subprocess.run(
        ["/bin/ps", "-ww", "-p", str(pid), "-o", "pid=", "-o", "stat=", "-o", "args="],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if observation.returncode == 1 and observation.stdout == observation.stderr == "":
        return False
    fields = observation.stdout.strip().split(maxsplit=2)
    if observation.returncode or observation.stderr or len(fields) < 2 or fields[0] != str(pid):
        raise ValueError("native process observation did not establish the expected PID")
    if fields[1].startswith("Z"):
        return False
    if len(fields) != 3 or (token is not None and token not in fields[2].split()):
        raise ValueError("native executable identity differs from the controlled child")
    return True


def _owned_pid(startup: Path, token: str) -> int:
    actual = json.loads(startup.read_bytes())
    pid = actual["pid"]
    if type(pid) is not int or pid <= 1 or type(actual["started_ns"]) is not int or actual["token"] != token:
        raise ValueError("descendant startup identity differs from its actual owned invocation")
    return pid


@contextmanager
def observe_descendant(
    startup: Path, token: str, timeout: int, *, acknowledgement: Path | None = None
) -> Iterator[None]:
    """Prove execution before the deadline, then require independent cleanup by the coordinator."""
    # macOS profiles can refuse to launch ps even when it is installed. The
    # same probe is required for safe teardown, so check it before any fork.
    try:
        if not _live(os.getpid(), None):
            raise ValueError("the current process was absent from its own observation")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("detached Root control requires a working native ps before child launch") from error
    if startup.exists() or (acknowledgement is not None and acknowledgement.exists()):
        raise ValueError("detached control requires fresh startup and acknowledgement paths")

    stop = threading.Event()
    deadline = time.monotonic() + timeout + 2

    def monitor() -> int:
        while not stop.is_set() and time.monotonic() < deadline:
            try:
                pid = _owned_pid(startup, token)
            except (FileNotFoundError, json.JSONDecodeError):
                stop.wait(0.02)
                continue
            if _live(pid, token):
                if acknowledgement is not None:
                    acknowledgement.write_text(token, encoding="utf-8")
                return pid
            stop.wait(0.02)
        raise AssertionError("native observation must prove the actual detached descendant was executable")

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            observed = pool.submit(monitor)
            try:
                yield
            finally:
                stop.set()
            pid = observed.result(timeout=7)
            if _live(pid, token):
                raise AssertionError("actual detached child remains executable")
    finally:
        # Never turn the test's emergency cleanup into evidence of success.
        # Recheck the token before signalling any surviving process.
        if startup.exists():
            pid = _owned_pid(startup, token)
            if _live(pid, token):
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
                raise AssertionError("detached child required emergency cleanup")
            # Discard the shared fixture's PID and identity only after a
            # successful observation of exit. Preserve them on any refusal.
            if acknowledgement is not None:
                startup.unlink()


@contextmanager
def detached_case(root: Path, name: str, timeout: int) -> Iterator[None]:
    """Use the same acknowledged startup protocol for a lane and a complete runtime."""
    directory = root / "output/readiness"
    action = directory / "action.json"
    startup = directory / "descendant-startup.json"
    reached = directory / "actual-case-reached"
    escaped = directory / "descendant-escaped"
    acknowledgement = directory / "descendant-live-ack"
    paths = (action, startup, reached, escaped, acknowledgement)
    if any(path.exists() or path.is_symlink() for path in paths):
        raise ValueError("detached case requires fresh control paths")
    token = uuid.uuid4().hex
    try:
        with observe_descendant(startup, token, timeout, acknowledgement=acknowledgement):
            action.write_text(json.dumps({"case": name, "token": token}), encoding="utf-8")
            yield
        assert reached.read_text() == token, "deadline before actual case call cannot prove descendant cleanup"
        assert not escaped.exists()
    finally:
        for path in (action, reached, escaped, acknowledgement):
            path.unlink(missing_ok=True)
