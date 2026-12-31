# Input and asynchronous work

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
focus in place. See [manual scrolling](api.md#scroll-independently-of-focus)
and the [Review example](../../examples/review/README.md). The [outline browser](../../examples/workbench/README.md)
combines editing, modal focus, scrolling and shortcuts.

## Focus and interaction

Try the [scratch note](../../examples/gallery/README.md). Use
`App(initial_focus=...)` for startup and return `request_focus("body")`
from an update for a one-time move. Scope the command at the component
boundary. Dialogs restore focus through multiple layers, and
`.disabled()` removes a subtree from navigation. Text areas support
wrapped arrow movement and primary-click placement. See the
[editing guide](api.md#focus-and-editing).

## Editing and rich content

Try the [Markdown editor](../../examples/workbench/README.md) with
`uv run --project examples/workbench --frozen python -m workbench examples/workbench/src/workbench/brief.md`. Select with
Shift+arrows or a primary drag. Ctrl+A selects all. Paste a Markdown
snippet to replace the selection in one update. The preview includes
task lists and numbered, highlighted code blocks.

Use `.style(focused=Style(bold=True))` on a control or a whole pane.
`state.focus_paths()` exposes the active traversal order for tests, and
`state.selection` exposes source offsets. See the [editing guide](api.md#focus-and-editing)
for headless paste, selection and styling.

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
[subscription contract](../developers/specification.md#subscriptions) and the
[system monitor](../../examples/pulse/README.md).

## Component ownership

Define a child's name and message conversion once. For example, [Pulse](../../examples/pulse/src/pulse/main.py)
uses `HOST = Scope("host", Host)` to wrap its child view, commands and
subscriptions. When removing a child, return `HOST.cancel_jobs()` and
omit its subscriptions. Try the [dual picker](../../examples/gallery/src/gallery/dual_picker.py)
or read the [composition guide](api.md#reuse-a-child-with-asynchronous-work).
Custom executors now receive `(path, key, factory)` in `Command.visit`.

## Correctness and runtime integrity

A session reserves its terminal before reading attributes and waits for
stream cleanup before returning. Duplicate control paths are rejected
even across nested modal layers. Use distinct `.scope()` names on
independent scroll panes when moving rows between them.

Editors keep clicks and replacements on the value's grapheme boundaries,
including next to emoji labels. A selection containing a line break changes
the caret from `_` to `=`. In [headless tests](api.md#select-replace-and-inspect),
send `Mouse(x, y, release=True)` to end a primary drag.
