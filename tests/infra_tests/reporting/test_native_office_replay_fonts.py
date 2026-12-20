"""File-backed Office font comparisons without constructing a hosted reader."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import time

import pytest

from infrastructure.reporting.native_office_full_worker_context import (
    _compare_office_font_bodies,
    observe_office_font_nominations,
    observe_office_replay_fonts,
    verify_office_font_nominations,
)
from infrastructure.reporting.release_readiness_snapshot import SnapshotReader

FONTS = Path(__file__).resolve().parents[3] / "infrastructure/rendering/assets/fonts/liberation"


def _fonts(root: Path) -> tuple[Path, Path]:
    first, second = root / "LiberationMono-Regular.ttf", root / "LiberationSans-Regular.ttf"
    for target in (first, second):
        target.write_bytes((FONTS / target.name).read_bytes())
    return first, second


def _replace_identical(path: Path) -> None:
    previous = path.stat()
    replacement = path.with_suffix(".replacement")
    replacement.write_bytes(path.read_bytes())
    os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    replacement.replace(path)
    assert path.stat().st_ino != previous.st_ino


def test_portable_fonts_match_content_while_both_local_readers_pin_their_own_inodes(tmp_path: Path) -> None:
    files = _fonts(tmp_path)
    deadline = time.monotonic() + 20
    original = observe_office_font_nominations(files, deadline=deadline)
    verify_office_font_nominations(original, files, deadline=deadline)
    _replace_identical(files[0])
    with pytest.raises(ValueError, match="physical identity"):
        verify_office_font_nominations(original, files, deadline=deadline)
    current = observe_office_font_nominations(files, deadline=deadline)
    assert current["content_digest"] != original["content_digest"]
    _compare_office_font_bodies(original, current)
    verify_office_font_nominations(current, files, deadline=deadline)
    _replace_identical(files[1])
    with pytest.raises(ValueError, match="physical identity"):
        verify_office_font_nominations(current, files, deadline=deadline)


def test_office_font_roster_requires_the_exact_paths_order_sizes_and_bytes(tmp_path: Path) -> None:
    first, second = files = _fonts(tmp_path)
    deadline = time.monotonic() + 20
    original = observe_office_font_nominations(files, deadline=deadline)
    other = tmp_path / "renamed.ttf"
    other.write_bytes(first.read_bytes())
    for selected in ((second, first), (other, second), (first,), ()):
        current = observe_office_font_nominations(selected, deadline=deadline)
        with pytest.raises(ValueError, match="paths, order or bodies"):
            _compare_office_font_bodies(original, current)
    before = second.read_bytes()
    for data in (before[:-1], before[:-1] + bytes([before[-1] ^ 1])):
        second.write_bytes(data)
        with pytest.raises(ValueError, match="paths, order or bodies"):
            _compare_office_font_bodies(original, observe_office_font_nominations(files, deadline=deadline))


def test_office_font_comparison_rechecks_the_entire_nomination_and_deadline(tmp_path: Path) -> None:
    files = _fonts(tmp_path)
    deadline = time.monotonic() + 20
    actual = observe_office_font_nominations(files, deadline=deadline)
    changed = copy.deepcopy(actual)
    changed["files"][0]["identity"]["ctime_ns"] += 1
    for left, right in ((actual, changed), (changed, actual)):
        with pytest.raises(ValueError, match="nomination digest"):
            _compare_office_font_bodies(left, right)
    with pytest.raises(TimeoutError):
        verify_office_font_nominations(actual, files, deadline=time.monotonic() - 1)


def test_office_font_data_alone_cannot_authorize_hosted_replay(tmp_path: Path) -> None:
    files = _fonts(tmp_path)
    evidence = tmp_path / "output/readiness/fonts.json"
    evidence.parent.mkdir(parents=True)
    evidence.write_text(json.dumps(observe_office_font_nominations(files, deadline=time.monotonic() + 20)))
    snapshot = SnapshotReader(tmp_path).read("output/readiness/fonts.json")
    with pytest.raises(ValueError, match="actual reader"):
        observe_office_replay_fonts(None, "scope", snapshot, files)  # type: ignore[arg-type]
