import pytest

from tubame import (
    App,
    Button,
    Color,
    Done,
    FocusGroup,
    Key,
    KeyCode,
    Mouse,
    MouseButton,
    Overlay,
    ScrollView,
    Size,
    State,
    Step,
    Text,
    TextField,
    View,
    VStack,
    none,
)


def ongoing[S, M](step: Step[S, M]) -> State[S, M]:
    assert not isinstance(step, Done)
    return step[0]


def test_text_edit_and_visible_caret() -> None:
    app = App[str, str](
        initial="日本", view=lambda s: TextField("q", s, on_change=str), update=lambda _, s: (s, none())
    )
    state = app.start()
    assert "_" in state.lines(Size(3, 1))[0]
    for key in (Key(KeyCode.LEFT), "a", Key(KeyCode.DELETE), Key(KeyCode.HOME), "b"):
        state = ongoing(app.key(state, key))
    assert state.model == "b日a"
    assert state.lines(Size(20, 1)) == ("> b_日a",)
    state = ongoing(app.key(state, Key(KeyCode.END)))
    assert ongoing(app.key(state, "\x7f")).model == "b日"


def test_requested_focus_and_modal_restore() -> None:
    def view(m: int) -> View[int]:
        base = VStack(Button("a", "A", on_press=1), Button("b", "B", on_press=2))
        if m != 2:
            return base
        return Overlay(base, FocusGroup("dialog", Button("cancel", "Back", on_press=0), modal=True))

    app = App[int, int](
        initial=0, view=view, update=lambda _, m: (m, none()), focus=lambda m: ("b",) if m == 1 else None
    )
    state = ongoing(app.key(app.start(), "\r"))
    assert state.focus == ("b",)
    assert ongoing(app.send(state.focused("a"), 1)).focus == ("a",)
    modal = ongoing(app.key(state, "\r"))
    assert modal.focus == ("dialog", "cancel")
    with pytest.raises(ValueError):
        modal.focused("a")
    assert ongoing(app.key(modal, "\r")).focus == ("b",)


def test_nested_scroll_hit_and_mapping() -> None:
    entries = VStack(*(Button(str(i), f"日{i}", on_press=i) for i in range(6)))
    content = ScrollView(VStack(Text("Title"), ScrollView(entries, height=3)), height=2).scope("inner").map(str)
    app = App[int, str](initial=0, view=lambda _: content, update=lambda _, s: Done(int(s)))
    state = app.start().focused("inner", "5")
    size = Size(12, 2)
    assert state.lines(size) == ("  [日4]", "> [日5]")
    assert state.hit_test(size, 4, 1) == ("inner", "5")
    assert state.hit_test(size, 0, 2) is None
    assert app.mouse(state, Mouse(3, 0), size) == Done(4)
    prev = ongoing(app.mouse(state, Mouse(3, 0, MouseButton.WHEEL_UP), size))
    assert prev.focus == ("inner", "4")
    assert state.focus == ("inner", "5")


def test_hit_through_transparent_padding_only() -> None:
    def state(top: View[int]) -> State[int, int]:
        return App[int, int](
            initial=0, view=lambda _: Overlay(Button("a", "12345", on_press=0), top), update=lambda _, n: Done(n)
        ).start()

    size = Size(15, 3)
    label = Text("X").frame(width=7)
    assert state(label).hit_test(size, 2, 0) == ("a",)
    assert state(label.background(Color.red)).hit_test(size, 2, 0) is None
    assert state(Text(" ")).hit_test(size, 4, 0) is None
    assert state(Button("b", "B", on_press=1)).hit_test(size, 4, 0) == ("b",)
    assert state(Text("")).hit_test(size, -1, 1) is None


def test_scroll_offset_and_bounds() -> None:
    pane = ScrollView(Text("a\nb\nc"), height=2, offset=42)
    app = App[int, int](initial=0, view=lambda _: pane, update=lambda _, m: Done(m))
    assert app.start().lines(Size(10, 5)) == ("b", "c")
    with pytest.raises(ValueError):
        ScrollView(Text(""), height=0)
    with pytest.raises(ValueError):
        ScrollView(Text(""), height=1, offset=-1)


def test_wheel_binding_uses_hovered_path() -> None:
    view = VStack(Button("a", "A", on_press=1), Button("b", "B", on_press=2).bind(MouseButton.WHEEL_UP, 3))
    app = App[int, int](initial=0, view=lambda _: view, update=lambda _, m: Done(m))
    assert app.mouse(app.start(), Mouse(0, 1, MouseButton.WHEEL_UP), Size(12, 2)) == Done(3)


def test_modal_blocks_background_input_and_shortcuts() -> None:
    base = Button("outside", "Do not activate", on_press=1).bind(Key("q"), 2)
    dialog = FocusGroup("modal", Button("ok", "OK", on_press=3), modal=True)
    app = App[int, int](initial=0, view=lambda _: Overlay(base, dialog), update=lambda _, m: Done(m))
    state = app.start()
    assert state.hit_test(Size(22, 2), 0, 0) is None
    assert ongoing(app.key(state, "q")) == state
    assert app.key(state, "\r") == Done(3)


def test_reused_scopes_hit_only_visible_wide_cells() -> None:
    button = Button("ok", "日", on_press=1)
    app = App[int, int](
        initial=0, view=lambda _: VStack(button.scope("top"), button.scope("bottom")), update=lambda _, m: Done(m)
    )
    state = app.start()
    assert state.hit_test(Size(7, 2), 4, 0) == ("top", "ok")
    assert state.hit_test(Size(7, 2), 4, 1) == ("bottom", "ok")
    assert state.focused("bottom", "ok").hit_test(Size(7, 1), 4, 0) == ("bottom", "ok")
