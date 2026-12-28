"""Model changes and session reuse must agree with independent headless snapshots."""

import gc
from typing import Never
from weakref import ref

import pytest

from tubame import (
    App,
    Color,
    Column,
    Done,
    FlexibleText,
    FocusGroup,
    FullScreen,
    HStack,
    Inline,
    Key,
    ListView,
    Overlay,
    Palette,
    Pressable,
    PressableRows,
    Size,
    Span,
    Style,
    Table,
    Text,
    Theme,
    Tree,
    TreeNode,
    View,
    VStack,
)
from tubame.app import Renderer


@pytest.mark.parametrize("mode", [FullScreen(), Inline(), Inline(height=5), Inline(max_height=3)])
def test_incremental_matches_cold_draws(mode: Inline | FullScreen) -> None:
    theme = Theme(primary=Color.green)
    renderer = Renderer(theme)
    for step in range(24):
        order = tuple(range(14))
        if step % 4 == 2:
            order = order[::-1]
        if step % 4 == 3:
            order = order[:-1]

        def label(i: int, step: int = step) -> View[Never]:
            text = "日本語\nwrapped" if i == 8 and step % 3 == 0 else str(i)
            return Text(Span(text, Style(bold=step % 2 == 0), f"https://example.org/{i}/{step // 3}"))

        view = Table(
            "rows",
            order,
            key=str,
            columns=(Column[int]("ID", label), Column[int]("Other", lambda _: Text("OK"))),
            on_select=int,
            height=4,
        )
        body = VStack(Text("head"), view).foreground(Palette.primary if step % 3 else Color.red).scroll(height=5)
        if step % 5 == 4:
            body = Overlay(body, Text("cover").background(Color.blue))
        app = App[int, int](initial=0, view=lambda _, body=body: body, update=lambda _, n: Done(n), theme=theme)
        state = app.start().focused("rows", str(8 + step % 3))
        columns, rows = ((26, 9), (26, 9), (13, 4), (4, 2))[step % 4]
        size = state.size(mode, columns, rows)
        expected = size, state.cells(size, fill=isinstance(mode, FullScreen))
        assert renderer.render(state, mode, columns, rows) == expected
        assert renderer.render(state, mode, columns, rows) == expected
        if step % 6 == 0:
            renderer.previous.clear()
            assert renderer.render(state, mode, columns, rows) == expected


@pytest.mark.parametrize("custom", [False, True])
def test_one_edited_row_and_no_stale_messages(custom: bool) -> None:
    def view(n: int) -> View[int]:
        if custom:
            rows = PressableRows(
                range(10),
                key=str,
                content=lambda i, _: Text(str(n) if i == 8 else str(i)).expand(),
                on_press=lambda i: n + i,
            )
            return FocusGroup("r", rows).scroll(height=4)
        return ListView(
            "r",
            range(10),
            key=str,
            content=lambda i: Text(str(n) if i == 8 else str(i)),
            on_select=lambda i: n + i,
            height=4,
        )

    app = App[int, int](initial=0, view=view, update=lambda _, i: Done(i))
    renderer = Renderer(app.theme)
    first = app.start().focused("r", "9")
    renderer.render(first, FullScreen(), 25, 4)
    previous = renderer.previous
    assert len(previous) == 8
    second = app.snapshot(100, first.focus)
    assert renderer.render(second, FullScreen(), 25, 4)[1] == second.cells(Size(25, 4), fill=True)
    assert previous.keys() == renderer.previous.keys()
    for key, entry in renderer.previous.items():
        assert (entry[1] is previous[key][1]) == (key[0] != ("r", "8"))
    assert app.key(second, Key("\r")) == Done(109)
    third = second.focused("r", "8")
    renderer.render(third, FullScreen(), 25, 4)
    assert all(path != ("r", "9") for path, _ in renderer.previous)
    other = Renderer(app.theme)
    other.render(third, FullScreen(), 25, 4)
    assert all(other.previous[k][1] is not v[1] for k, v in renderer.previous.items())


def test_partial_failure_does_not_publish_or_retain_handlers() -> None:
    class Model:
        pass

    def view(m: Model) -> View[Model]:
        return Pressable("p", lambda _: Text(str(type(m).__name__)), on_press=m)

    renderer = Renderer(Theme())
    app = App(initial=Model(), view=view, update=lambda _, m: Done(m))
    weak = ref(app.initial)
    renderer.render(app.start(), FullScreen(), 12, 1)
    del app
    gc.collect()
    assert weak() is None
    previous = renderer.previous
    assert previous

    def fail(_: int) -> tuple[Span, ...]:
        raise ValueError("aborted")

    invalid = VStack(Pressable("q", Text("new"), on_press=1), FlexibleText(fail, 1))
    broken = App[int, int](initial=0, view=lambda _: invalid, update=lambda _, n: Done(n))
    with pytest.raises(ValueError, match="aborted"):
        renderer.render(broken.start(), FullScreen(), 12, 2)
    assert renderer.previous is previous
    empty = App[int, int](initial=0, view=lambda _: Text("done"), update=lambda _, n: Done(n))
    renderer.render(empty.start(), FullScreen(), 12, 2)
    assert not renderer.previous


def test_style_inheritance_repaints_reused_box_and_flexible_content_changes() -> None:
    renderer = Renderer(Theme())

    def view(n: int) -> View[int]:
        fixed = Pressable("fixed", Text("fixed"), on_press=n)
        flexible = Pressable("dynamic", FlexibleText(lambda w: (Span(f"{n}/{w}"),), 8), on_press=n)
        return VStack(fixed, flexible).foreground(Color.green if n else Color.red)

    app = App[int, int](initial=0, view=view, update=lambda _, n: Done(n))
    initial = app.start()
    first = renderer.render(initial, FullScreen(), 10, 2)[1]
    original = renderer.previous
    assert original and all(path == ("fixed",) for path, _ in original)
    changed = app.snapshot(1, initial.focus)
    second = renderer.render(changed, FullScreen(), 10, 2)[1]
    assert second == changed.cells(Size(10, 2), fill=True)
    assert first[0][0].style.foreground == Color.red
    assert second[0][0].style.foreground == Color.green
    assert first[1][0].text == "0" and second[1][0].text == "1"
    assert all(renderer.previous[k][1] is v[1] for k, v in original.items())


@pytest.mark.parametrize("kind", ["list", "table", "tree"])
def test_rebuilt_collections_release_previous_handlers(kind: str) -> None:
    class Owner:
        def select(self, item: int) -> "Owner":
            return self

        def toggle(self, key: str, opened: bool) -> "Owner":
            return self

    def view(owner: Owner) -> View[Owner]:
        if kind == "tree":
            roots = (TreeNode("a", "One", 1, (TreeNode("b", "Two", 2),)),)
            return Tree("r", roots, expanded=frozenset({"a"}), on_select=owner.select, on_toggle=owner.toggle, height=1)
        if kind == "table":
            return Table(
                "r",
                (1, 2),
                columns=(Column[int]("ID", lambda i: Text(str(i))),),
                key=str,
                on_select=owner.select,
                height=1,
            )
        return ListView("r", (1, 2), key=str, content=lambda i: Text(str(i)), on_select=owner.select, height=1)

    app = App(initial=Owner(), view=view, update=lambda _, owner: Done(owner))
    renderer = Renderer(app.theme)
    first = app.snapshot(Owner(), None)
    weak = ref(first.model)
    renderer.render(first, FullScreen(), 24, 4)
    second = app.snapshot(Owner(), first.focus)
    renderer.render(second, FullScreen(), 24, 4)
    for key in (" ", "\r"):
        assert app.key(first, key) == Done(first.model)
        assert app.key(second, key) == Done(second.model)
    del first
    gc.collect()
    assert weak() is None


def test_failed_intrinsic_probe_does_not_publish_partial_measurements() -> None:
    def view(revision: int) -> View[int]:
        def label(i: int) -> View[Never]:
            if i == 100 and revision < 0:
                raise ValueError("failed width probe")
            return Text("x" * revision if i == 100 else str(i))

        rows = ListView("rows", range(150), key=str, content=label, on_select=int, height=3)
        return HStack(rows, Text("|"))

    app = App[int, int](initial=8, view=view, update=lambda _, i: Done(i))
    renderer = Renderer(app.theme)
    first = renderer.render(app.start(), FullScreen(), 32, 5)
    previous = renderer.previous
    with pytest.raises(ValueError, match="failed width probe"):
        renderer.render(app.snapshot(-1, None), FullScreen(), 32, 5)
    assert renderer.previous is previous
    changed = app.snapshot(15, None)
    second = renderer.render(changed, FullScreen(), 32, 5)
    assert second != first
    assert second[1] == changed.cells(second[0], fill=True)
    assert second[1][0][17].text == "|"


def test_offscreen_cell_changes_resize_table_in_both_modes() -> None:
    def view(width: int) -> View[int]:
        def cell(i: int) -> View[Never]:
            return Text("x" * width if i == 0 else "a")

        rows = range(int(width == 0), 100)
        table = Table(
            "r",
            rows,
            key=str,
            columns=(Column[int]("A", cell), Column[int]("B", lambda _: Text("b"))),
            on_select=int,
            height=3,
        )
        return HStack(table, Text("|"))

    app = App[int, int](initial=10, view=view, update=lambda _, msg: Done(msg))
    renderer = Renderer(app.theme)
    for mode in (FullScreen(), Inline(), Inline(height=6)):
        for width in (10, 2, 15, 0):
            state = app.snapshot(width, ("r", "99"))
            size, frame = renderer.render(state, mode, 61, 8)
            x = 3 + 2 * max(1, width)
            assert frame[0][x].text == "|"
            assert state.hit_test(size, x - 1, 3) == state.focus
            assert frame == state.cells(size, fill=isinstance(mode, FullScreen))
