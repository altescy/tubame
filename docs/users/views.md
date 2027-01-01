# Building views

## Components

Use [Form and Field](api.md#validate-and-submit-a-form) for grouped
input, hints and validation errors. Try the [route form](../../examples/gallery/src/gallery/trip.py)
with `uv run --project examples/gallery --frozen python -m gallery.trip`.

Use `Checkbox`, `Switch`, `RadioGroup`, `Select`, `Tabs` and `TextArea`
for controlled input. `ListView`, `Table` and `Tree` preserve focus by key.
Pass [`selected_keys`](api.md#keep-selection-when-focus-moves) to show
one or more choices independently of focus. Use `empty=Text("No results")`
to keep a table header visible during filtering.
Set `height` to limit body lines and let Tubame skip off-screen content and layout
when the available width and visible rows determine the viewport.
All three use the same `PressableRows` primitive available to custom views.
Keep row and cell builders pure: projection can skip them or call them repeatedly.
`Dialog` and `Alert` use the same focus and message routing as other views.
See the [component contract](../developers/specification.md#9-components) and the
[Gallery collections](../../examples/gallery/src/gallery/pages.py) for a working application.

A custom control can use the same public API as the built-in components:

```python
from typing import Never
from tubame.core import ControlState, KeyCode, Pressable, Text, View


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
from tubame.core import FocusGroup, PressableRows, ScrollView, Text, View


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
click sends the chosen name. See the [checklist](../../examples/gallery/README.md)
for per-item key bindings, expandable notes and reordering. Use `ForEach`
for items containing several controls.

## Advanced content

```python
from tubame.builtin.content import Code, JSON, Markdown, Sparkline
from tubame.builtin.layout import VStack
from tubame.core import RichText, Style, Text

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
lexer. See the [content API](../developers/specification.md#10-advanced-content).
The [log watcher](../../examples/pulse/README.md) combines `LogView`,
`BarChart`, `Sparkline` and `Spinner` with a file subscription.

## Responsive layout

```python
from tubame.builtin.layout import Grid, Overlay
from tubame.builtin.widgets import Panel
from tubame.core import Alignment, Text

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
keeps the base size. See the [layout contract](../developers/specification.md#alignment-flexible-sizes-and-composition).

## Styles and snapshots

`Theme()` keeps the terminal's base colors. Try `Theme.dark()` or
`Theme.light()`, or pass a pure model-to-theme function to `App`.
Use `Theme(symbols=Symbols.ascii(), control_gap=0)` for compact markers.
`ButtonVariant.primary` emphasizes a main action; a custom control can
read the current palette and spacing with [Themed](api.md#choose-an-appearance).

A `Style` describes local overrides. Colors can be literal or selected from a
theme. A `Span` overrides its parent for just part of a line. For example:

```python
from tubame.builtin.layout import HStack, VStack
from tubame.builtin.widgets import Badge, Panel, ProgressBar
from tubame.core import Palette, Spacer, Span, Style, Text

card = Panel(
    VStack(
        HStack(Text("Build ", Span("#42", Style(bold=True))), Spacer(), Badge("RUNNING")),
        ProgressBar(0.65, color=Palette.success),
    ),
    title="Pipeline",
).background(Palette.surface)
```

Use `state.cells(size)` to inspect resolved colors and attributes, or
`state.lines(size)` for plain text. The [style contract](../developers/specification.md#7-styles-snapshots-and-output)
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
  keys or invalidation calls are required. See [rendering reuse](../developers/implementation.md#reusing-projected-rows-and-painted-cells).
- Both terminal modes can update just the changed intervals of a row.
  This preserves snapshots and focus behavior, including wide glyphs,
  styling and links. Terminal output bytes can differ between versions.

Run `uv run --frozen python -m benchmarks replay wheel burst typing` to
measure interaction latency. See the [benchmark guide](../../benchmarks/README.md)
for workloads, terminal probes and comparison rules.
The [collection contract](../developers/specification.md#9-components) covers
projection, input registration and fallback behavior.
