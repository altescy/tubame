from typing import assert_type

from examples.counter import Model, Msg
from examples.counter import app as counter
from tubame import App, Done, FullScreen, Inline, Size

from .picker_app import Edited, InPicker, Picker, Result, app


def test_readme_counter() -> None:
    assert_type(counter, App[Model, Msg])
    for mode in (Inline(keep=False), FullScreen()):
        state = counter.start()
        size = state.size(mode, 80, 12)
        for key in ("\r", "\t"):
            step = counter.key(state, key)
            assert not isinstance(step, Done)
            state, _ = step
        assert state.lines(size) == ("Count: 1   [+] > [OK]",)
        assert counter.key(state, "\r") == Done(Model(1))


def test_picker_replay() -> None:
    def replay() -> tuple[Picker, tuple[str, ...]]:
        start = app.start()
        step = app.key(start, "!")
        assert not isinstance(step, Done)
        assert step[0].model.status == "Pending"
        size = Size(21, 3)
        assert step[0].lines(size) == step[0].lines(size)
        state = step[0]
        for msg in (Result(1, (), "offline"), Edited("e")):
            step = app.send(state, InPicker(msg))
            assert not isinstance(step, Done)
            state = step[0]
        moved = app.key(state, "\t")
        assert not isinstance(moved, Done)
        state = moved[0]
        for result in (Result(2, ("Elm", "Elixir"), "Loaded"), Result(1, (), "stale")):
            step = app.send(state, InPicker(result))
            assert not isinstance(step, Done)
            state = step[0]
        assert state.focus == ("accept",)
        assert state.model.status == "Loaded"
        assert "> [Accept]" in "".join(state.lines(size))
        return state.model, state.lines(size)

    assert replay() == replay()


def test_focus_after_reorder_removal_and_wrapping() -> None:
    step = app.send(app.start(), InPicker(Result(0, ("Elm", "Python"), "Ready")))
    assert not isinstance(step, Done)
    moved = app.key(step[0], "\t")
    assert not isinstance(moved, Done)
    focus = moved[0].focus
    assert focus == ("picker", "Elm", "row")
    step = app.send(moved[0], InPicker(Result(0, ("Python", "Elm"), "Ready")))
    assert not isinstance(step, Done)
    assert step[0].focus == focus
    assert step[0].lines(Size(4, 1))[0].startswith(">")
    selected = app.key(step[0], " ")
    assert not isinstance(selected, Done)
    assert selected[0].model.choice == "Elm"
    removed = app.send(selected[0], InPicker(Result(0, (), "Empty")))
    assert not isinstance(removed, Done)
    assert removed[0].focus == ("picker", "q")
