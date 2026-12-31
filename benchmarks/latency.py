"""Per-draw timings and advisory comparisons, independent of calibrated batches."""

import json
import statistics
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from examples.review.src.review import main as review_main

from .cases import Config
from .measure import allocations, fingerprint, metadata
from .replay import Trace, prepare_traces


class Sample(TypedDict):
    frames_ns: list[int]
    output_bytes: int


class Series(TypedDict):
    events: int
    samples: list[Sample]
    peak_bytes: int | None


class Document(TypedDict):
    schema: int
    config: dict[str, int]
    suite_sha256: str
    settings: dict[str, object]
    environment: dict[str, object]
    traces: dict[str, Series]


def distribution(values: list[int]) -> dict[str, float | None]:
    if not values or min(values) <= 0:
        raise ValueError("expected positive timings")
    ordered = sorted(values)
    n = len(values)
    center = statistics.median(values)
    return {
        "median_ns": center,
        "mad_ns": statistics.median(abs(x - center) for x in values),
        "p95_ns": ordered[(95 * n - 1) // 100] if n >= 20 else None,
        "p99_ns": ordered[(99 * n - 1) // 100] if n >= 100 else None,
        "max_ns": max(values),
    }


def summarize(series: Series) -> dict[str, object]:
    rows = series["samples"]
    frames = [t for row in rows for t in row["frames_ns"]]
    return {
        "frame": distribution(frames),
        "first": distribution([row["frames_ns"][0] for row in rows]),
        "drain": distribution([sum(row["frames_ns"]) for row in rows]),
        "over_16ms": sum(t > 16_000_000 for t in frames) / len(frames),
        "draws": statistics.median(len(row["frames_ns"]) for row in rows),
        "bytes": statistics.median(row["output_bytes"] for row in rows),
    }


# Median and p95 in ms. Only apply these initial targets at the reference size.
BUDGETS = {
    "wheel": (8, 16),
    "files": (8, 16),
    "keyboard": (5, 10),
    "typing": (8, 16),
    "select": (8, 16),
    "resize": (33, 50),
    "modal": (16, 33),
    "burst": (50, 100),
}


def budget(name: str, config: Config, rows: list[Sample]) -> str:
    if name not in BUDGETS or config != Config(120, 40, 1000):
        return "-"
    values = [sum(r["frames_ns"]) for r in rows] if name == "burst" else [n for r in rows for n in r["frames_ns"]]
    med, tail = BUDGETS[name]
    p95 = distribution(values)["p95_ns"]
    if statistics.median(values) > med * 1e6 or (p95 is not None and p95 > tail * 1e6):
        return "review"
    return "median only" if p95 is None else "within"


def collect(run: Callable[[], Trace], samples: int, memory: bool) -> Series:
    warm = run()
    rows: list[Sample] = []
    for _ in range(samples):
        result = run()
        if result.final != warm.final or result.events != warm.events:
            raise ValueError("non-repeatable trace")
        rows.append({"frames_ns": list(result.frames_ns), "output_bytes": result.output_bytes})
    return {"events": warm.events, "samples": rows, "peak_bytes": allocations(run) if memory else None}


def report(config: Config, names: list[str], samples: int, memory: bool) -> dict[str, object]:
    cases = prepare_traces(config)
    if len(names) != len(set(names)) or not set(names) <= cases.keys():
        raise ValueError("expected distinct cases from " + ", ".join(cases))
    data = metadata(config)
    summaries: dict[str, dict[str, object]] = {}
    data.update(
        schema=2,
        review_sha256=fingerprint(Path(review_main.__file__).parent),
        settings={"samples": samples, "memory": memory},
    )
    traces: dict[str, Series] = {}
    print("case          events draws  first ms  drain ms  frame ms    p95    p99   >16ms   bytes  budget")
    for name in names or cases:
        series = traces[name] = collect(cases[name], samples, memory)
        rows = series["samples"]
        frames = distribution([t for row in rows for t in row["frames_ns"]])

        def ms(value: float | None) -> str:
            return "-" if value is None else f"{value / 1e6:.2f}"

        summary = summaries[name] = summarize(series)
        summary["budget"] = budget(name, config, rows)
        print(
            f"{name:14}{series['events']:6} {summary['draws']:5} "
            f"{ms(statistics.median(r['frames_ns'][0] for r in rows)):>9} "
            f"{ms(statistics.median(sum(r['frames_ns']) for r in rows)):>9} "
            f"{ms(frames['median_ns']):>9} {ms(frames['p95_ns']):>6} {ms(frames['p99_ns']):>6} "
            f"{summary['over_16ms']:7.1%} {summary['bytes']:7}  {summary['budget']}",
            flush=True,
        )
    data.update(traces=traces, summary=summaries)
    return data


def severity(before: list[int], after: list[int]) -> str:
    a, b = statistics.median(before), statistics.median(after)
    noise = max(statistics.median(abs(t - center) for t in values) for values, center in ((before, a), (after, b)))
    if b - a < max(500_000, 3 * noise):
        return "ok"
    return "repeat" if b >= 1.3 * a else "warn" if b >= 1.2 * a else "watch" if b >= 1.1 * a else "ok"


def compare_traces(before: Path, after: Path) -> None:
    def load(path: Path) -> Document:
        doc: Document = json.loads(path.read_text(encoding="utf-8"))
        if doc["schema"] != 2 or not doc["traces"]:
            raise ValueError("expected replay report")
        for series in doc["traces"].values():
            if len(series["samples"]) != doc["settings"]["samples"] or any(
                not s["frames_ns"] for s in series["samples"]
            ):
                raise ValueError("incomplete replay report")
            summarize(series)
        return doc

    a, b = load(before), load(after)
    if (
        a["config"] != b["config"]
        or a["environment"] != b["environment"]
        or a["settings"] != b["settings"]
        or a["suite_sha256"] != b["suite_sha256"]
        or a["traces"].keys() != b["traces"].keys()
    ):
        raise ValueError("replay workloads or environments differ")
    print("case          drain before → after ms    change   verdict   draws Δ  bytes Δ   frame p95 Δ")
    for name, left in a["traces"].items():
        right = b["traces"][name]
        if left["events"] != right["events"]:
            raise ValueError("event counts differ")
        x, y = ([sum(s["frames_ns"]) for s in series["samples"]] for series in (left, right))
        old, new = statistics.median(x), statistics.median(y)
        draws, output = (
            statistics.median(values(r) for r in right["samples"])
            - statistics.median(values(r) for r in left["samples"])
            for values in (draw_count, byte_count)
        )
        p, q = (
            distribution([t for r in series["samples"] for t in r["frames_ns"]])["p95_ns"] for series in (left, right)
        )
        tail = "-" if p is None or q is None else f"{q / p - 1:+.1%}"
        print(
            f"{name:14}{old / 1e6:11.2f} → {new / 1e6:8.2f} {new / old - 1:9.1%} {severity(x, y):>9} {draws:+9} {output:+8} {tail:>13}"
        )


def draw_count(row: Sample) -> int:
    return len(row["frames_ns"])


def byte_count(row: Sample) -> int:
    return row["output_bytes"]
