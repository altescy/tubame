# Tubame

Tubame is a functional terminal UI framework for Python 3.13+. Its design combines
the Elm Architecture's explicit state transitions with SwiftUI-style view
composition. The same application can run inside a command-line workflow or on
the full screen. The runtime uses only the Python standard library.

## Try it locally

Use a UTF-8 terminal on macOS or Linux. From a checkout with [uv](https://docs.astral.sh/uv/):

```sh
uv sync --frozen
uv run --frozen python examples/dashboard.py .
uv run --frozen python examples/outline.py --full README.md
uv run --frozen python examples/csv_viewer.py examples/cities.csv
uv run --frozen python examples/monitor.py .
uv run --frozen python examples/log_watch.py examples/sample.log.txt
uv run --frozen python examples/counter.py
uv run --frozen python examples/file_picker.py src
```

The [storage dashboard](examples/README.md#storage-dashboard) shows disk usage
and large files. Try `--light` or `--mono`, then press Enter to refresh.

The [file picker](examples/README.md#file-picker) filters and selects files
across pages. It can write NUL-delimited paths to a pipe while keeping the UI
on the terminal. Use `--full` to switch to the alternate screen.

Tubame targets xterm-compatible terminals and adapts to live size changes.
`FullScreen()` fills every cell and restores the shell on exit. `Inline()`
adapts to changing content, including asynchronous results. Use `Inline(max_height=12)`
to cap growth or `Inline(height=12)` to request a fixed viewport. Shrinking
clears unused lines. Inline drawing pauses during resize bursts. Terminal
reflow may move earlier inline output into scrollback before a resize is reported.
Text width uses the Unicode data in Python. Complex emoji and terminal-specific
width settings can produce different results.

## A counter that returns its result

```python
from dataclasses import dataclass, replace
from typing import assert_never

from tubame import App, Button, Done, HStack, Inline, Text, Transition, View, none


@dataclass(frozen=True)
class Model:
    count: int = 0


@dataclass(frozen=True)
class Increment:
    pass


@dataclass(frozen=True)
class Accept:
    pass


type Msg = Increment | Accept


def view(model: Model) -> View[Msg]:
    return HStack(
        Text(f"Count: {model.count}"),
        Button("inc", "+", on_press=Increment()),
        Button("ok", "OK", on_press=Accept()),
        gap=1,
    )


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Increment():
            return replace(model, count=model.count + 1), none()
        case Accept():
            return Done(model)
        case _:
            assert_never(msg)


app = App(initial=Model(), view=view, update=update)

if __name__ == "__main__":
    result = app.run(Inline(keep=False))
    print(f"Accepted: {result.count}")
```

Press Enter to increment, Tab to move to **OK**, then Enter to finish.
`Inline(keep=False)` clears the reserved rows before the caller prints the
result. To use the alternate screen, import `FullScreen` and pass `FullScreen()`
to `run`. Inside an event loop, use `await app.run_async(mode)`.

## Keyboard, focus and pointer input

```python
from tubame import Button, FocusGroup, Key, KeyCode, ScrollView, TextField, VStack

query = TextField("query", "", on_change=lambda text: ("search", text))
results = VStack(
    *(Button(str(i), name, on_press=("open", name))
      for i, name in enumerate(("README.md", "LICENSE")))
)
panel = VStack(
    query,
    FocusGroup("results", ScrollView(results, height=5)),
).bind(Key(KeyCode.ESCAPE), ("cancel", ""))
```

Tab and Shift+Tab traverse controls. Arrow keys move within a group; a
focused field handles Left and Right first. Use `state.focused("results", "1")`
to select a control in a test. Pass `FullScreen(mouse=True)` to activate
buttons by clicking. The [outline browser](examples/README.md#markdown-outline)
combines editing, modal focus, scrolling and shortcuts.

## Subscriptions and cancellation

A subscription describes work that lives as long as the model requests it.
This example counts three one-second ticks and exits:

```python
from tubame import App, Done, Inline, Text, Transition, every, none

def update(count: int, tick: int) -> Transition[int, int]:
    count += tick
    return Done(count) if count == 3 else (count, none())

clock = App(
    initial=0,
    view=lambda count: Text(f"Elapsed ticks: {count}"),
    update=update,
    subscriptions=lambda _: (every("clock", 1.0, 1),),
)

if __name__ == "__main__":
    clock.run(Inline())
```

Use `stream("feed", start, revision=topic)` for an async iterator. The
same key and revision keep the original source and mapper. Return `()`
to stop it. For finite work, `task(fetch, key="search")` replaces an
earlier search and `cancel("search")` stops it. See the
[subscription contract](docs/specification.md#subscriptions) and the
[system monitor](examples/README.md#system-monitor).

## Components

Use `Checkbox`, `Switch`, `RadioGroup`, `Select`, `Tabs` and `TextArea`
for controlled input. `ListView`, `Table` and `Tree` preserve focus by key.
Set `height` to limit body lines and let Tubame skip off-screen content and layout
when the available width and visible rows determine the viewport.
All three use the same `PressableRows` primitive available to custom views.
Keep row and cell builders pure: projection can skip them or call them repeatedly.
`Dialog` and `Alert` use the same focus and message routing as other views.
See the [component contract](docs/specification.md#9-components) and the
[CSV viewer](examples/README.md#csv-viewer) for a working application.

A custom control can use the same public API as the built-in components:

```python
from typing import Never
from tubame import Key, KeyCode, Pressable, Text, View

def rating(value: int) -> View[int]:
    def display(active: bool) -> View[Never]:
        stars = "*" * value + "." * (5 - value)
        return Text(("> " if active else "  ") + stars)

    return (
        Pressable("rating", display, on_press=(value + 1) % 6)
        .bind(Key(KeyCode.LEFT), max(0, value - 1))
        .bind(Key(KeyCode.RIGHT), min(5, value + 1))
    )
```

The application supplies a rating from zero to five. Enter, Space or a
click cycles the value. Use `.map(RatingChanged)` to wrap the proposed
integer in an application message.

For a custom list with one activation target per item, `PressableRows`
indexes the keys up front. The builder controls both focus states:

```python
from tubame import FocusGroup, PressableRows, ScrollView, Text, View

def files(names: tuple[str, ...]) -> View[str]:
    rows = PressableRows(
        names,
        key=str,
        content=lambda name, active: Text(("> " if active else "  ") + name).expand(),
        on_press=str,
    )
    return FocusGroup("files", ScrollView(rows, height=8))
```

Use unique, nonempty names in this example. Enter, Space or a primary
click sends the chosen name. See the [checklist](examples/README.md#checklist)
for per-item key bindings, expandable notes and reordering. Use `ForEach`
for items containing several controls.

## Advanced content

```python
from tubame import Code, JSON, Markdown, RichText, Sparkline, Style, Text, VStack

title = RichText("Build: passed").styled(Style(bold=True), 7)
report = VStack(
    Text(title),
    Markdown("## Summary\n- **Tests** passed\n- No warnings"),
    Code("def answer():\n    return 42", language="python", line_numbers=True),
    JSON({"passed": True, "retries": 0}),
    Sparkline([2, 5, 3, 8, 6, 9]),
)
```

`Pretty` formats Python objects. `Link` emits an HTTP(S) hyperlink on
compatible terminals. `Markdown` supports a small subset of syntax.
Pass `parser=` or `Code(highlighter=...)` to integrate a custom parser or
lexer. See the [content API](docs/specification.md#10-advanced-content).
The [log watcher](examples/README.md#log-watch) combines `LogView`,
`BarChart`, `Sparkline` and `Spinner` with a file subscription.

## Responsive layout

```python
from tubame import Alignment, Grid, Overlay, Panel, Text

summary = Grid(
    Panel(Text("12 passed").expand(alignment=Alignment.center), title="Tests"),
    Panel(Overlay(Text("Build").expand(), Text("OK"), alignment=Alignment.trailing)),
    min_width=28,
    gap=1,
)
```

The panels share one row at 57 usable columns and stack below that width.
`Grid(columns=2)` requests a fixed count. `frame` accepts minimum and maximum
dimensions. `ZStack` sizes itself to the largest layers, while `Overlay`
keeps the base size. See the [layout contract](docs/specification.md#alignment-flexible-sizes-and-composition).

## Styles and snapshots

A `Style` describes local overrides. Colors can be literal or selected from a
theme. A `Span` overrides its parent for just part of a line. For example:

```python
from tubame import Badge, HStack, Palette, Panel, ProgressBar, Spacer, Span, Style, Text, VStack

card = Panel(
    VStack(
        HStack(Text("Build ", Span("#42", Style(bold=True))), Spacer(), Badge("RUNNING")),
        ProgressBar(0.65, color=Palette.success),
    ),
    title="Pipeline",
).background(Palette.surface)
```

Use `state.cells(size)` to inspect resolved colors and attributes, or
`state.lines(size)` for plain text. The [style contract](docs/specification.md#7-styles-snapshots-and-output)
describes inheritance, borders, color reduction and `NO_COLOR`.

## Performance and compatibility in v0.8 (unreleased)

For a large `Table`, `ListView` or `Tree`, use stable keys and set a body
`height`. Tubame can then build just the candidate rows and reuse eligible
measurements on later draws. Keep row and column builders pure. Earlier
versions called them at construction; a builder can now run repeatedly or
be skipped. Validate input before constructing the view.

- Each collection builds a key index up front and shares one input handler
  across its rows. Construction still scales with the number of items.
  Trees validate even collapsed descendants. Natural-width requests can
  require all rows. Filter or page large data sets when appropriate.
- A list inside an `HStack` can require a scan for the widest row. For a
  flexible pane beside a short label, use `HStack(rows.expand(), Text("|"))`.
  When that pane alone grows and the other children fit without shrinking,
  Tubame can often assign the remaining width without scanning the list.
  Use `rows.frame(max_width=40)` for a pane of up to 40 columns, or
  `Grid(rows, details, columns=2)` for equal panes in a bounded parent.
  Keep natural sizing when the widest row should determine the pane width.
  A table or custom grid list can measure eligible rows in batches, but
  finding the exact width still takes time proportional to the row count.
- Use `LogView(entries, limit=200)` to bound the number of entries laid out.
  Bound the history in the model as well. `height` controls visible lines.
  Code highlighting and Markdown parsing process the entire supplied source.
- Both terminal modes can update just the changed intervals of a row.
  This preserves snapshots and focus behavior, including wide glyphs,
  styling and links. Terminal output bytes can differ between versions.

See the [benchmark guide](benchmarks/README.md) to measure your workload.
The [collection contract](docs/specification.md#9-components) covers
projection, input registration and fallback behavior.

## Project documents

- [v0.8 specification](docs/specification.md): public API and observable behavior.
- [Implementation plan](docs/implementation.md): module boundaries, decisions,
  milestones and acceptance tests.
- [Contributing](CONTRIBUTING.md): language, coding, typing and verification rules.

The specification is the source of truth for v0.8. Experiments in `reports/`
and `research_notes/` are working records, separate from the package.
