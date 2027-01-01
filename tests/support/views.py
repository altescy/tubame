"""Exercise one view through a public application session."""

from tubame.core import App, Done, FocusPath, Key, KeyCode, State, View


def host[M](view: View[M]) -> App[M | None, M]:
    return App(initial=None, view=lambda _: view, update=lambda _, message: Done(message))


def snapshot[M](view: View[M], focus: FocusPath | None = None) -> State[M | None, M]:
    return host(view).snapshot(None, focus=focus)


def message[M](view: View[M], focus: FocusPath | None, key: str | KeyCode | Key) -> M | None:
    app = host(view)
    state = app.snapshot(None, focus=focus)
    assert state.focus == focus
    result = app.key(state, key)
    assert isinstance(result, Done), "expected the control to emit a message"
    return result.model


def navigate[M](view: View[M], focus: FocusPath, key: str | KeyCode | Key) -> FocusPath | None:
    app = host(view)
    state = app.snapshot(None, focus=focus)
    assert state.focus == focus
    result = app.key(state, key)
    assert not isinstance(result, Done), "navigation unexpectedly emitted a message"
    return result[0].focus
