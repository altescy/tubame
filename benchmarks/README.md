# Benchmarking Tubame

Run from the checkout root with the locked Python environment. These developer
tools use the standard library and the local Tubame installation. They do
not open a terminal or read user data.

```sh
uv sync --frozen
export PYTHONHASHSEED=0
uv run --frozen python -m benchmarks list
uv run --frozen python -m benchmarks run --memory --output .benchmarks/before.json
# Apply a candidate change to src/tubame, then repeat on the same machine.
uv run --frozen python -m benchmarks run --memory --output .benchmarks/after.json
uv run --frozen python -m benchmarks compare .benchmarks/before.json .benchmarks/after.json
```

Use fresh output paths on every run. Local `.benchmarks/` files are ignored.
Keep the machine idle, power mode stable and interpreter identical. Repeat
each variant in separate processes, alternating order to check drift. Compare
changes against both within-run MAD and variation across runs. CI runs
[contract tests](../tests/integration/test_benchmarks.py) without speed limits.

## Workloads

Select cases by name. Width and height default to 80 and 24 cells (minimum
8 and 3). Items default to 100 (minimum 1). Vary one dimension at a time:

```sh
for n in 100 1000; do
  uv run --frozen python -m benchmarks run render.list render.table render.tree render.log input.tab \
    --items "$n" --samples 5 --memory --output ".benchmarks/rows-$n.json"
done
uv run --frozen python -m benchmarks run diff.equal diff.sparse diff.dense --width 160 --height 48
```

| Cases | One operation |
| --- | --- |
| `wrap.*` | Wrap a screen-sized string of ASCII or mixed-width Unicode. |
| `layout.grid`, `render.grid` | Solve a projected grid, or take a full snapshot from a prepared state. |
| `render.styled` | Snapshot styled Unicode runs with links. |
| `content.*` | Parse or highlight `items` snippets, construct the view and snapshot it. |
| `diff.*` | Compare two prepared frames and encode UTF-8 output. Sparse changes one cell; dense changes one cell per row. |
| `inline.cycle` | Write a grow/shrink/regrow sequence to a memory sink and leave the screen. |
| `build.list` | Construct a view for `items` records. |
| `render.list`, `render.table`, `render.tree`, `render.log` | Snapshot a prepared collection of `items` records with focus or scroll at the end. |
| `input.hit`, `input.tab` | Hit-test the list or route one Tab starting at the last item. |
| `input.decode` | Decode `items` groups of three events from a single byte buffer. |
| `fresh.*`, `session.*` | Draw a pair of table frames with independent snapshots or the live renderer. |
| `events.*` | Start an event loop, deliver `items` stream messages through the driver and shut down. The render variant takes snapshots on draw. |

These cases isolate framework work. Terminal transport, emulator painting
and real input latency require separate measurements. The suite imports
internal modules to exercise specific phases. Keep those imports in
[cases.py](cases.py) and each operation repeatable from equivalent inputs.

### Incremental layout pairs

```sh
PYTHONHASHSEED=0 uv run --frozen python -m benchmarks run \
  fresh.edit session.edit fresh.scroll session.scroll fresh.resize session.resize \
  --items 1000 --memory
```

One operation draws **two frames**, switching to a variant and back to the
original. Divide median and MAD by two for average time per frame. Peak
allocation covers the pair; do not divide it. `fresh.*` uses independent
filled `State.cells` snapshots. `session.*` uses the internal live renderer
without terminal I/O. Both use the same 3-column table, focused at the end.

- `cold`: start a new renderer for each session draw.
- `same`: alternate independently built but visually equal tables.
- `edit`: change the penultimate label. `rebuild` also constructs the table,
  routes, app and focused state inside each timed draw.
- `scroll`: move the focus up one row and back.
- `resize`: narrow the width by eight columns (minimum one) and restore it.
- `dense`: replace all labels and restore them.

Use multiple records and enough width to see the labels. Warm memory
measurements exclude any boxes already retained at the start of tracing.
Compare fresh and session medians within a run. `compare` expects identical
case names and order across runs. Adding cases changes the suite fingerprint.

## Reading results

After one warm-up, calibration increases loops toward `--target-ms 50` per
batch (at most one million loops). The runner collects garbage before each
of `--samples 7` timed batches and leaves normal GC enabled during execution.
The median and median absolute deviation (MAD) describe per-operation
batch averages measured by `perf_counter_ns`. Output bytes count the warm
operation for byte-producing cases, including escape sequences.

JSON contains raw batch durations, loop counts, summaries, UTC timestamp,
environment, settings, version and separate SHA-256 fingerprints of package
and benchmark Python files. Comparison recomputes medians from raw samples.
Positive time changes mean slower operations; byte changes are absolute
differences. A dash indicates an unavailable metric. Comparison requires
matching recorded environments, benchmark sources, ordered cases, dimensions
and settings. It permits package changes. Metadata cannot detect every host
difference or background load. Inspect scaling across sizes separately.

## Profiling

```sh
uv run --frozen python -m benchmarks profile render.table --items 1000 \
  --iterations 3 --out-dir .benchmarks/table-1000
uv run --frozen python -m pstats .benchmarks/table-1000/cpu.prof
```

`cpu.txt` ranks cumulative and self time separately. In `pstats`, try
`sort cumulative`, `stats 20`, `quit`. Use profiles to locate costs;
instrumentation affects timings. Only load trusted profile files.
`metadata.json` records the configuration. A separate `tracemalloc` pass
measures one warm operation, as with `run --memory`. `memory.txt` shows peak
traced bytes and the largest live allocation sites at return, with the
result retained. Fixture setup is excluded. Freed temporaries can contribute
to the peak without appearing in the snapshot. Process RSS and native
allocations outside Python's tracing hooks are outside this measurement.
Profile files can contain local paths.
