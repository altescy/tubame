# Tubame

Tubame is a typed, functional terminal UI framework for Python 3.13+.
Use it to add an interactive step to a command-line script or build a
full-screen application. It runs on macOS and Linux in a UTF-8,
xterm-compatible terminal and uses only the Python standard library at runtime.

## An inline counter

Tubame combines the Elm Architecture's message loop with SwiftUI-style
view composition. `Model` holds the application state. `view` builds the
controls from that state, and `update` handles the messages they send.

```python
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import assert_never

from tubame import App, Button, Done, HStack, Inline, Text, Transition, View, none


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

## Try the gallery

From a checkout with [uv](https://docs.astral.sh/uv/):

```sh
uv run --project examples/gallery --frozen python -m gallery
```

Press Down and Enter to see two panels update together. Ctrl+G shows
the page's source. Escape exits.

[Getting started](docs/users/getting-started.md) · [User guides](docs/users/README.md) · [Framework development](docs/developers/README.md)

## License

Tubame is released under the [MIT License](LICENSE). The bundled Unicode
grapheme data is covered by the [Unicode License v3](src/tubame/_render/grapheme.py).
