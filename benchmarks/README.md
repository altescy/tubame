# Benchmarking Tubame

Run from the checkout root with the locked Python environment. These developer
tools use the standard library and the local Tubame installation. The terminal probes open private sessions. Workloads use synthetic data.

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
[contract tests](../tests/benchmarks/test_benchmarks.py) without speed limits.

## Live interaction regression checks

Use `replay` for user actions. `session.scroll` measures two table draws
with a focus change. It skips pointer routing, queueing and ANSI generation.
A fast result there can coexist with a slow wheel handler.

```sh
export PYTHONHASHSEED=0
uv run --frozen python -m benchmarks replay wheel files burst keyboard typing --samples 20
uv run --frozen python -m benchmarks replay --samples 20 --memory --output .benchmarks/base.json
# Change the package, keeping the benchmark code fixed.
uv run --frozen python -m benchmarks replay --samples 20 --memory --output .benchmarks/head.json
uv run --frozen python -m benchmarks compare-replay .benchmarks/base.json .benchmarks/head.json
```

The default fixture has 1,000 files with five hunks each. File names
contain wide characters. The first patch per file has 512 lines including
wrapped text; the other four have 20 each. Text tuples are shared. No Git
scan or progress file is involved. `--items` means files and must be at
least `height + 24`. Minimum size is 64×16. The [Review workload](review/) uses synthetic snapshots and performs no Git I/O.
Below 88 columns Review hides
the file list, so its three scenarios are omitted.

| Trace | Buffered operations |
| --- | --- |
| `wheel`, `files` | One wheel step on the patch or the file list. |
| `burst`, `reverse` | 30 steps down, or 20 down and 10 up. |
| `select`, `click` | Click a visible file directly or after six wheel steps. |
| `keyboard`, `typing` | Eight `j` keys, or open search and type `module0`. |
| `paste`, `modal` | Open search and paste 768 characters, or open and close help. |
| `resize` | Alternate two viewport sizes four times with a full redraw. |
| `workflow` | Scroll down and back, advance, search, accept, resize and open and close help. |
| `stream` | A separate progress application receives 30 async deliveries. |
| `panes-key`, `panes-wheel` | Rebuild two interactive panes after one key or one wheel step over the preview. |
| `panes-small` | Run the same key operation with eight rows per pane. |

The pane fixture uses `--items` targets per pane, 40 priority bindings
and an independent wheel binding on each pane. A key advances the preview
by one line and a wheel step by three. Both scroll views declare a height
of 512 with focus following disabled. The layout probes two rows before
assigning the terminal height. Tests count row builders separately from
timing, checking that overlapping probes build each visible row once.
This fixture has no dependency on an external client or Git repository.

One warm-up precedes independent sessions. The end-of-input sentinel
releases its exception traceback after each replay. Older harnesses could
retain a finished session until cyclic GC, inflating later tail latencies.
Use the same harness on both checkouts; leave the interpreter GC settings
unchanged. Input is already decoded and
queued before the first draw. Timing starts after the initial frame and
ends when the last draw has produced UTF-8 ANSI output. The driver, view
updates, live layout, hit tests, frame differences and encoding all run.
`first` is time to the first draw. `drain` is total time through the last
draw. `frame` measures intervals between draws, including input handling.
A draw can consume multiple events or emit zero bytes. These intervals
describe uninterrupted work under load. They exclude terminal transport,
device delays, startup, cleanup and time between human inputs.

Schema 2 stores every interval in nanoseconds, event and byte counts,
package and Review fingerprints and summaries. Each distribution includes
median, MAD, maximum and nearest-rank p95/p99 with at least 20/100 observations
respectively. Pooled frames in one trace can be correlated. The slow fraction
counts intervals over 16 ms. `--memory` traces a separate session including
initial rendering, excluding fixture construction. `compare-replay` computes
changes from raw samples on compatible hosts. A median drain increase of
at least 0.5 ms and three times the larger MAD earns `watch` at 10%, `warn`
at 20% or `repeat` at 30%. Inspect p95 changes, draw counts and bytes too.
Repeat suspicious results in reverse order on an idle host.

### Initial targets at 120×40 with 1,000 files

| Measure | Median | p95 |
| --- | ---: | ---: |
| Keyboard movement per draw | 5 ms | 10 ms |
| File selection, wheel or search input per draw | 8 ms | 16 ms |
| Modal transition per draw | 16 ms | 33 ms |
| Resize per draw | 33 ms | 50 ms |
| Entire 30-step downward burst | 50 ms | 100 ms |

`review` flags a missed target. `median only` means too few observations
for the tail. These targets guide investigation. Correctness tests enforce
bounded projection, cache reuse, event ordering and final screen contents
without speed thresholds.

### Long sessions and terminal probes

```sh
uv run --frozen python -m benchmarks soak --steps 2000 --output .benchmarks/soak.json
uv run --frozen python -m benchmarks terminal pty --samples 5
uv run --frozen python -m benchmarks terminal tmux --samples 5
uv run --frozen python -m benchmarks terminal cadence --samples 40 --output .benchmarks/cadence.json
```

`soak` walks one live lazy stack (default one million items), reversing
at boundaries. Schema 4 records cumulative builder calls, cache entries,
live traced bytes after collection and peak bytes. Tracing starts after
the first draw. Look for sustained growth after warm-up. Counters and
checkpoint records themselves use memory. Run without tracing for latency.

`terminal cadence` runs the two-pane fixture at 120×40 with 1,000 rows per
pane in one private PTY. It rotates four cases: `key-next`, `key-idle`,
`wheel-next` and `wheel-idle`. After one warm-up per case, `--samples` is
the count per case. Send the next event immediately after the previous
frame or after 40 ms of idle time. Check the expected preview marker and
frame terminator before continuing. Schema 5 stores first-byte and complete
frame times from input write, byte and frame counts, and completion
distributions. The idle delay is outside the timed interval.

`terminal pty` and `terminal tmux` start a million-row app at 120×40. After a
ready frame they send 30 SGR wheel steps. The last visible row must reach
the expected marker. Schema 3 records observed completion times. PTY also
records first-byte latency, output bytes and frame terminators. tmux includes
the cost of sending keys and capturing the pane with subprocesses. Neither
measures physical display latency. Run these probes only on POSIX with
a private PTY available; the tmux variant needs the executable.

### Automation

The [performance workflow](../.github/workflows/performance.yml) runs a
candidate and a compatible PR base with the candidate harness on the same
Linux runner. It compares replay traces and `build.bindings` with 1,000
items and saves 40 candidate PTY samples per cadence case in `cadence.json`.
A base predating the Core/Builtin import paths gets a candidate-only report. The
weekly and manual jobs also collect 100 traces per case at 80×24, 120×40,
160×50 and 240×80, plus memory checkpoints and terminal probes. Download
the per-interpreter artifacts from Actions (up to 90 days). Keep the commit
and environment metadata with results. Cross-runner trends are exploratory.
Timing changes are advisory; a broken benchmark still fails the job.

## Workloads

Select cases by name. Width and height default to 80 and 24 cells (minimum
8 and 3). Items default to 100 (minimum 1). Vary one dimension at a time:

```sh
for n in 100 1000; do
  uv run --frozen python -m benchmarks run render.list render.table render.tree build.log render.log input.tab \
    --items "$n" --samples 5 --memory --output ".benchmarks/rows-$n.json"
done
uv run --frozen python -m benchmarks run diff.equal diff.sparse diff.dense --width 160 --height 48
```

| Cases | One operation |
| --- | --- |
| `wrap.*` | Wrap ASCII, Japanese status messages with numbered paths, or mixed-width text with combining marks. |
| `layout.grid`, `render.grid` | Solve a projected grid, or take a full snapshot from a prepared state. |
| `render.styled` | Snapshot styled Unicode runs with links. |
| `content.*` | Parse or highlight `items` snippets, construct the view and snapshot it. |
| `diff.*` | Compare two prepared frames and encode UTF-8 output. Sparse changes one cell; dense changes one cell per row. |
| `inline.cycle` | Write a grow/shrink/regrow sequence to a memory sink and leave the screen. |
| `build.list`, `build.log` | Construct a view for `items` existing records, including the log width index. |
| `build.bindings` | Construct the two interactive panes and chain 40 key bindings without drawing. |
| `render.list`, `render.table`, `render.tree`, `render.log` | Snapshot a prepared collection of `items` records with focus or scroll at the end. |
| `input.hit`, `input.tab` | Hit-test the list or route one Tab starting at the last item. |
| `input.decode` | Decode `items` groups of three events from a single byte buffer. |
| `fresh.*`, `session.*` | Draw a pair of frames with independent snapshots or the live renderer. |
| `events.*` | Start an event loop, deliver `items` stream messages through the driver and shut down. The render variant takes snapshots on draw. |

These microbenchmarks isolate framework work. Terminal transport, emulator painting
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
without terminal I/O. Both use the same 3-column table, focused at the end,
except for the `subtree` workload.

- `cold`: start a new renderer for each session draw.
- `same`: alternate independently built but visually equal tables.
- `edit`: change the penultimate label. `rebuild` also constructs the table,
  routes, app and focused state inside each timed draw.
- `scroll`: move the focus up one row and back.
- `resize`: narrow the width by eight columns (minimum one) and restore it.
- `dense`: replace all labels and restore them.
- `subtree`: change a one-line header above a panel of up to `height - 1`
  rows. Both states are built independently before timing. The labels, wide
  characters, spacing and expansion in the panel are identical.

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
