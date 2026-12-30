"""Run with python -m benchmarks from the repository root."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import TypedDict

from .cases import CASES, Config, prepare
from .measure import Result, measure, metadata, profile


class Record(TypedDict):
    name: str
    loops: int
    elapsed_ns: list[int]
    peak_bytes: int | None
    output_bytes: int | None


class Report(TypedDict):
    schema: int
    config: dict[str, int]
    environment: dict[str, object]
    suite_sha256: str
    settings: dict[str, object]
    results: list[Record]


def _load(path: Path) -> tuple[Report, dict[str, Result]]:
    data: Report = json.loads(path.read_text(encoding="utf-8"))
    if data["schema"] != 1:
        raise ValueError("unsupported benchmark schema")
    results: dict[str, Result] = {}
    for row in data["results"]:
        result = Result(**row)
        if len(result.elapsed_ns) != data["settings"]["samples"]:
            raise ValueError("incomplete benchmark result")
        if result.name in results:
            raise ValueError("duplicate benchmark result")
        results[result.name] = result
    if not results:
        raise ValueError("empty report")
    return data, results


def _delta(before: int | None, after: int | None) -> str:
    if before is None or after is None:
        return "-"
    return f"{after - before:+d}"


def compare(before: Path, after: Path) -> None:
    first, base = _load(before)
    second, current = _load(after)
    if first["config"] != second["config"] or first["settings"] != second["settings"] or list(base) != list(current):
        raise ValueError("workloads or measurement settings differ")
    if first["suite_sha256"] != second["suite_sha256"]:
        raise ValueError("benchmark sources differ")
    if first["environment"] != second["environment"]:
        raise ValueError("runtime environments differ; compare runs from the same host and interpreter")
    print(f"{'workload':20} {'before ms':>11} {'after ms':>11} {'time':>10} {'peak Δ B':>12} {'output Δ B':>12}")
    for name, a in base.items():
        b = current[name]
        print(
            f"{name:20} {a.median / 1e6:11.4f} {b.median / 1e6:11.4f} {b.median / a.median - 1:+10.1%} "
            f"{_delta(a.peak_bytes, b.peak_bytes):>12} {_delta(a.output_bytes, b.output_bytes):>12}"
        )


def _save(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2, sort_keys=True, allow_nan=False)
        output.write("\n")


def _positive(raw: str) -> int:
    value = int(raw)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Tubame performance suite")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="describe workloads")
    compare_cmd = commands.add_parser("compare", help="compare two compatible timing reports")
    compare_cmd.add_argument("before", type=Path)
    compare_cmd.add_argument("after", type=Path)
    soak_cmd = commands.add_parser("soak", help="sample memory through a long scrolling session")
    soak_cmd.add_argument("--steps", type=_positive, default=1000)
    soak_cmd.add_argument("--items", type=_positive, default=1_000_000)
    soak_cmd.add_argument("--width", type=_positive, default=120)
    soak_cmd.add_argument("--height", type=_positive, default=40)
    soak_cmd.add_argument("--output", type=Path)
    terminal = commands.add_parser("terminal", help="measure wheel bursts or paced input in a private terminal")
    terminal.add_argument("backend", choices=("pty", "tmux", "cadence"))
    terminal.add_argument("--samples", type=_positive, default=5)
    terminal.add_argument("--output", type=Path)
    replay = commands.add_parser("replay", help="measure live input traces and frame latency")
    replay.add_argument("names", nargs="*", metavar="TRACE")
    replay.add_argument("--samples", type=_positive, default=7)
    replay.add_argument("--memory", action="store_true")
    replay.add_argument("--output", type=Path)
    replay.add_argument("--width", type=_positive, default=120)
    replay.add_argument("--height", type=_positive, default=40)
    replay.add_argument("--items", type=_positive, default=1000)
    diff = commands.add_parser("compare-replay", help="compare replay reports")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    run = commands.add_parser("run", help="time selected workloads (default: all)")
    run.add_argument("names", nargs="*", metavar="CASE")
    run.add_argument("--samples", type=_positive, default=7)
    run.add_argument("--target-ms", type=_positive, default=50, help="calibration target per batch")
    run.add_argument("--memory", action="store_true", help="separate one-operation tracemalloc pass")
    run.add_argument("--output", type=Path, help="write a new JSON report")
    trace = commands.add_parser("profile", help="capture cProfile and tracemalloc for one workload")
    trace.add_argument("name", choices=CASES)
    trace.add_argument("--iterations", type=_positive, default=3)
    trace.add_argument("--out-dir", type=Path, required=True, help="new directory for profile files")
    for command in (run, trace):
        command.add_argument("--width", type=_positive, default=80)
        command.add_argument("--height", type=_positive, default=24)
        command.add_argument("--items", type=_positive, default=100)
    args = parser.parse_args()
    if args.command == "list":
        for name, description in CASES.items():
            print(f"{name:20} {description}")
        return 0
    if args.command == "compare":
        compare(args.before, args.after)
        return 0
    if getattr(args, "output", None) and args.output.exists():
        raise ValueError(f"output already exists: {args.output}")
    if args.command == "terminal":
        from .terminal import pty_probe, tmux_probe

        if args.backend == "cadence":
            from .latency import distribution
            from .terminal import cadence_probe

            series = cadence_probe(args.samples)
            summary = {name: distribution([r["complete_ns"] for r in rows]) for name, rows in series.items()}
            data = metadata(Config(120, 40, 1000))
            data.update(schema=5, backend="cadence", idle_ms=40, timings=series, summary=summary)
            print(json.dumps(summary))
            if args.output:
                _save(args.output, data)
            return 0
        probe = pty_probe if args.backend == "pty" else tmux_probe
        terminal_data = metadata(Config(120, 40, 1_000_000))
        timings = [probe() for _ in range(args.samples)]
        terminal_data.update(schema=3, backend=args.backend, timings=timings)
        print(json.dumps(timings))
        if args.output:
            _save(args.output, terminal_data)
        return 0
    if args.command == "compare-replay":
        from .latency import compare_traces

        compare_traces(args.before, args.after)
        return 0
    config = Config(args.width, args.height, args.items)
    if args.command == "soak":
        from .soak import soak

        soak_data = soak(config, args.steps)
        print(json.dumps(soak_data["checkpoints"]))
        if args.output:
            _save(args.output, soak_data)
        return 0
    if args.command == "replay":
        from .latency import report as replay_report

        data = replay_report(config, args.names, args.samples, args.memory)
        if args.output:
            _save(args.output, data)
        return 0
    report = metadata(config)
    if args.command == "profile":
        directory: Path = args.out_dir
        directory.mkdir(parents=True, exist_ok=False)
        peak = profile(prepare(args.name, config), directory, args.iterations)
        report.update(name=args.name, iterations=args.iterations, peak_bytes=peak)
        _save(directory / "metadata.json", report)
        print(f"{args.name}: {directory} (peak {peak:,} bytes)")
        return 0
    names: list[str] = args.names or list(CASES)
    if len(set(names)) != len(names) or not set(names) <= CASES.keys():
        parser.error("unknown or repeated workload; see python -m benchmarks list")
    report["settings"] = {"samples": args.samples, "target_ms": args.target_ms, "memory": args.memory}
    results: list[Result] = []
    print(f"{'workload':20} {'median ms':>12} {'MAD ms':>10} {'loops':>8} {'peak B':>12} {'output B':>10}")
    for name in names:
        result = measure(
            name, prepare(name, config), samples=args.samples, target_ms=args.target_ms, memory=args.memory
        )
        results.append(result)
        peak_text = "-" if result.peak_bytes is None else str(result.peak_bytes)
        output_text = "-" if result.output_bytes is None else str(result.output_bytes)
        print(
            f"{name:20} {result.median / 1e6:12.4f} {result.mad / 1e6:10.4f} {result.loops:8} "
            f"{peak_text:>12} {output_text:>10}",
            flush=True,
        )
    if args.output:
        report["results"] = [asdict(r) for r in results]
        report["summary"] = {r.name: {"median_ns": r.median, "mad_ns": r.mad} for r in results}
        _save(args.output, report)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
        sys.exit(f"benchmark: {exc}")
