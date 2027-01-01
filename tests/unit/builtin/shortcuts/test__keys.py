from typing import Never, assert_type

import pytest

from tubame.builtin.layout import VStack
from tubame.builtin.shortcuts import Binding, Keymap, ShortcutBar
from tubame.builtin.widgets import TextField
from tubame.core import App, Done, Key, KeyCode, Size, Text, View


def test_map_uses_normal_control_routing_and_priority() -> None:
    field = TextField("query", "", on_change=str)
    keys = Keymap[int](Binding("x", "close", 1), Binding(Key("s", ctrl=True), "save", 2), Binding("!", "", 3))
    assert keys.hints == (("x", "close"), ("Ctrl+s", "save"))
    assert_type(keys.bind(field), View[int | str])
    for priority, expected in ((False, "x"), (True, 1)):
        app = App[str | int, str | int](
            initial="",
            view=lambda _, priority=priority: keys.bind(field, priority=priority),
            update=lambda _, msg: Done(msg),
        )
        assert app.key(app.start(), "x") == Done(expected)
        assert app.key(app.start(), "\x13") == Done(2)


def test_normalized_duplicates_and_display_override() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        Keymap(Binding("\r", "save", 1), Binding(KeyCode.ENTER, "accept", 2))
    assert Binding(KeyCode.TAB, "next", None, display="⇥").hint == ("⇥", "next")
    assert Binding(Key(KeyCode.PAGE_UP, shift=True), "extend", 1).hint == ("Shift+Page Up", "extend")


def test_bar_uses_cell_widths_and_has_no_input_routes() -> None:
    bar = ShortcutBar(("a", "界"), ("b", "ok"), ("q", "exit"), gap=1)
    assert_type(bar, View[Never])
    assert bar.is_passive
    state = App[int, int](initial=0, view=lambda _: bar, update=lambda n, _: Done(n)).start()
    assert state.lines(Size(11, 1))[0].rstrip() == "a 界 q exit"
    assert state.lines(Size(10, 1))[0].rstrip() == "q exit"
    assert state.lines(Size(4, 1))[0].rstrip() == "a 界"
    assert ShortcutBar().is_passive


def test_custom_legend_can_move_without_changing_input() -> None:
    keys = Keymap(Binding("x", "close", 1), Binding("y", "accept", 2))
    legend = VStack(*(Text(f"{label} [{key}]") for key, label in keys.hints))
    view = keys.bind(VStack(Text("Preview"), legend))
    app = App[int, int](initial=0, view=lambda _: view, update=lambda _, msg: Done(msg))
    state = app.start()
    assert tuple(line.rstrip() for line in state.lines(Size(12, 3))) == ("Preview", "close [x]", "accept [y]")
    assert app.key(state, "y") == Done(2)
