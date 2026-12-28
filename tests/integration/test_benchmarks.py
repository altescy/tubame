"""Check benchmark contracts, never elapsed-time thresholds."""

import json
import os
import pstats
import subprocess
import sys
import tracemalloc
from collections.abc import Sized
from pathlib import Path

import pytest

from benchmarks.cases import CASES, UPDATES, Config, prepare
from benchmarks.measure import Result, allocations

ROOT = Path(__file__).resolve().parents[2]


def invoke(*args: str, success: bool = True) -> str:
    process = subprocess.run(
        [sys.executable, "-m", "benchmarks", *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert (process.returncode == 0) == success, process.stdout + process.stderr
    return process.stdout if success else process.stderr


def test_case_contracts() -> None:
    config = Config(48, 8, 12)
    for name in CASES:
        operation = prepare(name, config)
        result = operation()
        assert result is not None
        if name.startswith(("diff.", "inline.")):
            assert isinstance(result, bytes)
            assert (result == b"") == (name == "diff.equal")
            assert operation() == result
        if name.startswith("events."):
            assert result == operation() == config.items
        if name == "input.tab":
            assert result == (("rows", "0"), None)
        if name == "input.hit":
            assert result == ("rows", "4")
        if name == "input.decode":
            assert isinstance(result, Sized) and len(result) == 3 * config.items
        if name.startswith("render."):
            assert isinstance(result, Sized) and len(result) == config.height


def test_stats_and_cleanup() -> None:
    result = Result("test", 2, [10, 12, 50], None, None)
    assert result.median == 6 and result.mad == 1

    def failure() -> None:
        raise ValueError("failed operation")

    with pytest.raises(ValueError, match="failed operation"):
        allocations(failure)
    assert not tracemalloc.is_tracing()


def test_reports_and_comparison(tmp_path: Path) -> None:
    path = tmp_path / "before.json"
    args = (
        "run",
        "diff.equal",
        "diff.sparse",
        "diff.dense",
        "--items",
        "3",
        "--samples",
        "2",
        "--target-ms",
        "1",
        "--memory",
        "--output",
        str(path),
    )
    invoke(*args)
    data = json.loads(path.read_text())
    assert data["schema"] == 1
    equal, sparse, dense = data["results"]
    assert equal["output_bytes"] == 0 < sparse["output_bytes"] < dense["output_bytes"]
    assert len(sparse["elapsed_ns"]) == 2 and sparse["peak_bytes"] > 0
    assert "already exists" in invoke(*args, success=False)
    assert "+0.0%" in invoke("compare", str(path), str(path))
    other = tmp_path / "other.json"
    data["config"]["items"] += 1
    other.write_text(json.dumps(data))
    assert "differ" in invoke("compare", str(path), str(other), success=False)


def test_profile_artifacts(tmp_path: Path) -> None:
    folder = tmp_path / "trace"
    invoke("profile", "render.log", "--items", "5", "--iterations", "1", "--out-dir", str(folder))
    assert pstats.Stats(str(folder / "cpu.prof")).get_stats_profile().func_profiles
    assert "cumulative" in (folder / "cpu.txt").read_text()
    assert "Peak:" in (folder / "memory.txt").read_text()
    assert json.loads((folder / "metadata.json").read_text())["name"] == "render.log"


@pytest.mark.parametrize("scenario", UPDATES)
def test_paired_snapshots(scenario: str) -> None:
    config = Config(30, 6, 10)
    fresh = prepare("fresh." + scenario, config)
    session = prepare("session." + scenario, config)
    assert session() == fresh() == session()
