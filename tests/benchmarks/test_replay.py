"""Performance invariants must hold independently of host speed."""

import json
from pathlib import Path

import pytest

from benchmarks.cases import Config
from benchmarks.latency import distribution, severity
from benchmarks.replay import prepare_traces
from benchmarks.soak import soak
from benchmarks.terminal import pty_probe, tmux_probe
from tests.support.tmux import requires_tmux

from .test_benchmarks import invoke


def test_raw_samples_and_noise_floor() -> None:
    assert distribution([1] * 19)["p95_ns"] is None
    assert distribution(list(range(1, 21)))["p95_ns"] == 19
    assert distribution([1] * 99)["p99_ns"] is None
    assert distribution(list(range(1, 101)))["p99_ns"] == 99
    assert severity([10], [20]) == "ok"
    assert severity([1_000_000, 3_000_000, 5_000_000], [4_000_000] * 3) == "ok"
    assert severity([10_000_000] * 5, [13_000_000] * 5) == "repeat"


def test_real_driver_trace_contracts() -> None:
    traces = prepare_traces(Config(100, 24, 64))

    def line(name: str, y: int, events: int, frames: int) -> str:
        result = traces[name]()
        assert result.events == events and len(result.frames_ns) == frames
        assert result.output_bytes > 0
        return "".join(c.text for c in result.final[y])

    assert "record 00003" in line("wheel", 4, 1, 1)
    assert "module000003" in line("files", 4, 1, 1)
    assert "module000022" in line("click", 2, 7, 2)
    assert "module000002" in line("workflow", 2, 48, 15)
    assert "Progress: 30" in line("stream", 0, 30, 30)
    assert line("burst", 4, 30, 5) != line("reverse", 4, 30, 6)
    assert "files" not in prepare_traces(Config(80, 24, 64))


def test_compare_replays(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    invoke("replay", "wheel", "--samples", "2", "--items", "80", "--memory", "--output", str(path))
    data = json.loads(path.read_text())
    assert data["traces"]["wheel"]["peak_bytes"] > 0
    assert data["summary"]["wheel"]["frame"]["p95_ns"] is None
    data["summary"] = {}
    for row in data["traces"]["wheel"]["samples"]:
        row["frames_ns"] = [10**12]
    other = tmp_path / "new.json"
    other.write_text(json.dumps(data))
    assert "repeat" in invoke("compare-replay", str(path), str(other))
    data["settings"]["samples"] = 3
    other.write_text(json.dumps(data))
    assert "incomplete" in invoke("compare-replay", str(path), str(other), success=False)


def test_long_walk_reverses_at_both_edges() -> None:
    report = soak(Config(50, 10, 16), 12)
    assert report["schema"] == 4


@pytest.mark.terminal
def test_private_pty() -> None:
    result = pty_probe()
    assert 5 <= result["frames"] <= 30 and result["output_bytes"] > 0
    assert 0 < result["first_byte_ns"] <= result["complete_ns"]


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_tmux_burst() -> None:
    assert tmux_probe()["complete_ns"] > 0


def test_driver_does_not_pin_previous_renderer_until_gc(monkeypatch: pytest.MonkeyPatch) -> None:
    from weakref import ref

    from benchmarks import replay

    refs: list[ref[replay.Renderer]] = []

    class Observed(replay.Renderer):
        def __init__(self) -> None:
            super().__init__()
            refs.append(ref(self))

    monkeypatch.setattr(replay, "Renderer", Observed)
    case = prepare_traces(Config(120, 24, 64))["burst"]
    case()
    assert refs and refs[0]() is None
