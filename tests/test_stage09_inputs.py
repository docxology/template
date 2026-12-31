"""Exercise the stage CLI against an isolated, real provenance store."""

import json
import subprocess
import sys
from pathlib import Path


def test_stage_records_both_directions(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "demo"
    project.mkdir(parents=True)
    (project / "input.txt").write_text("input", encoding="utf-8")
    (project / "output.txt").write_text("output", encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts/pipeline/stage_09_provenance_record.py"
    subprocess.run(
        [
            sys.executable,
            str(script),
            "--project",
            "demo",
            "--stage",
            "demo",
            "--inputs",
            "in*.txt",
            "--outputs",
            "out*.txt",
        ],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
    graph = json.loads((project / ".provenance/graph.json").read_text(encoding="utf-8"))
    nodes = {n["node_id"]: n.get("path") or n["kind"] for n in graph["nodes"]}
    edges = {(nodes[e["from_id"]], e["relation"], nodes[e["to_id"]]) for e in graph["edges"]}
    assert edges == {
        ("input.txt", "depends_on", "run"),
        ("run", "produced_by", "output.txt"),
    }


def test_stage_rejects_symlinked_output_parent(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "demo"
    real = project / "data"
    real.mkdir(parents=True)
    (real / "out.txt").write_text("output", encoding="utf-8")
    (project / "alias").symlink_to(real, target_is_directory=True)
    script = Path(__file__).resolve().parents[1] / "scripts/pipeline/stage_09_provenance_record.py"
    result = subprocess.run(
        [sys.executable, str(script), "--project", "demo", "--stage", "demo", "--outputs", "alias/*.txt"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1
    assert "Unsafe output path" in result.stdout + result.stderr
