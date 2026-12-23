"""Check actual Literature variable dependencies with the production script launchers."""

from __future__ import annotations

import json
import runpy
import shutil
from pathlib import Path

import pytest

from infrastructure.reporting.native_execution_lineage import Origin
from infrastructure.reporting.native_literature_inputs import literature_corpus, require_literature_variables

# The sibling test provides the isolated Git repository, project copy and
# real worker dispatch. This action directory is not an importable package.
_workers = runpy.run_path(str(Path(__file__).with_name("figure_inputs.py")))
repo = _workers["repo"]
_ROOT = _workers["_ROOT"]
_MAIN = _workers["_LITERATURE"]
_ADVANCED = _workers["_ADVANCED"]
_VARIABLES = "output/data/manuscript_variables.json"
_OFFLINE = ("assertion_summary", "hypothesis_scores", "reproducibility_summary", "reproducibility_scores")


@pytest.mark.parametrize(
    ("name", "sample"),
    [
        pytest.param(_MAIN, True, id="sample", marks=pytest.mark.timeout(120)),
        pytest.param(_MAIN, False, id="full", marks=(pytest.mark.slow, pytest.mark.timeout(240))),
        pytest.param(_ADVANCED, False, id="advanced", marks=(pytest.mark.slow, pytest.mark.timeout(240))),
    ],
)
def test_variables_read_their_analysis_and_offline_inputs(repo: Path, name: str, sample: bool) -> None:
    project = _workers["_project"](repo, name, sample=sample)
    scope = project.relative_to(repo / "projects").as_posix()
    if sample:
        for stem in _OFFLINE:
            relative = project.relative_to(repo) / f"output/data/{stem}.json"
            shutil.copyfile(_ROOT / relative, repo / relative)
    source = repo if sample else _ROOT
    records = tuple(
        (path.relative_to(source).as_posix(), "deliverable", "")
        for path in (source / project.relative_to(repo) / "output/data").glob("*.json")
    )
    scripts = ["02_meta_analysis_pipeline.py", "06_fulltext_assessment.py", "05_inject_variables.py"]
    if name == _ADVANCED:
        scripts.insert(0, "01b_fixture_phase_replay.py")
    stages = [_workers["_stage"](repo, project, script) for script in scripts]
    latest: dict[str, Origin] = {}
    for stage in stages:
        for path, event in _workers["_writes"](stage).items():
            latest[path] = (
                stage["stage_key"],
                stage["outgoing"][path],
                {"prior_read_count": event["prior_registered_read_count"]},
            )
    values = json.loads((project / _VARIABLES).read_bytes())
    reads = stages[-1]["registered_returned_reads"]["records"]
    by_path = {item["path"]: item for item in reads}

    def read(path: str) -> bytes:
        return (source / path).read_bytes()

    literature_corpus(scope, stages, read)
    require_literature_variables(scope, stages, latest, values, records=records, read=read)
    generated = ["keyphrases", "fulltext_assessment"]
    if name == _ADVANCED:
        generated.append("phase_metadata")
        assert "output/data/cross_phase_analysis.json" not in by_path
        assert values["REPRO_MEAN_SCORE"] == "pending"
        with pytest.raises(ValueError, match="without the offline assessment"):
            require_literature_variables(
                scope, stages, latest, {**values, "REPRO_MEAN_SCORE": "0.9"}, records=records, read=read
            )
    else:
        assert values["REPRODUCIBILITY_MEAN_SCORE"] != "pending"
        for stem in ("reproducibility_summary", "reproducibility_scores"):
            path = f"output/data/{stem}.json"
            missing = tuple(record for record in records if not record[0].endswith("/" + path))
            with pytest.raises(ValueError, match="uncommitted offline"):
                require_literature_variables(scope, stages, latest, values, records=missing, read=read)
            row = by_path[path]
            digest = row["sha256"]
            row["sha256"] = by_path["output/data/keyphrases.json"]["sha256"]
            with pytest.raises(ValueError, match="committed body"):
                require_literature_variables(scope, stages, latest, values, records=records, read=read)
            row["sha256"] = digest
    for stem in generated:
        path = f"output/data/{stem}.json"
        row = by_path[path]
        original = row["native_identity"]
        row["native_identity"] = by_path["output/data/topics.json"]["native_identity"]
        with pytest.raises(ValueError, match="earlier generated input"):
            require_literature_variables(scope, stages, latest, values, records=records, read=read)
        row["native_identity"] = original
        early = {**latest, _VARIABLES: (*latest[_VARIABLES][:2], {"prior_read_count": row["ordinal"] - 1})}
        with pytest.raises(ValueError, match="actual earlier read"):
            require_literature_variables(scope, stages, early, values, records=records, read=read)
