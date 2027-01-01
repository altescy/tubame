# Tubame

Tubame is a typed, functional terminal UI framework for Python 3.13 or later.
Use it on macOS or Linux with a UTF-8, xterm-compatible terminal. The
runtime uses only the standard library.

## First application

With Tubame installed, save this example as `counter.py`. Run it with
`python counter.py` in an interactive terminal. Press Enter twice to add
two, Tab to focus **OK**, then Enter to return the count to the caller.

```python
from tubame.builtin.layout import HStack
from tubame.builtin.widgets import Button
from tubame.core import App, Done, Inline, Text, Transition, View, none


def view(count: int) -> View[str]:
    return HStack(
        Text(f"Count: {count}"),
        Button("add", "+", on_press="add"),
        Button("ok", "OK", on_press="accept"),
        gap=1,
    )


def update(count: int, message: str) -> Transition[int, str]:
    if message == "accept":
        return Done(count)
    return count + 1, none()


app = App(initial=0, view=view, update=update)

if __name__ == "__main__":
    print("Accepted:", app.run(Inline(keep=False)))
```

The integer is the model. Each button sends a message to `update`.
Returning a new model and `none()` redraws the view with no additional
work. `Done(count)` ends the session. `Inline(keep=False)` clears the
controls before `print` writes the result. To use the alternate screen,
import `FullScreen` and pass `FullScreen()` to `app.run`.

## Test without a terminal

Save this next to `counter.py` as `check_counter.py` and run
`python check_counter.py`. It needs no test runner or terminal device.

```python
from counter import app
from tubame.core import KeyCode
from tubame.testing import Pilot

screen = Pilot(app)
screen.press(KeyCode.ENTER, KeyCode.ENTER, KeyCode.TAB)
screen.expect_text("Count: 2")
screen.expect_focus("ok")
screen.press(KeyCode.ENTER)
assert screen.done and screen.state.model == 2
```

`Pilot` uses the same application transitions as the live session. It
starts in full-screen mode with mouse support. Use `mode=Inline()` to
test inline sizing. Jobs wait for explicit completion.

Windows and inline mouse input are outside the supported scope. Character
widths can vary with the terminal, font and Python Unicode database.

## License

Tubame is released under the MIT License. The bundled Unicode grapheme
data is covered by the Unicode License v3. The full notice is included
alongside the data in `tubame/core/_render/grapheme.py`.
