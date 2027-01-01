# Tubame

Build typed terminal interfaces in Python 3.13+. Add a prompt that returns a
value to your script, or run a full-screen application with keyboard and
mouse input. Tubame uses only the standard library at runtime.

![Gallery showing the itinerary and progress panels on day two of a trip](docs/images/gallery.png)

## Try it in a terminal

From a checkout with [uv](https://docs.astral.sh/uv/), run:

```sh
uv run --project examples/gallery --frozen python -m gallery
```

Press **Down**, then **Enter**. One message advances the day in both panels.
**Ctrl+G** shows the Python source, **Ctrl+R** opens the page list and
**Esc** exits. Use a UTF-8, xterm-compatible terminal on macOS or Linux.

## How it works

- **Keep state in a model.** `view` describes the screen. Controls send typed
  messages to `update`, which returns a new model and a command or finishes
  with `Done`. Tubame runs jobs and manages the terminal.
- **Choose the controls.** [Builtin](docs/users/api.md#builtin-and-testing)
  provides forms, tables and dialogs. Build your own with the same
  [Core](docs/users/api.md#core) primitives. Compare Gallery's
  [route form](examples/gallery/src/gallery/trip.py) and
  [Core-only checklist](examples/gallery/src/gallery/checklist.py).
- **Test without a terminal.** [Pilot](docs/users/api.md#test-an-application-without-a-terminal)
  drives keys, mouse clicks, paste and background jobs. Assert on the model,
  visible text or focus path.

## An inline counter

Save this as `counter.py` in the checkout root and run `uv run --frozen python counter.py`.
The application occupies a few lines and returns the final count to the caller.

```python
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import assert_never

from tubame.builtin.layout import HStack
from tubame.builtin.widgets import Button
from tubame.core import App, Done, Inline, Text, Transition, View, none


@dataclass(frozen=True)
class Model:
    count: int = 0


# Buttons and keyboard shortcuts send the same typed messages.
class Msg(Enum):
    ADD = auto()
    ACCEPT = auto()


def view(model: Model) -> View[Msg]:
    # Build the row from the current count and bind + to the whole row.
    return HStack(
        Text(f"Count: {model.count}").bold(),
        Button("add", "+", on_press=Msg.ADD),
        Button("ok", "OK", on_press=Msg.ACCEPT),
        gap=1,
    ).bind("+", Msg.ADD)


def update(model: Model, message: Msg) -> Transition[Model, Msg]:
    match message:
        case Msg.ADD:
            # Update the model without scheduling any work.
            return replace(model, count=model.count + 1), none()
        case Msg.ACCEPT:
            # End the session and return the final model to the caller.
            return Done(model)
        case _:
            assert_never(message)


app = App(initial=Model(), view=view, update=update)

if __name__ == "__main__":
    result = app.run(Inline(keep=False))
    print("Accepted:", result.count)
```

Press `+` or activate the **+** button with Enter. Both send `Msg.ADD`.
Press Tab, then Enter to choose **OK**. `Done(model)` returns the final
model to your script.

Tubame handles terminal I/O and runs asynchronous commands. You can
[test this counter with `Pilot`](docs/users/getting-started.md#test-an-application)
without opening a terminal.

## Explore the examples

| To learn about… | Start here | Follow the source |
| --- | --- | --- |
| Returning a value to a CLI | [Counter](examples/counter/) | [Messages and update](examples/counter/src/counter/main.py) |
| Layout, input and custom controls | [Gallery](examples/gallery/) | [Interactive exhibits](examples/gallery/src/gallery/pages.py) |
| Background jobs and subscriptions | [Pulse](examples/pulse/) | [Composing live services](examples/pulse/src/pulse/main.py) |
| Multiple panes, large lists and Git operations | [Gitstage](examples/gitstage/) | [Selection and navigation](examples/gitstage/src/gitstage/navigation.py) |

![Gitstage with a file list, branches, commits and an unstaged Python diff](docs/images/gitstage.png)

Gitstage runs real Git commands. Try it in a disposable checkout:

```sh
uv run --project examples/gitstage --frozen python -m gitstage /path/to/checkout
```

Choose a modified file and press **Enter** to inspect its hunks. **Esc**
leaves the review without staging changes. Press **?** for shortcuts.

[Getting started](docs/users/getting-started.md) · [Run all examples](examples/README.md) · [API guide](docs/users/api.md) · [Framework development](docs/developers/README.md)

## License

Tubame is released under the [MIT License](LICENSE). The bundled Unicode
grapheme data is covered by the [Unicode License v3](src/tubame/core/_render/grapheme.py).
