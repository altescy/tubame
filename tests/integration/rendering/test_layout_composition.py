from typing import assert_type

from tubame.builtin.layout import Grid, HStack, Overlay, VStack, ZStack
from tubame.builtin.widgets import Button
from tubame.core import Alignment, App, Color, Done, Size, Spacer, Text, View


def lines(view: View[int], w: int = 10, h: int = 8) -> tuple[str, ...]:
    return App[int, int](initial=0, view=lambda _: view, update=lambda _, m: Done(m)).start().lines(Size(w, h))


def test_constraints_and_weighted_expansion() -> None:
    assert lines(Text("abcd").frame(max_width=2, min_height=3, alignment=Alignment.bottom)) == ("  ", "ab", "cd")
    assert lines(HStack(Text("a").expand(), Text("b").expand(weight=3))) == ("a  b      ",)
    assert lines(VStack(Text("a").expand(horizontal=False, vertical=True), Spacer(), Text("b")), h=5) == (
        "a",
        " ",
        " ",
        " ",
        "b",
    )
    assert lines(HStack(Text("a"), Text("b\nc"), alignment=Alignment.bottom)) == (" b", "ac")
    assert lines(VStack(Text("a"), Text("abc"), alignment=Alignment.trailing)) == ("  a", "abc")


def test_layers_transparency_and_wide_overwrite() -> None:
    assert lines(ZStack(Text("abcdef"), Text("x").frame(width=4))) == ("axcdef",)
    assert lines(Overlay(Text("abcdef"), Text("x").frame(width=4).background(Color.blue))) == ("ax   f",)
    assert lines(Overlay(Text("abcdef"), Text(" "))) == ("ab def",)
    assert lines(Overlay(Text("日本"), Text("x"))) == (" x本",)
    assert lines(Overlay(Text("日本"), Text("xy"))) == (" xy ",)
    assert lines(Overlay(Text("a"), Text("long"))) == ("l",)


def test_grid_reflow_preserves_selection_and_types() -> None:
    grid = Grid(Button("a", "A", on_press=1), Button("b", "B", on_press=2), min_width=6, gap=1)
    assert_type(grid, View[int])
    app = App[int, int](initial=0, view=lambda _: grid, update=lambda _, m: Done(m))
    step = app.key(app.start(), "\t")
    assert not isinstance(step, Done)
    state = step[0]
    assert state.focus == ("b",)
    assert state.lines(Size(13, 3)) == ("  A    › B   ",)
    assert state.lines(Size(12, 1)) == ("› B         ",)
    assert app.key(state, "\r") == Done(2)


def test_small_proposals_keep_cell_invariants() -> None:
    view = Grid(
        Overlay(Text("界界界"), Text("A").border()),
        ZStack(Text("xyz"), Text("日")),
        Text("abc").expand(),
        min_width=3,
        gap=1,
    )
    state = App[int, int](initial=0, view=lambda _: view, update=lambda _, m: Done(m)).start()
    for w in range(18):
        for h in range(7):
            frame = state.cells(Size(w, h))
            assert len(frame) <= h
            for row in frame:
                assert len(row) <= w
                for i, c in enumerate(row):
                    if c.width == 0:
                        assert i > 0 and row[i - 1].width == 2
                    if c.width == 2:
                        assert row[i + 1].width == 0
