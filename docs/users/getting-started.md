# Getting started

## Start with the package

Already have a wheel or source distribution? Install it in a Python 3.13+
virtual environment with `python -m pip install /path/to/archive` (use the
actual `.whl` or `.tar.gz` path). Follow the [standalone counter and test](package.md).
The examples and locked development environment below require a checkout.

## Try it locally

Use a UTF-8 terminal on macOS or Linux. From a checkout with [uv](https://docs.astral.sh/uv/):

```sh
uv sync --frozen
uv run --project examples/gallery --frozen python -m gallery
uv run --project examples/counter --frozen python -m counter
```

Start with the [Gallery](../../examples/gallery/README.md). Press Down and Enter
to advance the trip and see two panels update together. Ctrl+N switches
pages, Ctrl+G shows the current page's source and Ctrl+T switches themes.
Choose **Preferences** to compare focus, selection and spacing. Ctrl+K
toggles compact controls. Escape exits.

Read [Counter](../../examples/counter/README.md) for the update loop.
For a custom interface, open **Workflows → Checklist** in Gallery and press
`a`. Compare [the Core-only editor](../../examples/gallery/src/gallery/checklist.py)
with [the standard route form](../../examples/gallery/src/gallery/trip.py).
See the [examples index](../../examples/README.md) for controls and source links.

Tubame targets xterm-compatible terminals and adapts to live size changes.
`FullScreen()` fills every cell and restores the shell on exit. `Inline()`
adapts to changing content, including asynchronous results. Use `Inline(max_height=12)`
to cap growth or `Inline(height=12)` to request a fixed viewport. Shrinking
clears unused lines. Inline drawing pauses during resize bursts. Terminal
reflow may move earlier inline output into scrollback before a resize is reported.
Text uses Unicode 16 grapheme boundaries and Python's Unicode width data. Complex emoji and terminal-specific
width settings can produce different results.

## A counter that returns its result

Save the following as `counter.py`. This version of the [first application](package.md)
uses a separate type for each message. If you add a new message to `Msg`,
a type checker can flag the missing case at `assert_never(msg)`.
Run it with `python counter.py` in an environment with Tubame installed.

```python
from dataclasses import dataclass, replace
from typing import assert_never

from tubame.builtin.layout import HStack
from tubame.builtin.widgets import Button
from tubame.core import App, Done, Inline, Text, Transition, View, none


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

## Test an application

Use [`Pilot`](api.md#test-an-application-without-a-terminal) to drive
the same counter without a terminal. Save this as `check_counter.py` next to
`counter.py` and run `python check_counter.py`:

```python
from counter import app
from tubame.core import KeyCode
from tubame.testing import Pilot

screen = Pilot(app)
screen.press(KeyCode.ENTER, KeyCode.TAB)
screen.expect_text("Count: 1")
screen.expect_focus("ok")
screen.press(KeyCode.ENTER)
assert screen.done and screen.state.model.count == 1
```

Jobs wait for an explicit completion. See [testing asynchronous results](api.md#control-asynchronous-results).
