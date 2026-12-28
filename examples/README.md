# Examples

Run these commands from the checkout after `uv sync --frozen`. Each script
uses only the public `tubame` API and the Python standard library. The
[integration tests](../tests/integration/) cover the examples.

## Counter

```sh
uv run --frozen python examples/counter.py
```

Start here for the smallest complete application. Press Enter to increment,
Tab to move focus and Enter to accept the result. Compare
[counter.py](counter.py) with the [headless test](../tests/integration/test_headless.py)
to see the same transitions without a terminal.

## Checklist

```sh
uv run --frozen python examples/checklist.py
```

[Checklist](checklist.py) keeps each task's ID stable as rows change
height or reverse order. Move with Up/Down, toggle with Space or Enter,
and press Right/Left to show or hide a task's note. On tasks without
notes, those arrows retain normal focus movement. Press `r` to reverse
the order and `q` to finish. The model holds all changes in memory.
The [headless test](../tests/integration/test_checklist.py) also exercises
clicks on expanded notes and scrolling with a wheel.

## File picker

[File picker](file_picker.py) selects regular files under a directory for
use by another program. It never changes the files it indexes. The picker
reads keys from stdin and draws on stderr, leaving stdout for the result.
Both stdin and stderr must be attached to the same terminal.

```sh
uv run --frozen python examples/file_picker.py src
uv run --frozen python examples/file_picker.py --full --hidden --limit 2000 .
uv run --frozen python examples/file_picker.py --print0 src | python -c \
  'import sys; print("Files selected:", sys.stdin.buffer.read().count(b"\0"))'
```

1. Type space-separated search terms. Every term must occur in the relative
   path, in any order, ignoring case. Backspace removes one code point.
2. Press Tab to move forward through the results and actions. Space or Enter
   activates a focused button. A space in the search field adds a search term.
3. Toggle individual files, or use **Add matches** to add all filtered files
   across pages. Filters and page changes preserve the selection. **Clear all**
   also clears hidden selections.
4. Choose **Accept** to emit the selection, or **Cancel** to discard it.
   Ctrl+C interrupts the session.

Results are absolute paths in index order. The default delimiter is LF.
Use `--print0` for machine-readable output when file names can contain line
breaks. The tool refuses ambiguous line-based output and refuses to write
paths containing terminal controls directly to a terminal. Visible labels
escape nonprinting characters without altering the paths returned to a pipe.

| Status | Meaning |
| --- | --- |
| 0 | At least one file accepted |
| 1 | Cancelled, no regular files found, or empty selection |
| 2 | Invalid arguments, terminal, indexing or output error |
| 130 | Keyboard interrupt |

The initial scan is synchronous. The default cap is 10,000 files. Choose a
smaller root for very large or remote trees. Hidden entries are skipped by
default. The scan skips symbolic links and reports inaccessible directories.
The index is a snapshot; a file can move or disappear before another program
opens it.

## Storage dashboard

[Dashboard](dashboard.py) shows file system capacity and the five largest
regular files directly inside a directory. It reads metadata only. The totals
cover the entire file system; the ranking covers the specified directory only.
Symbolic links and subdirectories are excluded. Inaccessible entries are counted
as skipped.

```sh
uv run --frozen python examples/dashboard.py .
uv run --frozen python examples/dashboard.py --full --light src/tubame
uv run --frozen python examples/dashboard.py --mono examples
```

The initial reading is synchronous. Press Enter on **Refresh** to request a new
reading through `attempt` and `asyncio.to_thread`. A busy dashboard ignores
duplicate refreshes. If a read fails, the last successful snapshot stays on
screen with a **STALE** label. Press Tab then Enter to close. Inline mode leaves
the final display in the terminal; full-screen mode restores the previous screen.

Resize the terminal to switch between stacked and side-by-side panels. The
second column appears at 77 columns in full-screen mode or 78 inline. The inline
view clears briefly while resizing and redraws after 300 ms of stable dimensions.
Full-screen mode redraws immediately and fills the terminal background.

The dashboard combines styled spans, a themed badge, titled panels and a
width-dependent progress bar. Use `--light` for a light background or `--mono`
to suppress styles. The labels and fill patterns remain meaningful without
color. Use a local directory for predictable refresh times: cancelling a Python
task cannot interrupt a file system call already running on a worker thread.

## Markdown outline

[Outline](outline.py) indexes Markdown ATX headings in a UTF-8 file. It skips
fenced code blocks. The index is a lightweight line scanner, without full
CommonMark parsing. The example reads the file once and never modifies it.

```sh
uv run --frozen python examples/outline.py docs/specification.md
uv run --frozen python examples/outline.py --full README.md
```

Type a substring to filter titles. Use Left, Right, Home, End, Backspace
and Delete to edit. Tab and Shift+Tab cycle through matches and the search
field. Enter in the field opens the first match. Enter on a result or a
primary click in full-screen mode opens that section. The preview shows
up to six source lines, clipped to one row each. Up and Down move the
preview by a source line. Press `m` to toggle Markdown rendering of the
current six-line excerpt. Fences outside the excerpt are not parsed. Escape closes the preview and restores focus;
press Escape in the main view to quit.

## CSV viewer

[CSV viewer](csv_viewer.py) reads a small UTF-8 CSV with nonempty column
names and a consistent field count. Try the [sample data](cities.csv):

```sh
uv run --frozen python examples/csv_viewer.py examples/cities.csv
uv run --frozen python examples/csv_viewer.py --full examples/cities.csv
```

Type to filter across all fields. Tab to the sort column, use Left or Right
to change it, then Tab and Space to reverse the order. Sorting compares
case-folded strings, including numeric fields. Move through the table with
Up and Down. Enter or a full-screen click opens a record. Up and Down
switch fields; Page Up and Page Down scroll a long value. Escape closes
the dialog and restores the row. Escape in the main view exits.

The example reads the whole file into memory and never writes to it.
The table clips each field to one line. Use the detail dialog for wrapped
or multiline fields. Record numbers count data records, skipping blank lines.

## System monitor

[Monitor](monitor.py) watches host CPU activity, free RAM and free space on
the filesystem containing the given path. The default path is the current
directory. The first sample establishes a baseline for CPU deltas.

```sh
uv run --frozen python examples/monitor.py .
uv run --frozen python examples/monitor.py --full /
```

The inline monitor grows from six loading rows to twelve rows when the
first sample arrives. Allow at least 12 terminal rows and 24 columns for the display.
Narrow layouts show free percentages when the GiB figures do not fit.

Press Space to pause or resume, `s` to cycle through 1, 2 and 0.5 second
delays, and `q` or Escape to exit. Changing speed restarts sampling. CPU
percentages cover the interval since the previous successful reading,
including a pause. A failed reading displays an error and sampling retries.

Linux uses `/proc/stat` and `/proc/meminfo`; macOS uses Mach host statistics
through standard-library `ctypes`. Free RAM counts free pages and excludes
reclaimable caches. Linux CPU time excludes idle and I/O wait from busy
time. Container readings may describe the host rather than container limits.
Disk space comes from `shutil.disk_usage`. Measurements run in a worker
thread. A slow filesystem call can finish after the UI stops sampling.

## Log watch

[Log watch](log_watch.py) follows a local UTF-8 regular file. Try the
[sample log](sample.log.txt), or point it at a log your application writes:

```sh
uv run --frozen python examples/log_watch.py examples/sample.log.txt
uv run --frozen python examples/log_watch.py --full /path/to/app.log
```

Press Space to pause or resume, `f` to show warnings and errors only,
`?` to toggle formatted help and `q` or Escape to quit. The display uses
15 rows. The spinner advances on successful polls. The bar chart counts
the most recent 200 complete records, including filtered records. The
sparkline shows new records per poll over the last 60 polls. The first
matching severity word determines the record category.

The watcher polls about twice per second. It reads at most the last 64 KiB
of new data per poll, discarding a partial oldest record and waiting for
LF before displaying the newest. Larger bursts can lose lines. Invalid
UTF-8 is replaced. A new file identity or a size below the last cursor
resets history. A truncate and rewrite between polls can go undetected.
Missing files are retried. This is a read-only display for local logs.
