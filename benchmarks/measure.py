"""Warm timing, independent allocation measurement and deterministic CPU profiles."""

import cProfile
import gc
import hashlib
import math
import os
import platform
import pstats
import statistics
import sys
import time
import tracemalloc
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import tubame

from .cases import Config, Operation


@dataclass(frozen=True)
class Result:
    name: str
    loops: int
    elapsed_ns: list[int]
    peak_bytes: int | None
    output_bytes: int | None

    def __post_init__(self) -> None:
        if self.loops < 1 or not self.elapsed_ns or any(n <= 0 for n in self.elapsed_ns):
            raise ValueError("invalid timing samples")

    @property
    def median(self) -> float:
        return statistics.median(self.elapsed_ns) / self.loops

    @property
    def mad(self) -> float:
        center = self.median
        return statistics.median(abs(n / self.loops - center) for n in self.elapsed_ns)


def fingerprint(directory: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*.py")):
        digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def metadata(config: Config) -> dict[str, object]:
    return {
        "schema": 1,
        "created_utc": datetime.now(UTC).isoformat(),
        "config": asdict(config),
        "environment": {
            "python": sys.version,
            "implementation": sys.implementation.name,
            "os": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "cpus": os.cpu_count(),
            "hash_seed": os.getenv("PYTHONHASHSEED", "random"),
            "gc": gc.isenabled(),
            "gc_threshold": list(gc.get_threshold()),
            "clock": time.get_clock_info("perf_counter").implementation,
        },
        "tubame_version": version("tubame"),
        "source_sha256": fingerprint(Path(tubame.__file__).parent),
        "suite_sha256": fingerprint(Path(__file__).parent),
    }


def _batch(run: Operation, loops: int) -> int:
    start = time.perf_counter_ns()
    for _ in range(loops):
        run()
    return time.perf_counter_ns() - start


def _calibrate(run: Operation, target_ns: int) -> int:
    loops = 1
    while True:
        duration = _batch(run, loops)
        if duration >= target_ns or loops >= 1_000_000:
            return loops
        loops = min(loops * 10, 1_000_000, max(loops + 1, math.ceil(loops * target_ns / max(duration, 1))))


def allocations(run: Operation, report: Path | None = None) -> int:
    """Trace one warm operation with its result alive; exclude fixture construction."""
    if tracemalloc.is_tracing():
        raise RuntimeError("disable existing tracemalloc instrumentation")
    gc.collect()
    snapshot = None
    tracemalloc.start()
    try:
        result = run()
        current, peak = tracemalloc.get_traced_memory()
        if report is not None:
            snapshot = tracemalloc.take_snapshot()
    finally:
        tracemalloc.stop()
    del result
    if report is not None and snapshot is not None:
        lines = [f"Peak: {peak} bytes", f"Live at return: {current} bytes", "Largest live allocations by line:"]
        lines.extend(str(stat) for stat in snapshot.statistics("lineno")[:30])
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return peak


def measure(name: str, run: Operation, *, samples: int, target_ms: int, memory: bool) -> Result:
    if samples < 1 or target_ms < 1:
        raise ValueError("expected positive samples and target duration")
    if sys.getprofile() or sys.gettrace() or tracemalloc.is_tracing():
        raise RuntimeError("run timings without a profiler, debugger or tracemalloc")
    warm = run()
    output = len(warm) if isinstance(warm, bytes) else None
    del warm
    loops = _calibrate(run, target_ms * 1_000_000)
    elapsed: list[int] = []
    for _ in range(samples):
        gc.collect()
        elapsed.append(_batch(run, loops))
    return Result(name, loops, elapsed, allocations(run) if memory else None, output)


def profile(run: Operation, directory: Path, iterations: int) -> int:
    """Profile CPU and memory in separate passes, after a non-profiled warm-up."""
    if iterations < 1:
        raise ValueError("expected positive iterations")
    run()
    gc.collect()
    profiler = cProfile.Profile()
    profiler.enable()
    try:
        for _ in range(iterations):
            run()
    finally:
        profiler.disable()
    profiler.dump_stats(str(directory / "cpu.prof"))
    with (directory / "cpu.txt").open("w", encoding="utf-8") as output:
        stats = pstats.Stats(profiler, stream=output).strip_dirs()
        for order in ("cumulative", "tottime"):
            stats.sort_stats(order).print_stats(30)
    return allocations(run, directory / "memory.txt")
