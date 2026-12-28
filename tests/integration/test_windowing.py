"""Compare focus-following windows with an equivalent unoptimized custom stack."""

from random import Random
from typing import Never

import pytest

from tubame import (
    App,
    Button,
    Child,
    Color,
    Column,
    Done,
    EditableText,
    FocusGroup,
    Grid,
    Group,
    HStack,
    Inline,
    Key,
    KeyCode,
    ListView,
    Mouse,
    MouseButton,
    Overlay,
    Plan,
    Pressable,
    PressableRows,
    Proposal,
    ScrollView,
    Size,
    Span,
    State,
    Table,
    Text,
    Theme,
    Tree,
    TreeNode,
    View,
    VStack,
)
from tubame.app import inline_frame
from tubame.layout import Stack


def eager(p: Proposal, children: tuple[Child, ...]) -> Plan:
    return Stack("y")(p, children)


def state[M](view: View[M]) -> State[int, M]:
    return App[int, M](initial=0, view=lambda _: view, update=lambda n, _: Done(n)).start()


def test_variable_rows_match_full_traversal() -> None:
    rng = Random(812)
    labels = ("", "日", "a\nb", "x" * 45, "e\u0301日本", "a\n\nb\nc")
    for case in range(90):
        count = rng.randrange(5, 13)
        height = rng.randrange(1, count)
        focus = str(rng.randrange(count))
        size = Size(rng.randrange(1, 45), rng.randrange(1, 9))

        def item(i: int) -> View[Never]:
            value = Span(rng.choice(labels), link="https://example.org" if i % 2 else None)
            body = Text(value)
            if i % 5 == 0:
                body = body.frame(height=0)
            if i % 4 != 0:
                body = body.expand()
            return body

        bodies = tuple(map(item, range(count)))
        rows = tuple(Pressable(str(i), body, on_press=i) for i, body in enumerate(bodies))

        def display(i: int, active: bool, bodies: tuple[View[Never], ...] = bodies) -> View[Never]:
            return bodies[i].reverse() if active else bodies[i]

        indexed = PressableRows(range(count), key=str, content=display, on_press=int)

        def render(stack: View[int], case: int = case, height: int = height, focus: str = focus) -> State[int, int]:
            body = FocusGroup("id", ScrollView(stack, height=height))
            if case % 3 == 0:
                body = HStack(body, Text("|"))
            elif case % 3 == 1:
                body = ScrollView(VStack(Text("Title"), body), height=3)
            if case % 4 == 0:
                body = Overlay(body, Text("日").background(Color.red))
            return state(body.scope("outer")).focused("outer", "id", focus)

        expected = render(Group(eager, *rows))
        mode = Inline(max_height=size.height)
        x, y = rng.randrange(size.width), rng.randrange(size.height)
        for actual in (render(VStack(*rows)), render(indexed)):
            assert actual.cells(size, fill=True) == expected.cells(size, fill=True)
            assert inline_frame(actual, mode, size.width + 1, size.height, theme=Theme()) == inline_frame(
                expected, mode, size.width + 1, size.height, theme=Theme()
            )
            assert actual.hit_test(size, x, y) == expected.hit_test(size, x, y)


def test_natural_probe_includes_widest_hidden_row() -> None:
    labels = ("A" * 45, *(f"Job {i:06d}" for i in range(1, 9)))
    columns = (
        Column[int]("ID", lambda i: Text(str(i))),
        Column[int]("Name", lambda i: Text(labels[i])),
        Column[int]("Status", lambda _: Text("OK")),
    )
    table = Table("t", range(9), key=str, columns=columns, on_select=int, height=4)
    view = state(HStack(table, Text("|"))).focused("t", "8")
    assert view.lines(Size(80, 5))[0].index("|") == 79
    assert view.hit_test(Size(80, 5), 1, 4) == ("t", "8")


def test_full_routes_survive_slicing_reorder_and_replacement() -> None:
    def view(values: tuple[int, ...]) -> View[int]:
        return ListView("items", values, key=str, content=lambda i: Text(str(i)), on_select=int, height=3)

    items = tuple(range(100))
    app = App[tuple[int, ...], int](initial=items, view=view, update=lambda _, i: Done((i,)))
    last = app.start().focused("items", "99")
    size = Size(12, 3)
    assert last.hit_test(size, 11, 0) == ("items", "97")
    assert app.mouse(last, Mouse(11, 0, MouseButton.LEFT), size) == Done((97,))
    assert last.dispatch("\t")[0] == ("items", "0")
    assert last.dispatch(Key(KeyCode.UP))[0] == ("items", "98")
    moved = app.snapshot(tuple(reversed(items)), last.focus)
    assert moved.hit_test(size, 1, 0) == last.focus
    removed = app.snapshot(items[:-1], last.focus)
    assert removed.focus == ("items", "0")
    assert removed.hit_test(size, 1, 0) == removed.focus


def test_tree_branch_bindings_and_inactive_group() -> None:
    forest = tuple(TreeNode(str(i), str(i), i) for i in range(12)) + (
        TreeNode("branch", "Branch", 12, (TreeNode("leaf", "Leaf", 13),)),
    )
    tree = Tree(
        "tree",
        forest,
        expanded=frozenset(),
        on_toggle=lambda _, opened: 100 if opened else 101,
        on_select=int,
        height=2,
    )
    app = App[int, int](
        initial=0, view=lambda _: VStack(Button("outside", "Top", on_press=-1), tree), update=lambda _, n: Done(n)
    )
    size = Size(16, 3)
    assert app.start().hit_test(size, 0, 1) == ("tree", "0")
    last = app.start().focused("tree", "branch")
    assert last.hit_test(size, 0, 2) == last.focus
    assert app.key(last, " ") == Done(100)
    assert app.key(last, "\r") == Done(12)


def test_caret_and_nested_selection_keep_original_coordinates() -> None:
    for controls in (
        tuple(EditableText(str(i), "line\nsecond\nthird", on_change=str, multiline=True) for i in range(6)),
        tuple(VStack(Text("label"), Button(str(i), "ok", on_press=str(i))) for i in range(6)),
    ):
        for i in range(6):
            full = state(Group(eager, *controls).scroll(height=3)).focused(str(i))
            actual = state(VStack(*controls).scroll(height=3)).focused(str(i))
            assert actual.cells(Size(8, 2)) == full.cells(Size(8, 2))


def test_window_fallback_builds_hidden_content_when_required() -> None:
    built: set[int] = set()

    def label(item: int) -> View[Never]:
        built.add(item)
        return Text(str(item))

    view = ListView("rows", range(10), key=str, content=label, on_select=int, height=3)
    first = state(view)
    size = Size(12, 3)
    first.cells(size)
    assert built == {0, 1, 2}
    built.clear()
    last = state(HStack(view, Text("|"))).focused("rows", "9")
    last.cells(size)
    assert built == set(range(10))


def test_public_rows_and_list_view_do_the_same_work() -> None:
    items = tuple(range(1000))
    size = Size(27, 5)
    marker, indent = Text("> "), Text("  ")

    def observe(custom: bool) -> tuple[State[int, int], list[int]]:
        built: list[int] = []

        def label(i: int) -> View[Never]:
            built.append(i)
            return Text(f"Job {i}\n日本語" if i % 5 == 0 else str(i))

        def display(i: int, active: bool) -> View[Never]:
            line = HStack(marker if active else indent, label(i).expand())
            return line.reverse() if active else line

        if custom:
            rows = PressableRows(items, key=str, content=display, on_press=int)
            body = FocusGroup("r", ScrollView(rows, height=5))
        else:
            body = ListView("r", items, key=str, content=label, on_select=int, height=5)
        return state(HStack(body.frame(width=26), Text("|")).scope("pane")), built

    standard, left = observe(False)
    custom, right = observe(True)
    assert not left and not right
    for i in (0, 500, 999):
        path = ("pane", "r", str(i))
        a, b = standard.focused(*path), custom.focused(*path)
        left.clear()
        right.clear()
        for event in (Key("\t"), Key(KeyCode.UP), Key("\r")):
            assert a.dispatch(event) == b.dispatch(event)
        assert not left and not right
        assert a.cells(size) == b.cells(size)
        assert left == right and i in left and len(left) <= size.height
        assert a.hit_test(size, 25, 4) == b.hit_test(size, 25, 4)
        assert left == right and len(left) <= 2 * size.height


def test_bounded_panes_keep_offscreen_rows_lazy_across_resizes() -> None:
    built: list[int] = []

    def label(i: int) -> View[Never]:
        built.append(i)
        return Text("x" * 62 if i == 0 else str(i))

    rows = ListView("rows", range(100), key=str, content=label, on_select=int, height=3)
    for body in (HStack(rows.frame(max_width=40), Text("|")), Grid(rows, Text("|"), columns=2)):
        last = state(body).focused("rows", "99")
        for width in (80, 24, 80):
            built.clear()
            lines = last.lines(Size(width, 4))
            assert set(built) == {97, 98, 99}
            assert lines[-1].startswith("> 99")
            assert last.hit_test(Size(width, 4), 0, 2) == last.focus


def test_intrinsic_width_scans_hidden_rows_once_and_expires_after_the_draw() -> None:
    built: list[int] = []

    def label(i: int) -> View[Never]:
        built.append(i)
        return Text("日" * 12 if i == 130 else str(i))

    rows = ListView("r", range(200), key=str, content=label, on_select=int, height=4)
    current = state(HStack(rows, Text("|"))).focused("r", "99")
    for height in (4, 5):
        built.clear()
        assert current.lines(Size(60, height))[0].index("|") == 26
        assert sorted(built) == list(range(200))
    built.clear()
    expanded = state(HStack(rows.expand(), Text("|"), gap=1)).focused("r", "99")
    assert expanded.lines(Size(60, 5))[0].index("|") == 59
    assert built == [96, 97, 98, 99]


def test_intrinsic_batch_uses_final_row_offer_for_custom_layouts() -> None:
    def variable(p: Proposal, children: tuple[Child, ...]) -> Plan:
        width = 1 if p.height is None else 35
        return Plan(Size(width if p.width is None else min(width, p.width), 1), ())

    def label(i: int) -> View[Never]:
        return Group(variable) if i == 65 else Text(str(i))

    rows = ListView("r", range(140), key=str, content=label, on_select=int, height=3)
    current = state(HStack(rows, Text("|"))).focused("r", "139")
    assert current.lines(Size(60, 5))[0].index("|") == 37
    assert current.hit_test(Size(60, 5), 36, 2) == current.focus


def test_composite_panes_scan_once_and_keep_their_own_widths() -> None:
    table_calls: list[int] = []
    grid_calls: list[int] = []

    def cell(i: int) -> View[Never]:
        table_calls.append(i)
        return Text("字" * 6 if i == 127 else str(i))

    def row(i: int, active: bool) -> View[Never]:
        grid_calls.append(i)
        grid = Grid(Text("x" * 9 if i == 65 else str(i)), Text("x"), columns=2, min_width=1, gap=2)
        return grid.reverse() if active else grid

    table = Table(
        "t",
        range(150),
        key=str,
        columns=(Column[int]("A", cell), Column[int]("B", lambda _: Text("b"))),
        on_select=int,
        height=4,
    )
    custom = FocusGroup("g", PressableRows(range(150), key=str, content=row, on_press=int).scroll(height=3))
    nested = ScrollView(VStack(Text("Title"), custom), height=4, offset=None)
    current = state(HStack(table, Text("|"), nested, Text("!"))).focused("g", "149")
    size = Size(75, 9)
    frame = current.cells(size, fill=True)
    assert frame[0][27].text == "|" and frame[0][48].text == "!"
    assert sorted(table_calls) == sorted(grid_calls) == list(range(150))
    assert current.hit_test(size, 47, 3) == current.focus
    assert current.hit_test(size, 26, 1) == ("t", "0")


def test_composite_intrinsic_sizes_match_full_placement() -> None:
    def reference(p: Proposal, children: tuple[Child, ...]) -> Plan:
        return Stack("x", gap=1)(p, children)

    def label(i: int) -> View[Never]:
        return Text("e\u0301日本語\nxy" if i % 3 == 0 else "a" * i)

    for columns in (None, 1, 2, 5):

        def row(i: int, columns: int | None = columns) -> View[Never]:
            return Grid(label(i), Text("b"), Text(""), columns=columns, min_width=2, gap=2)

        rows = ListView("r", range(12), key=str, content=row, on_select=int, height=3)
        body = VStack(Text("Head"), rows, Text("End"), gap=1)
        for pane in (
            body,
            body.frame(min_width=15, max_height=4),
            ScrollView(body, height=4, offset=2, follow_focus=False),
        ):
            siblings = (Text("a"), pane, Text("|"))
            full = state(Group(reference, *siblings)).focused("r", "9")
            actual = state(HStack(*siblings, gap=1)).focused("r", "9")
            for size in (Size(1, 1), Size(17, 4), Size(60, 8)):
                assert actual.cells(size, fill=True) == full.cells(size, fill=True)
                assert actual.hit_test(size, 3, 2) == full.hit_test(size, 3, 2)


def test_intrinsic_probes_validate_opaque_descendants_in_grid_rows() -> None:
    def invalid(p: Proposal, children: tuple[Child, ...]) -> Plan:
        # Only an intrinsic probe of the hidden cell encounters this error.
        return Plan(Size(1, 1), ())

    def cell(i: int) -> View[Never]:
        return Group(invalid, Text("hidden")) if i == 65 else Text(str(i))

    rows = Table("r", range(130), key=str, columns=(Column[int]("Label", cell),), on_select=int, height=3)
    size = Size(50, 6)
    assert state(rows).lines(size)[0].strip() == "Label"
    with pytest.raises(ValueError, match="one slot per child"):
        state(HStack(rows, Text("|"))).cells(size)
