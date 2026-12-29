# Tubame

Tubame is a functional terminal UI framework for Python 3.13+. Its design combines
the Elm Architecture's explicit state transitions with SwiftUI-style view
composition. The same application can run inside a command-line workflow or on
the full screen. The runtime uses only the Python standard library.

## Start with the package

Already have a wheel or source distribution? Install it in a Python 3.13+
virtual environment with `python -m pip install /path/to/archive` (use the
actual `.whl` or `.tar.gz` path). Follow the [standalone counter and test](docs/package.md).
The examples and locked development environment below require a checkout.

## Try it locally

Use a UTF-8 terminal on macOS or Linux. From a checkout with [uv](https://docs.astral.sh/uv/):

```sh
uv sync --frozen
uv run --frozen python -m examples.gallery
uv run --frozen python -m examples.counter
uv run --frozen python -m examples.review
```

Start with the [Gallery](examples/gallery/README.md). Press Down and Enter
to advance the trip and see two panels update together. Ctrl+N switches
pages, Ctrl+G shows the current page's source and Ctrl+T switches themes.
Choose **Preferences** to compare focus, selection and spacing. Ctrl+K
toggles compact controls. Escape exits.

Read [Counter](examples/counter/README.md) for the update loop.
Use [Review](examples/review/README.md) to inspect local Git changes.
Press Space to check a hunk, `f` to flag it, `r` to reload after editing,
and `q` to save progress. Add `--staged` for a pre-commit pass.
See the [examples index](examples/README.md) for controls and source links.

Tubame targets xterm-compatible terminals and adapts to live size changes.
`FullScreen()` fills every cell and restores the shell on exit. `Inline()`
adapts to changing content, including asynchronous results. Use `Inline(max_height=12)`
to cap growth or `Inline(height=12)` to request a fixed viewport. Shrinking
clears unused lines. Inline drawing pauses during resize bursts. Terminal
reflow may move earlier inline output into scrollback before a resize is reported.
Text uses Unicode 16 grapheme boundaries and Python's Unicode width data. Complex emoji and terminal-specific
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
from tubame import Button, FocusGroup, KeyCode, ScrollView, TextField, VStack

query = TextField("query", "", on_change=lambda text: ("search", text))
results = VStack(*(Button(str(i), name, on_press=("open", name)) for i, name in enumerate(("README.md", "LICENSE"))))
panel = VStack(
    query,
    FocusGroup("results", ScrollView(results, height=5)),
).bind(KeyCode.ESCAPE, ("cancel", ""))
```

Tab and Shift+Tab traverse controls. Arrow keys move within a group; a
focused field handles Left and Right first. Use `state.focused("results", "1")`
to select a control in a test. Pass `FullScreen(mouse=True)` to activate
buttons by clicking. Wheels pan the viewport under the pointer and leave
focus in place. See [manual scrolling](docs/api.md#scroll-independently-of-focus)
and the [Review example](examples/review/README.md). The [outline browser](examples/workbench/README.md)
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
[system monitor](examples/pulse/README.md).

## Components

Use [Form and Field](docs/api.md#validate-and-submit-a-form) for grouped
input, hints and validation errors. Try the [route form](examples/gallery/trip.py)
with `uv run python -m examples.gallery.trip`.

Use `Checkbox`, `Switch`, `RadioGroup`, `Select`, `Tabs` and `TextArea`
for controlled input. `ListView`, `Table` and `Tree` preserve focus by key.
Pass [`selected_keys`](docs/api.md#keep-selection-when-focus-moves) to show
one or more choices independently of focus. Use `empty=Text("No results")`
to keep a table header visible during filtering.
Set `height` to limit body lines and let Tubame skip off-screen content and layout
when the available width and visible rows determine the viewport.
All three use the same `PressableRows` primitive available to custom views.
Keep row and cell builders pure: projection can skip them or call them repeatedly.
`Dialog` and `Alert` use the same focus and message routing as other views.
See the [component contract](docs/specification.md#9-components) and the
[CSV viewer](examples/workbench/README.md) for a working application.

A custom control can use the same public API as the built-in components:

```python
from typing import Never
from tubame import ControlState, KeyCode, Pressable, Text, View


def rating(value: int) -> View[int]:
    def display(state: ControlState) -> View[Never]:
        stars = "*" * value + "." * (5 - value)
        return Text(state.theme.marker(state.focused) + stars)

    return (
        Pressable("rating", display, on_press=(value + 1) % 6)
        .bind(KeyCode.LEFT, max(0, value - 1))
        .bind(KeyCode.RIGHT, min(5, value + 1))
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
        content=lambda name, state: Text(state.theme.marker(state.focused) + name).expand(),
        on_press=str,
    )
    return FocusGroup("files", ScrollView(rows, height=8))
```

Use unique, nonempty names in this example. Enter, Space or a primary
click sends the chosen name. See the [checklist](examples/gallery/README.md)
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
The [log watcher](examples/pulse/README.md) combines `LogView`,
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

`Theme()` keeps the terminal's base colors. Try `Theme.dark()` or
`Theme.light()`, or pass a pure model-to-theme function to `App`.
Use `Theme(symbols=Symbols.ascii(), control_gap=0)` for compact markers.
`ButtonVariant.primary` emphasizes a main action; a custom control can
read the current palette and spacing with [Themed](docs/api.md#choose-an-appearance).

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

## Performance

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
- `LogView(entries, height=8)` renders the visible entries and preserves
  scrollback. Use `limit=200` to index only the latest 200 entries.
  Bound the history in the model as well for long-running streams.
  Code highlighting and Markdown parsing process the entire supplied source.
- Full-screen sessions can reuse unchanged rows across a scroll. Keep
  captured data immutable. Return a new view for changed content; no cache
  keys or invalidation calls are required. See [rendering reuse](docs/implementation.md#reusing-projected-rows-and-painted-cells).
- Both terminal modes can update just the changed intervals of a row.
  This preserves snapshots and focus behavior, including wide glyphs,
  styling and links. Terminal output bytes can differ between versions.

Run `uv run --frozen python -m benchmarks replay wheel burst typing` to
measure interaction latency. See the [benchmark guide](benchmarks/README.md)
for workloads, terminal probes and comparison rules.
The [collection contract](docs/specification.md#9-components) covers
projection, input registration and fallback behavior.

## Public API

Use the [export index](docs/api.md#supported-imports) for `tubame`,
`tubame.layout`, `tubame.style` and `tubame.testing`. Update older internal imports to these
paths and replace `Divider()` with `Rule()`. Empty stacks and batches
infer `Never` as their message type.

`view.is_passive` checks for controls, bindings and modal capture without
building rows. Use passive content inside `Pressable` and `PressableRows`.
Choose `ForEach` for a row containing several independent controls.

## Correctness and runtime integrity

A session reserves its terminal before reading attributes and waits for
stream cleanup before returning. Duplicate control paths are rejected
even across nested modal layers. Use distinct `.scope()` names on
independent scroll panes when moving rows between them.

Editors keep clicks and replacements on the value's grapheme boundaries,
including next to emoji labels. A selection containing a line break changes
the caret from `_` to `=`. In [headless tests](docs/api.md#select-replace-and-inspect),
send `Mouse(x, y, release=True)` to end a primary drag.

## Editing and rich content

Try the [Markdown editor](examples/workbench/README.md) with
`uv run --frozen python -m examples.workbench examples/workbench/brief.md`. Select with
Shift+arrows or a primary drag. Ctrl+A selects all. Paste a Markdown
snippet to replace the selection in one update. The preview includes
task lists and numbered, highlighted code blocks.

Use `.style(focused=Style(bold=True))` on a control or a whole pane.
`state.focus_paths()` exposes the active traversal order for tests, and
`state.selection` exposes source offsets. See the [editing guide](docs/api.md#focus-and-editing)
for headless paste, selection and styling.

## Focus and interaction

Try the [scratch note](examples/gallery/README.md). Use
`App(initial_focus=...)` for startup and return `request_focus("body")`
from an update for a one-time move. Scope the command at the component
boundary. Dialogs restore focus through multiple layers, and
`.disabled()` removes a subtree from navigation. Text areas support
wrapped arrow movement and primary-click placement. See the
[editing guide](docs/api.md#focus-and-editing).

## Test an application

Use [`Pilot`](docs/api.md#test-an-application-without-a-terminal) to drive
the [counter](examples/counter/main.py) without a terminal:

```python
from examples.counter.main import app
from tubame import KeyCode
from tubame.testing import Pilot

screen = Pilot(app)
screen.press(KeyCode.ENTER, KeyCode.TAB, KeyCode.TAB)
screen.expect_text("Count: 1")
screen.expect_focus("ok")
screen.press(KeyCode.ENTER)
assert screen.done and screen.state.model.count == 1
```

Jobs wait for an explicit completion. See [testing asynchronous results](docs/api.md#control-asynchronous-results).

## Component ownership

Define a child's name and message conversion once. For example, [Pulse](examples/pulse/main.py)
uses `HOST = Scope("host", Host)` to wrap its child view, commands and
subscriptions. When removing a child, return `HOST.cancel_jobs()` and
omit its subscriptions. Try the [dual picker](examples/gallery/dual_picker.py)
or read the [composition guide](docs/api.md#reuse-a-child-with-asynchronous-work).
Custom executors now receive `(path, key, factory)` in `Command.visit`.

## API stabilization

The [API guide](docs/api.md) covers component selection, focus, message
mapping and testing. Try the [Checklist](examples/gallery/README.md)
in either terminal mode. Use `app.snapshot(model, focus=path)` for a fresh
headless state and `app.key`, `app.mouse` or `app.send` to continue a session.

Use `.scope(name)` for identity, `FocusGroup` for keyboard navigation and
`ScrollView` for a viewport. `FocusPath` names a tuple of path segments.
Styling a keyed stack before scrolling preserves bounded row generation
when coverage is known.
Spinner frames, badges and border titles now reject all Python line
boundaries, including trailing separators. Normalize external labels
or use multiline `Text`. See the [API design](docs/specification.md#api-design-in-the-v025-draft).

## Project documents

- [v0.25 specification](docs/specification.md): public API and observable behavior.
- [Implementation plan](docs/implementation.md): module boundaries, decisions,
  milestones and acceptance tests.
- [Changelog](CHANGELOG.md) and [release checks](docs/release.md).
- [Contributing](CONTRIBUTING.md): language, coding, typing and verification rules.

The specification is the source of truth for v0.25. Experiments in `reports/`
and `research_notes/` are working records, separate from the package.
