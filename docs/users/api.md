# Public API guide

Use Python 3.13 or later. The [specification](../developers/specification.md)
defines behavior. Examples follow the current development API.

## Supported imports

`tubame.core` provides the primitives needed to build and run an application.
`tubame.builtin` groups standard implementations by feature. Import each
feature directly. `tubame` and `tubame.builtin` are namespace entry points
with no convenience exports. Each module in the index declares `__all__`.

### Core

| Area | Names exported by `tubame.core` |
| --- | --- |
| Application | `App`, `Done`, `FullScreen`, `Inline`, `State`, `Step`, `Transition` |
| Input | `FocusPath`, `Input`, `Key`, `KeyCode`, `Mouse`, `MouseButton`, `Paste` |
| Effects | `Command`, `Subscription`, `batch`, `cancel`, `cancel_scope`, `none`, `request_focus`, `request_scroll`, `stream`, `task` |
| Geometry | `Alignment`, `Child`, `Layout`, `Plan`, `Proposal`, `Size`, `Slot` |
| Presentation | `Border`, `Cell`, `Color`, `ColorDepth`, `Frame`, `Paint`, `Palette`, `ResolvedStyle`, `RichText`, `Row`, `Span`, `Style`, `Symbols`, `Theme` |
| Composition | `FocusGroup`, `Group`, `LazyVStack`, `LogView`, `Scope`, `ScrollView`, `Spacer`, `View` |
| Text and activation | `ControlState`, `EditableText`, `FlexibleText`, `Pressable`, `PressableRows`, `Text`, `Themed` |

`tubame.core.layout` exports the geometry names above plus `Layers`, `Stack`,
`Tracks`, `cap`, `expand`, `frame` and `padding`. `tubame.core.style` exports
the presentation names above. Shared names refer to the same objects.

### Builtin and testing

| Import from | Names |
| --- | --- |
| `tubame.builtin.layout` | `FitRow`, `ForEach`, `Grid`, `HStack`, `Overlay`, `Split`, `VStack`, `ZStack` |
| `tubame.builtin.widgets` | `Alert`, `Badge`, `Button`, `ButtonVariant`, `Checkbox`, `Choice`, `Column`, `Dialog`, `Field`, `Form`, `ListView`, `Panel`, `ProgressBar`, `RadioGroup`, `Rule`, `Select`, `Switch`, `Table`, `Tabs`, `TextArea`, `TextField`, `Tree`, `TreeNode` |
| `tubame.builtin.content` | `BarChart`, `Code`, `Highlighter`, `JSON`, `Link`, `Markdown`, `MarkdownParser`, `Pretty`, `Sparkline`, `Spinner` |
| `tubame.builtin.effects` | `attempt`, `every` |
| `tubame.builtin.selection` | `move_selection`, `reconcile_selection` |
| `tubame.builtin.shortcuts` | `Binding`, `Keymap`, `ShortcutBar` |
| `tubame.testing` | [`Pilot`](#test-an-application-without-a-terminal) |

### Combining standard helpers with custom views

These helpers use the public API and have no role in dispatch or rendering
unless an application chooses them. They can be replaced independently.

```python
from tubame.builtin.layout import Split, VStack
from tubame.core import Group, Text
from tubame.builtin.shortcuts import Binding, Keymap, ShortcutBar

keys = Keymap(Binding("j", "down", 1), Binding("k", "up", -1))
panes = Group(Split("x", (1, 2)), Text("Index"), Text("Preview"))
screen = VStack(keys.bind(panes), ShortcutBar(*keys.hints))
```

- `Binding(key, label, message, display=None)` accepts a string, `KeyCode`
  or `Key`. Empty labels omit a hint. `Keymap(*bindings)` rejects duplicate
  normalized keys. `keys.bind(view, priority=False)` delegates to `View.bind`.
  Build maps for the current context; the view still determines input scope.
- `keys.hints` is an ordered tuple of plain key/label pairs. Use it for
  custom help, or pass any pairs to the passive `ShortcutBar`. For a different
  appearance use `Group(FitRow(gap=1, keep_last=True), *views)` with your own
  single-line passive views. It skips whole items that do not fit, reserving
  the last item if it fits. `FitRow` defaults to zero gap and no reservation;
  `ShortcutBar` defaults to three cells and reserves the last pair.
- `Split("x" | "y", weights=(1, 1), minimum=0, maximum=None,
  collapse_below=0, keep=0)` places two children. Bounds apply to the first.
  On an unbounded axis it uses natural lengths. `sizes(cells)` returns just
  the allocation for use inside another layout. Clipping a pane to zero
  does not deactivate bindings. The application controls focus and input.
- `move_selection(keys, selected, delta, wrap=False)` clamps movement unless
  `wrap=True` (keyword only). `reconcile_selection(old, new, selected)` keeps
  the key or its former position, clamped. Use unique non-`None` keys.
  Missing selections default to the first key; empty lists return `None`.
  Both functions leave the model and focus unchanged.

The same keymap also works with a vertical legend and a single pane.
Here the application chooses both the text and its placement:

```python
legend = VStack(*(Text(f"{label} [{key}]") for key, label in keys.hints))
screen = keys.bind(VStack(Text("Preview"), legend))
```

The [Gitstage footer](../../examples/gitstage/src/gitstage/view.py)
uses its own styles with `FitRow`. Its [workspace layout](../../examples/gitstage/src/gitstage/layout.py)
combines one width calculation from `Split` with application-specific
panel heights. Custom layouts can also implement `Layout` directly.

### Choosing arguments

Use a single character for text shortcuts, a `KeyCode` for a named key
and `Key` for modifiers. The same notation works with `app.key` and
`screen.press`. For example:

```python
from tubame.core import Key, KeyCode, Text

help_panel = Text("Help").bind("q", "close").bind(KeyCode.ESCAPE, "close").bind(Key("r", ctrl=True), "refresh")
```

Use `KeyCode.ENTER` for Enter. `"Enter"` is five characters and raises
`ValueError`. Use `screen.paste("Enter")` to insert the word.

Pass options by name, as in `Inline(height=4, keep=False)`,
`FullScreen(mouse=True)`, `Style(bold=True)` and
`FlexibleText(render_row, natural_width=40)`. For custom layouts use
`Stack("x", gap=1)`, `Tracks(columns=2)` or `Layers()`. The `frame`,
`expand` and `padding` factories each return a `Layout` for one child.
Use the corresponding view modifiers when wrapping an existing view.

### Layout and style

Empty `HStack`, `VStack`, `ZStack`, `Grid` and `Group(layout)` expressions
infer `View[Never]`. `batch()` infers `Command[Never]`. A typed iterable
of children supplies its message type even if it happens to be empty.
When a scalar model and inline lambdas leave the intended application
types ambiguous, supply the type arguments explicitly with `App[Model, Msg]`.

## Choose an appearance

Start with `Theme()` for terminal colors. For explicit palettes, pass
`theme=Theme.dark()` or `theme=Theme.light()` to `App`. Use
`theme=lambda m: Theme.dark() if m.dark else Theme.light()` for an
in-session switch. In a frequently updated view, keep immutable palettes
in a tuple as in the [gallery](../../examples/gallery/src/gallery/main.py).

```text
Button("save", "Save", on_press=Save(), variant=ButtonVariant.primary)
Button("remove", "Delete", on_press=Ask(), variant=ButtonVariant.danger)
Checkbox("auto", "Sync", m.sync, on_change=Sync, symbols=Symbols.ascii())
```

The default `secondary` button uses a bold label on a filled surface.
Focus adds a marker and reverses the primary color. Use `ghost` for quieter controls.
In monochrome, non-ghost buttons use brackets in place of their inner
padding. Set `App(color_depth=ColorDepth.MONO, ...)` to preview this in
headless tests. Live sessions also honor `NO_COLOR`.
A button's `.style(..., focused=...)` can override individual attributes
including `reverse=False`. Use `.disabled(busy)` to withdraw a control.
Use `Pressable` for a different shape or focus treatment. A focus marker
and a selected value should remain distinguishable with `NO_COLOR=1`.

`Checkbox`, `Switch`, `RadioGroup`, `Select` and `Tree` take `symbols=`.
For example, `Symbols(checked="[+]", unchecked="[-]")` changes only the
checkbox pair. Set `Theme(symbols=Symbols.ascii(), control_gap=0)` to use compact ASCII
markers across the app. A local override only changes the component's
value symbols. Custom controls can read the same theme at projection time:
`Pressable("go", lambda state: Text(state.theme.marker(state.focused) + "Go"), on_press=Go())`.
Keep the builder passive; its parent supplies focus and activation.
See [the component pages](../../examples/gallery/src/gallery/pages.py) for live examples.

`Pressable` and `PressableRows` pass an immutable `ControlState` to their
content builders. Use `state.focused` where an earlier builder received a
Boolean. `state.disabled`, `state.monochrome` and `state.theme` let a custom
control provide the same visual cues as a standard button. Model-owned
selection stays separate. A static `View` still works with `Pressable`.

The rectangular hit area includes internal gaps and padding. Use
`hit_area="glyphs"` for a `Text` label when only painted characters
(including literal spaces) should activate the action. Layout wrappers
inside the glyph target raise `ValueError` during projection. Apply them
outside `Pressable` or use the default rectangle.

`view.has_focus_targets` checks for input targets without evaluating
builders. `view.is_passive` also excludes bindings and modal capture.
For instance, `Form` checks for targets before adding its Enter binding.

Use `Panel(content, title="Details")` to group related content. Panels and
dialogs use muted borders and bold titles. Pass `focused=Style(foreground=Palette.primary)`
to `Panel` or `view.border` to accent only the outline and title when a
child has focus. Set `style=Style(bold=False)`
to give the title the same weight as its border. In `Tabs`, a trailing check mark and
reverse video identify the selected page. The marker and underline follow
keyboard focus. Try moving between choices in the [Gallery](../../examples/gallery/README.md)
with `NO_COLOR=1`.

## Choose a component

| Goal | Start with | Who owns the value? |
| --- | --- | --- |
| Validate several inputs | `Form`, `Field` | The model holds values and decides when to show errors. |
| Read or change text | `Text`, `TextField`, `TextArea` | The model holds the string; the session holds the caret. |
| Trigger an action | `Button`, `Pressable` | Pass a message value to `on_press`. |
| Select a value | `Select`, `RadioGroup`, `Tabs` | The model holds the selection. Moving focus need not change it. |
| Display keyed items | `ListView`, `Table`, `Tree` | `on_select(item)` returns a message. Tree disclosure uses `on_toggle(key, opened)`. |
| Design a row with one focus target | `PressableRows` | `on_press(item)` returns a message; `content(item, state)` draws the row. |
| Put several independent controls in a row | `ForEach` and `HStack` | Each child has a local ID. The item key prefixes it. |
| Change placement | `VStack`, `HStack`, `Grid`, `Overlay`, `ZStack`, `Group` | A layout computes positions from proposals and measurements. |
| Embed a reusable child | `Scope` | The parent supplies a stable name and a message conversion. |
| Run finite work | `task`, `attempt`, `batch`, `cancel` | The update returns a command. |
| Run ongoing work | `stream`, `every` | The model determines the current keys and revisions. |

`id` identifies one control or collection. `name` prefixes a scope.
`key(item)` identifies an item across reorder and filtering. These are
nonempty strings. Use stable domain IDs, including when labels repeat.
`PressableRows` uses the item key directly. Wrap it in `FocusGroup("tasks", rows)`
for paths like `("tasks", "build")`. `ListView` and `Table` already add their
collection ID, so the same key there also produces a two-part path.
A `height` on a scroller counts terminal lines. A wrapped item may use
more than one line.

Give independent panes distinct stable scopes, such as
`ScrollView(rows, height=5).scope("inbox")`. If a row moves between
panes, its old position belongs to its old path. Reusing the full path
can carry scroll history into the new pane.

Default scroll views keep visible rows in place as you move focus. For
example, closing a dialog opened from the third visible row returns focus
to that row without moving it to the bottom. Moving past an edge scrolls
just enough to reveal the next item. Supply `size` to `app.key` for
wrapped or variable-height rows in headless tests.

Scroll views also keep the last focused item in view when you Tab to
another pane or open a modal. Stable keys let the viewport follow that
item across reorders and wrapping changes. Removing the item clears its
anchor. Use `follow_focus=False` with a model-owned `offset` for explicit
positioning. `app.snapshot` starts without scroll history.

## Scroll independently of focus

With `FullScreen(mouse=True)`, the wheel moves the pane under the
pointer by three terminal lines. A pane at its boundary lets its parent
handle the event. Page Up and Page Down move a page in the focused pane
unless bound to another action. A wheel step leaves the focused control
and editor selection intact, even when they leave the visible area.

```python
from typing import Never
from tubame.core import LazyVStack, ScrollView, Text, View, request_scroll


def preview(lines: tuple[str, ...]) -> View[Never]:
    rows = LazyVStack(len(lines), content=lambda i: Text(lines[i]).expand())
    return ScrollView(rows, height=12).scope("preview")


# Return this command alongside the model from update.
next_page = request_scroll("preview", by="page_down")
```

Use a signed line count or `"start"`, `"end"`, `"page_up"` or `"page_down"`.
Scope the scroll view itself. Commands compose with `map`, `scope` and
`batch`. Give each document its own scope to reset on a document change.
A `LogView` following the bottom pauses when you scroll up; scroll to
the end to resume. Use `LogView(entries, height=7)` to keep all entries
available for scrolling. Height and offset count wrapped terminal rows.
Only entries intersecting the viewport are rendered. Constructing a new
view still indexes the retained history. For a long-running stream, bound
the model history and optionally use `limit=200` to retain only the latest
200 entries before wrapping. See [Pulse](../../examples/pulse/src/pulse/log_watch.py)
for a live example and [Gitstage](../../examples/gitstage/src/gitstage/layout.py) for a file
list next to a separately scrollable, read-only patch.

## Build and test a custom control

Compare two Gallery workflows. [Route](../../examples/gallery/src/gallery/trip.py)
uses `TextField` and `Button` with standard focus cues. In
[Checklist](../../examples/gallery/src/gallery/checklist.py) press `a` to see
a short editor built from Core alone. `Group(Stack("x", gap=1), ...)` places
the field next to a `Pressable`. `EditableText` draws its literal label
without a focus marker or automatic underline. Pass a pure label builder
such as `label=lambda state: "> " if state.focused else "  "` for a
focus-dependent prefix. Use `.style(focused=...)` for emphasis. The
framework still handles selection, cursor movement and mouse placement.


This example runs without a terminal. Each pane emits local task IDs.
`scope` gives the two copies independent paths. `map` adds the pane
name to the message.

```python
from typing import Never

from tubame.builtin.layout import VStack
from tubame.core import App, ControlState, Done, FocusPath, KeyCode, PressableRows, ScrollView, Text, View

type Pick = tuple[str, str]


def pane(name: str) -> View[Pick]:
    def label(item: str, state: ControlState) -> View[Never]:
        return Text(state.theme.marker(state.focused) + item).expand()

    rows = PressableRows(("build", "test"), key=str, content=label, on_press=str)
    return ScrollView(rows.bold(), height=2).scope(name).map(lambda item: (name, item))


def view(_: str) -> View[Pick]:
    return VStack(pane("local"), pane("remote"))


app = App[str, Pick](initial="", view=view, update=lambda _, pick: Done("/".join(pick)))
path: FocusPath = ("remote", "build")
state = app.snapshot("", focus=path)
step = app.key(state, KeyCode.DOWN)
assert not isinstance(step, Done)
assert step[0].focus == ("remote", "test")
assert app.key(step[0], " ") == Done("remote/test")
```

For a resizable pane, give `ScrollView` an upper bound for `height` and
let the enclosing layout offer less space. At offset zero, `PressableRows`
can build just the rows needed for that space, including when
`follow_focus=False`. Make each label fill its row with `.expand()` if
the design permits it. A request for natural width or a row too narrow
to establish the final width can require all items. The key function
still runs for every item at construction. Validate data there or before
creating the view; an off-screen content builder may never run.

Use `FocusGroup(name, rows)` in place of `rows.scope(name)` to keep
arrow keys inside one pane. Tab can still cross ordinary groups. Use
`.bind("q", quit_message)` on the enclosing view to handle a
shortcut after control input. Add `priority=True` only when it must
preempt editing or row activation.

Use `View[Never]` for passive content. Check `view.is_passive` to detect
a control, binding or modal even if it produces no message. Supplying
interactive content raises `ValueError` when the value is built. A row builder can return text,
a panel or other passive composition. For a row with a separate button
and an editor, give each its own target using `ForEach`. See the
[Checklist implementation](../../examples/gallery/src/gallery/checklist.py) and
[embedding test](../../examples/gallery/tests/test_checklist.py) for local action
types, detail expansion and reuse inside a larger application.

Use `.expand()` on a row label when it should occupy the available width.
The renderer can then verify that hidden rows cannot widen the stack.
Styles on the stack preserve this optimization. A natural-width request,
an underfilled row or an opaque layout may require visiting every item.
Keep builders pure in either case. Full-screen rendering can reuse the
same row at a different position. Build from immutable inputs and avoid
side effects such as counting calls or registering handlers in a builder.
A background applied inside `ScrollView`
paints the content; one applied after it paints the viewport.

## Validate and submit a form

`Form` creates a focus group. `Field` adds a label and feedback around
any view and keeps its ID. For example, this form has two paths:
`("profile", "name")` and `("profile", "save")`.

```python
from dataclasses import dataclass, replace
from enum import Enum, auto

from tubame.builtin.widgets import Button, Field, Form, TextField
from tubame.core import App, Done, Transition, View, none, request_focus


@dataclass(frozen=True)
class Profile:
    name: str = ""
    attempted: bool = False


class Save(Enum):
    PROFILE = auto()


def profile_view(model: Profile) -> View[str | Save]:
    missing = model.attempted and not model.name.strip()
    return Form(
        "profile",
        Field(
            "Name",
            TextField("name", model.name, on_change=str),
            hint="Shown to teammates",
            error="Enter a name." if missing else None,
        ),
        Button("save", "Save", on_press=Save.PROFILE),
        on_submit=Save.PROFILE,
    )


def profile_update(model: Profile, msg: str | Save) -> Transition[Profile, str | Save]:
    if isinstance(msg, str):
        return replace(model, name=msg), none()
    if not model.name.strip():
        return replace(model, attempted=True), request_focus("profile", "name")
    return Done(replace(model, name=model.name.strip()))


profile = App[Profile, str | Save](initial=Profile(), view=profile_view, update=profile_update)
```

Plain Enter in the name editor and activation of Save both send the same
message. A `TextArea` consumes Enter for a newline. A Cancel button can
send its own message. To prevent all submission during a pending save,
disable the form as a whole. Disabling only Save leaves Enter available
in an enabled editor. Always validate the model in `update` before
starting work or returning `Done`.

The [route example](../../examples/gallery/src/gallery/trip.py) checks two fields together.
It shows hints until the first attempt, then derives errors after each edit
and requests focus on the first invalid field only when submitted. Run
`uv run --project examples/gallery --frozen python -m gallery.trip` and try entering the same city twice.

## Keep selection when focus moves

Use the same `selected_keys` on a `ListView`, `Table` or `Tree` to show
the same choices in multiple places. The session moves focus. The model
decides whether activating a row opens it, replaces a selection or toggles
membership. This example lets the user mark several cities with Enter:

```python
from tubame.builtin.widgets import ListView
from tubame.core import App, Text, Transition, View, none


def city_list(marked: frozenset[str]) -> View[str]:
    return ListView(
        "cities",
        ("Osaka", "Tokyo", "Kyoto"),
        key=str,
        content=Text,
        on_select=str,
        selected_keys=marked,
        empty=Text("No matching cities"),
        height=5,
    )


def update(marked: frozenset[str], city: str) -> Transition[frozenset[str], str]:
    return marked ^ {city}, none()


app = App[frozenset[str], str](initial=frozenset(), view=city_list, update=update)
```

For single selection, return `frozenset({city}), none()` instead. For an
action such as opening a file, omit `selected_keys` to hide the column.
An empty `frozenset()` keeps space for marks so the first selection leaves
the labels in place. Keep IDs stable when filtering: hidden keys become
visible again when their rows return. Remove deleted keys in `update`
if your application can reuse IDs.

`on_select` receives the item or tree node value. If the value differs
from its key, include the key in the message. A tree branch uses Space
for disclosure and Enter for activation. An `empty` view is passive;
put actions such as clearing a filter outside the collection.

Try [Gallery's Collections page](../../examples/gallery/src/gallery/pages.py) to see
the same selection in three controls.

## Reuse a child with asynchronous work

Use one `Scope` for a child's view, commands and subscriptions.
The parent owns the child model and decides what a child's `Done` means.

```python
from dataclasses import dataclass

from tubame.builtin.effects import every
from tubame.builtin.widgets import Button
from tubame.core import Scope, request_focus


@dataclass(frozen=True)
class InCounter:
    name: str
    delta: int


def counter_scope(name: str) -> Scope[int, InCounter]:
    return Scope(name, lambda delta: InCounter(name, delta))


left = counter_scope("left")
increment = left(Button("add", "Add", on_press=1))
focus_add = left(request_focus("add"))
ticks = left.subscriptions([every("tick", 1.0, 1)])
assert focus_add.focus == ("left", "add")
assert ticks[0].path == ("left",)
```

Activating Add and receiving a tick both deliver `InCounter("left", 1)`.
A second counter can use the same local ID and timer key. Apply the scope
once at each boundary: `left(child)` applies
`child.scope(left.name).map(left.lift)`. A `FocusGroup` already prefixes
paths, so use `FocusGroup(left.name, child_view.map(left.lift), modal=True)`
for a modal child.

For fixed children with distinct message wrappers, a constructor can be
the lift. [Pulse](../../examples/pulse/src/pulse/main.py) defines `HOST = Scope("host", Host)`
once. It renders `HOST(host.view(m.host))` on the host page and keeps
`HOST.subscriptions(host.subscriptions(m.host))` in the desired sources
even on other pages.

The [dual picker](../../examples/gallery/src/gallery/dual_picker.py) uses a dynamic scope
per pane. Capture the stable name instead of the current model or list
position: an unchanged source keeps its original mapper. A search with
`key="load"` supersedes that child's previous search. Clearing the field
returns `cancel("load")` from the child; the parent scopes that command too.

To **remove** a child, return `left.cancel_jobs()` from the parent and omit
the child's sources from the next subscription list. The cancellation
already includes `left`; only apply enclosing scopes. To replace a child
at the same ID in one update, put cancellation before fresh jobs in the
batch and change the source revision. Hiding a view alone keeps work alive.

## Focus and editing

Set `initial_focus=("note", "body")` on `App` for startup. A child update
can return `model, request_focus("body")` even when the model is unchanged.
Pass the command through `.scope("note")` at the parent, just like its
view. Use `batch(job, request_focus("body"))` to start work in the same
step. The last request in a batch wins. The request runs once, before
jobs. Missing or disabled targets do not override normal focus recovery.

For a temporary screen, wrap its content in `FocusGroup("add", content, modal=True)`.
On entry, focus moves to the first active control. Removing the group restores
the previous path if it still exists, even when the editor replaced the entire
list. In [Checklist](../../examples/gallery/src/gallery/checklist.py), Escape
returns to the original row with `none()`. Saving uses
`request_focus("tasks", task.id)` to select the new row instead.

The [scratch note](../../examples/gallery/src/gallery/note.py) uses `.disabled(empty)` on Review.
Tab skips it until the note has content. In Review, choose Clear, then
dismiss the confirmation. Focus returns to Clear. Dismiss Review and it
returns to Review in the editor. Choosing Edit instead explicitly moves
to the text area. Add labels for disabled states when color is unavailable.

For visual cursor movement in headless tests, supply the current layout
size: `app.key(state, KeyCode.UP, size=size)`. Omit it for logical
line navigation. A primary click places the caret before a painted glyph.
Both halves of a wide glyph select the same position. Test with
`app.mouse(state, Mouse(x, y), size=size)`; coordinates start at zero.

### Select, replace and inspect

Shift+arrows and Shift+Home/End extend a selection. Ctrl+A selects
everything. Ctrl+Left/Right move between whitespace-separated runs.
Click and drag within the same editor in full-screen mouse mode.
For headless tests, begin with `Mouse(x, y)`, extend with
`Mouse(x, y, drag=True)` and end with `Mouse(x, y, release=True)`.
Release keeps the selection. A click on blank space resets the drag origin.
In color, the caret highlights the next grapheme without shifting the text.
Typing inserts before that glyph. At a line end or in monochrome, the caret
uses `_` (`=` for a selection containing a newline). Inspect `state.cells(size)`
to see a block caret; `state.lines(size)` omits styles.
`state.selection` gives half-open offsets in the model string, including
any combining characters. `app.paste(state, text, size=size)` replaces
the range as one change. A real terminal must support bracketed paste;
the decoder discards payloads above 65,536 characters. There is no
clipboard access. CRLF in a paste counts as one line break.

Ctrl+S and Ctrl+Q are available for bindings. Ctrl+C remains an interrupt.
Two consecutive Escape bytes deliver the first Escape immediately; the
second can start another sequence or resolve as Escape after 50 ms.

Use `state.focus_paths()` to inspect the active Tab order without painting
rows. Consume just the prefix you need for large collections. Disabled
controls and paths behind a modal are absent. Duplicate path errors include
the offending ID.

### Style a composite control

Use `.style(Style(dim=True), focused=Style(dim=False, bold=True))` to
emphasize a container while it or any active descendant owns focus.
`view.disabled(busy, style=Style(italic=True))` replaces the default dim
appearance. Keep a text cue for terminals with styling disabled. Set
`Theme(selection=Color.blue, on_selection=Color.white)` for selected text.

Pass a custom `code_block(source, language)` function to `Markdown` to
render fenced blocks as passive views. To show a
source excerpt, use `Code(source, language="py", line_numbers=True,
start_line=40, highlight_lines=(41, 42))`. The numbers identify logical
source lines even when they wrap.

## Start, resume or inspect

- `app.start()` uses the initial model and `initial_focus`.
- `app.snapshot(model, focus=path)` creates a fresh headless state. Omit `focus`
  for the first active control. A stale path also falls back to that control.
  Use `state.focused(*path)` for a strict assertion that the path exists.
- For a continuing interaction, pass the returned state to `app.key`,
  `app.mouse`, `app.paste` or `app.send`. Rebuilding a snapshot each time discards the
  caret and modal history. A step is either `Done(model)` or a
  `(state, command)` pair. Inject a completion with `app.send` in a test.
- Use `state.size(mode, columns, rows)` to calculate the usable size before
  calling `lines`, `cells` or `hit_test`. Full-screen snapshots use
  `cells(size, fill=True)`. Inline mode reserves the last physical column.
- `app.run(Inline(keep=False))` and `app.run(FullScreen(mouse=True))`
  run the same model and update. Use `await app.run_async(mode)` when
  the caller owns the event loop.

## Test an application without a terminal

Use `Pilot` from `tubame.testing` to drive a scenario. It owns the current
snapshot and viewport. Keep a reference to `screen.state` whenever you
want to compare two immutable snapshots. This test uses only the standard
library and Tubame:

```python
from tubame.builtin.widgets import Form, TextField
from tubame.core import App, Done, Key, KeyCode, none
from tubame.testing import Pilot


def test_edit_and_accept() -> None:
    editor = App[str, str | None](
        initial="",
        view=lambda name: Form("form", TextField("name", name, on_change=str), on_submit=None),
        update=lambda old, new: Done(old) if new is None else (new, none()),
    )
    screen = Pilot(editor, columns=32, rows=6)
    screen.expect_focus("form", "name")
    screen.press("a", Key("a", ctrl=True))
    screen.paste("Kyoto")
    screen.expect_text("Kyoto")
    screen.press(KeyCode.ENTER)
    assert screen.done and screen.state.model == "Kyoto"


test_edit_and_accept()
```

`press("a", "b", KeyCode.TAB)` delivers three events. For modifiers use
`Key("a", ctrl=True)`. `paste("ab")` is one event. Use `click(x, y)` for
a primary press or `mouse(Mouse(...))` for a wheel step, drag or release.
Coordinates are zero-based. The default is `FullScreen(mouse=True)` at
80×24. Pass `mode=Inline()` for inline sizing and keyboard tests.
`resize(columns, rows)` takes terminal dimensions; `screen.size` gives the
usable layout size. Inspect `screen.lines` for exact padding or
`screen.state.cells(screen.size, fill=True)` for a full grid of styles.

`expect_text` searches visible lines after trimming their trailing spaces.
`expect_focus()` checks for no focus. Assertion failures show numbered rows,
layout size, focus, cursor, selection and completion status. Use synthetic
data if test output will be shared. See the [form test](../../examples/gallery/tests/test_trip.py)
and [Checklist navigation](../../examples/gallery/tests/test_checklist.py).

### Control asynchronous results

A pilot records jobs without calling their factories. To test a completion
without waiting for I/O, supply the message your **parent** update receives.
For a local job named `load` under a child named `search`:

```python
from tubame.builtin.widgets import Button
from tubame.core import App, KeyCode, Scope, Text, Transition, View, none, task
from tubame.testing import Pilot


async def load_city() -> str:
    raise AssertionError("the simulated completion should skip this job")


search = Scope[str, str]("search", str.upper)


def search_view(city: str) -> View[str]:
    return Text(city) if city else Button("find", "Find", on_press="start")


def search_update(city: str, msg: str) -> Transition[str, str]:
    if msg == "start":
        return city, search(task(load_city, key="load"))
    return msg, none()


lookup = Pilot(App(initial="", view=search_view, update=search_update))
lookup.press(KeyCode.ENTER)
assert lookup.jobs == ((("search",), "load"),)
lookup.complete("OSAKA", key="load", path=("search",))
lookup.expect_text("OSAKA")
assert not lookup.jobs
```

Alternatively, `await lookup.run_job(key="load", path=("search",))`
would execute the pending factory, including its real effects and message
mapping. Choose one completion route per job. A running job whose owner
was removed cannot publish a stale result. The caller owns the await and
its timeout. No task or clock runs in the background.

Inspect `screen.subscriptions` for active source descriptions. Use
`screen.send(message)` to simulate a tick or stream value. This sends the
parent message directly without checking a source or consuming a job.
Test an actual source separately with `Subscription.run` and a controlled
clock or iterator. For cancellation, terminal bytes and cleanup in a live
session, keep runtime and terminal tests. See the
[dual picker scenario](../../examples/gallery/tests/test_dual_picker.py).

## Type checking and diagnostics

Annotate component results with `View[LocalMessage]`, and use
`Transition[Model, Message]` at the update boundary. For a scalar
initial value, use an explicit `App[str, Message]` or `App[int, Message]`
if the checker infers a literal model type. `View`, `Command` and
`Subscription` can each lift a local message with `.map(...)`. Mapping
a command or subscription preserves its key. Give sibling jobs distinct
keys when both must remain active.

| Symptom | Check |
| --- | --- |
| `duplicate control path` | Give siblings distinct IDs or apply a separate scope to each instance. |
| `unknown focus path` | Inspect `state.focus` and the current keys. Closed branches and inactive modal siblings cannot receive focus. |
| A shortcut never fires | Check the active group, priority bindings, editor and row bindings, in that order. |
| A timer uses an old value | Change its `revision` when captured parameters change. |
| A row callback fails the passive content check | Move the interactive child to `ForEach` or handle the action on `PressableRows`. |

## Extension boundaries

Import primitives from `tubame.core`. `tubame.core.style` re-exports the
style values, and `tubame.core.layout` also exposes layout policies. Use
`Group` with a `Layout` callable for custom placement. Construct views,
commands and subscriptions through their factories and obtain state
from the application. Projection, route records, stored views, event
envelopes, renderer caches and terminal drivers are implementation details.

Single-line
decorations and spinner frames now reject the same line boundaries
as single-line controls. For arbitrary multiline content, use `Text`,
or transform a label explicitly with `" ".join(value.splitlines())`.

## Composition notes

`view.is_passive` checks for controls, bindings and modal capture without
building rows. Use passive content inside `Pressable` and `PressableRows`.
Choose `ForEach` for a row containing several independent controls.

Try the [Checklist](../../examples/gallery/README.md)
in either terminal mode. Use `app.snapshot(model, focus=path)` for a fresh
headless state and `app.key`, `app.mouse` or `app.send` to continue a session.

Use `.scope(name)` for identity, `FocusGroup` for keyboard navigation and
`ScrollView` for a viewport. `FocusPath` names a tuple of path segments.
Styling a keyed stack before scrolling preserves bounded row generation
when coverage is known.
Spinner frames, badges and border titles now reject all Python line
boundaries, including trailing separators. Normalize external labels
or use multiline `Text`. See the [API design](../developers/specification.md#api-design-in-the-v025-draft).
