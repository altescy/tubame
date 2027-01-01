from tubame.core import ControlState, Palette

"""Compare focus-following windows with an equivalent unoptimized custom stack."""

from random import Random
from typing import Never

import pytest

from tubame.builtin.layout import Grid, HStack, Overlay, VStack
from tubame.builtin.widgets import Button, Column, ListView, Table, Tree, TreeNode
from tubame.core import (
    App,
    Child,
    Color,
    Done,
    EditableText,
    FocusGroup,
    Group,
    Inline,
    Key,
    KeyCode,
    Mouse,
    MouseButton,
    Plan,
    Pressable,
    PressableRows,
    Proposal,
    ScrollView,
    Size,
    Span,
    State,
    Text,
    Theme,
    Transition,
    View,
    none,
)
from tubame.core._app import inline_frame, state_key
from tubame.core._events import Emit
from tubame.core.layout import Stack


def eager(p: Proposal, children: tuple[Child, ...]) -> Plan:
    return Stack("y")(p, children)


def state[M](view: View[M]) -> State[int, M]:
    return App[int, M](initial=0, view=lambda _: view, update=lambda n, _: Done(n)).start()


@pytest.mark.parametrize("follow", [False, True])
def test_pressable_rows_use_allocated_height_and_keep_routes(follow: bool) -> None:
    calls: list[int] = []

    def row(i: int, control: ControlState) -> View[Never]:
        calls.append(i)
        return Text(str(i)).expand().reverse(control.focused)

    rows = PressableRows(range(1000), key=str, content=row, on_press=int).bold().scope("jobs")
    pane = ScrollView(rows, height=512, follow_focus=follow)
    current = state(pane).focused("jobs", "899")
    for height in (4, 13, 2):
        calls.clear()
        size = Size(24, height)
        start = 900 - height if follow else 0
        assert [line.strip() for line in current.lines(size)] == [str(i) for i in range(start, start + height)]
        assert calls == list(range(start, start + height))
        assert current.hit_test(size, 20, height - 1) == ("jobs", str(start + height - 1))
    assert current.focus == ("jobs", "899")
    assert state_key(current, "\r")[1] == Emit(899)


@pytest.mark.parametrize("follow", [False, True])
def test_slot_height_limits_keyed_rows_even_below_declared_count(follow: bool) -> None:
    built: list[int] = []

    def label(i: int, _: ControlState) -> View[Never]:
        built.append(i)
        return Text(f"job {i}").expand()

    rows = PressableRows(range(96), key=str, content=label, on_press=int)
    body = ScrollView(rows, height=512, follow_focus=follow).frame(width=18, height=6)
    current = state(body)
    size = Size(30, 12)
    assert current.lines(size)[5].strip() == "job 5"
    assert set(built) == set(range(6))
    assert current.hit_test(size, 12, 5) == ("5",)


@pytest.mark.parametrize("follow", [False, True])
def test_variable_rows_match_full_traversal(follow: bool) -> None:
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

        def display(i: int, control: ControlState, bodies: tuple[View[Never], ...] = bodies) -> View[Never]:
            return bodies[i].reverse() if control.focused else bodies[i]

        indexed = PressableRows(range(count), key=str, content=display, on_press=int)

        def render(stack: View[int], case: int = case, height: int = height, focus: str = focus) -> State[int, int]:
            body = FocusGroup("id", ScrollView(stack, height=height, follow_focus=follow))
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
    assert app.mouse(last, Mouse(11, 0, MouseButton.LEFT), size=size) == Done((97,))
    assert state_key(last, "\t")[0] == ("items", "0")
    assert state_key(last, Key(KeyCode.UP))[0] == ("items", "98")
    moved = app.snapshot(tuple(reversed(items)), focus=last.focus)
    assert moved.hit_test(size, 1, 0) == last.focus
    removed = app.snapshot(items[:-1], focus=last.focus)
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
            full = state(ScrollView(Group(eager, *controls), height=3)).focused(str(i))
            actual = state(ScrollView(VStack(*controls), height=3)).focused(str(i))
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
    marker, indent = Text("› "), Text("  ")

    def observe(custom: bool) -> tuple[State[int, int], list[int]]:
        built: list[int] = []

        def label(i: int) -> View[Never]:
            built.append(i)
            return Text(f"Job {i}\n日本語" if i % 5 == 0 else str(i))

        def display(i: int, control: ControlState) -> View[Never]:
            line = HStack(marker if control.focused else indent, label(i).expand())
            return line.foreground(Palette.primary).reverse() if control.focused else line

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
            assert state_key(a, event) == state_key(b, event)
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
            assert lines[-1].startswith("› 99")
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

    def row(i: int, control: ControlState) -> View[Never]:
        grid_calls.append(i)
        grid = Grid(Text("x" * 9 if i == 65 else str(i)), Text("x"), columns=2, min_width=1, gap=2)
        return grid.reverse() if control.focused else grid

    table = Table(
        "t",
        range(150),
        key=str,
        columns=(Column[int]("A", cell), Column[int]("B", lambda _: Text("b"))),
        on_select=int,
        height=4,
    )
    custom = FocusGroup("g", ScrollView(PressableRows(range(150), key=str, content=row, on_press=int), height=3))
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


def test_row_styles_preserve_projection_scope_and_fallback() -> None:
    calls: list[int] = []

    def display(i: int, control: ControlState) -> View[Never]:
        calls.append(i)
        label = Text(f"{'>' if control.focused else '-'}{i}")
        return label.expand() if i != 63 else Text("wide hidden label").expand()

    rows = PressableRows(range(100), key=str, content=display, on_press=int)
    individual = tuple(Pressable(str(i), lambda active, i=i: display(i, active), on_press=i) for i in range(100))

    def decorate(view: View[int]) -> View[str]:
        return ScrollView(view.bold().background(Color.red).scope("tasks").bold(False).map(str), height=3)

    size = Size(24, 5)
    reference = state(decorate(Group(eager, *individual))).focused("tasks", "99")
    expected = reference.cells(size)
    for view in (rows, VStack(*individual)):
        calls.clear()
        current = state(decorate(view)).focused("tasks", "99")
        assert current.cells(size) == expected
        assert calls == [97, 98, 99]
        assert current.hit_test(size, 20, 2) == current.focus
        assert state_key(current, "\r")[1] == state_key(reference, "\r")[1]
        pane = state(HStack(decorate(view), Text("|"))).focused("tasks", "99")
        assert pane.lines(size)[0].index("|") == len("wide hidden label")

    short = PressableRows(range(100), key=str, content=lambda i, _: Text("longest" if i == 0 else "."), on_press=int)
    fallback = state(decorate(short)).focused("tasks", "99")
    assert fallback.lines(size) == (".      ",) * 3
    assert fallback.cells(size)[0][-1].style.background == Color.red


def test_two_independent_viewports_survive_reorder_and_forget_removals() -> None:
    def view(items: tuple[int, ...]) -> View[int]:
        def pane(name: str) -> View[int]:
            rows = PressableRows(items, key=str, content=lambda i, _: Text(str(i)).expand(), on_press=int)
            return ScrollView(rows.bold(), height=3).scope(name).map(int)

        return VStack(pane("left"), pane("right"), Button("out", "Outside", on_press=-1)).scope("host")

    def update(items: tuple[int, ...], msg: int) -> Transition[tuple[int, ...], int]:
        if msg == -1:
            return tuple(reversed(items)), none()
        if msg == -2:
            return tuple(range(20)), none()
        return tuple(i for i in items if i != msg), none()

    app = App(initial=tuple(range(20)), view=view, update=update)
    size = Size(16, 7)
    current = app.start().focused("host", "left", "15").focused("host", "right", "10").focused("host", "out")

    def visible(s: State[tuple[int, ...], int]) -> list[str]:
        return [line.strip() for line in s.lines(size)[:6]]

    assert visible(current) == ["13", "14", "15", "8", "9", "10"]
    assert current.hit_test(size, 0, 2) == ("host", "left", "15")
    reverse = app.send(current, -1)
    assert not isinstance(reverse, Done)
    assert visible(reverse[0]) == ["17", "16", "15", "12", "11", "10"]
    removed = app.send(reverse[0], 15)
    assert not isinstance(removed, Done)
    assert visible(removed[0]) == ["19", "18", "17", "12", "11", "10"]
    restored = app.send(removed[0], -2)
    assert not isinstance(restored, Done)
    assert visible(restored[0]) == ["0", "1", "2", "8", "9", "10"]
    assert visible(current) == ["13", "14", "15", "8", "9", "10"]
    assert visible(app.snapshot(current.model, focus=current.focus)) == ["0", "1", "2", "0", "1", "2"]


def test_modal_layers_keep_own_bounded_windows() -> None:
    built: list[tuple[str, int, bool]] = []

    def pane(name: str) -> View[int]:
        def row(i: int, control: ControlState) -> View[Never]:
            built.append((name, i, control.focused))
            return Text(f"{name}{i}").expand()

        return FocusGroup(
            name,
            ScrollView(PressableRows(range(10000), key=str, content=row, on_press=int), height=3),
            modal=name != "a",
        )

    def view(depth: int) -> View[int]:
        return VStack(*(pane(k) for k in "abc"[: depth + 1])).map(int).scope("root")

    app = App[int, int](initial=0, view=view, update=lambda _, depth: (depth, none()))
    base = app.start().focused("root", "a", "9000")
    step = app.send(base, 1)
    assert not isinstance(step, Done)
    outer = step[0].focused("root", "b", "8000")
    step = app.send(outer, 2)
    assert not isinstance(step, Done)
    inner = step[0].focused("root", "c", "7000")
    size = Size(13, 9)
    assert [row.strip() for row in inner.lines(size)[2::3]] == ["a9000", "b8000", "c7000"]
    assert len(built) == 9 and [item for item in built if item[2]] == [("c", 7000, True)]
    assert inner.hit_test(size, 0, 2) is None and inner.hit_test(size, 0, 5) is None
    assert inner.hit_test(size, 0, 8) == inner.focus
    back = app.send(inner, 1)
    assert not isinstance(back, Done)
    assert back[0].focus == outer.focus and back[0].cells(size) == outer.cells(size)
    assert inner.lines(Size(13, 2))[-1].strip() == "c7000"


def test_background_nested_dynamic_rows_follow_the_key_after_resize() -> None:
    def row(i: int, control: ControlState) -> View[Never]:
        return Text(f"{i} 日" + "x" * (i % 4 * 6)).expand()

    items = tuple(range(53))
    inner = ScrollView(PressableRows(items, key=str, content=row, on_press=int), height=4)
    outer = ScrollView(VStack(Text("Header"), inner), height=3)
    body = VStack(outer, Button("outside", "Next", on_press=0))
    active = state(body).focused("49")
    inactive = active.focused("outside")
    for width in (7, 24, 3, 15, 60):
        size = Size(width, 9)
        assert inactive.lines(size)[:3] == active.lines(size)[:3]
        assert [inactive.hit_test(size, 0, i) for i in range(3)] == [active.hit_test(size, 0, i) for i in range(3)]
        assert ("49",) in [inactive.hit_test(size, 0, i) for i in range(3)]
    assert inactive.lines(Size(25, 1))[0].strip() == "› Next"


@pytest.mark.parametrize("offset,follow,expected", [(2, True, "2"), (None, True, "8"), (0, False, "0")])
def test_controlled_scroll_offsets_win_on_blur(offset: int | None, follow: bool, expected: str) -> None:
    rows = PressableRows(range(10), key=str, content=lambda i, _: Text(str(i)).expand(), on_press=int)
    view = VStack(
        ScrollView(rows, height=2, offset=offset, follow_focus=follow), Button("outside", "Other", on_press=-1)
    )
    blurred = state(view).focused("6").focused("outside")
    assert blurred.lines(Size(10, 3))[0].strip() == expected


@pytest.mark.parametrize("sized", [False, True])
def test_minimal_reveal_across_turns_and_direction_changes(sized: bool) -> None:
    view = ListView("items", range(10000), key=str, content=lambda i: Text(str(i)), on_select=int, height=4)
    app = App[int, int](initial=0, view=lambda _: view, update=lambda m, _: (m, none()))
    current = app.start().focused("items", "500")
    size = Size(14, 4)
    top = 497
    for delta in [-1] * 7 + [1] * 10 + [-1, 1] * 3:
        key = Key(KeyCode.UP if delta < 0 else KeyCode.DOWN)
        step = app.key(current, key, size=size if sized else None)
        assert not isinstance(step, Done)
        current = step[0]
        assert current.focus is not None
        index = int(current.focus[-1])
        top = min(index, max(top, index - 3))
        assert [current.hit_test(size, 1, y) for y in range(4)] == [("items", str(i)) for i in range(top, top + 4)]


def test_stable_window_matches_measured_stack_across_resizes() -> None:
    rng = Random(112)
    for _ in range(15):
        bodies = tuple(
            Text(f"{i} " + rng.choice(("日", "xxx", "a\nb", "長" * 12, "x" * 25))).expand() for i in range(20)
        )
        height = rng.randrange(2, 7)
        rows = tuple(Pressable(str(i), body, on_press=i) for i, body in enumerate(bodies))

        def make(stack: View[int], height: int = height) -> App[int, int]:
            pane = FocusGroup("pane", ScrollView(stack, height=height))
            return App(initial=0, view=lambda _: pane, update=lambda m, _: (m, none()))

        a = make(VStack(*rows))
        b = make(Group(eager, *rows))
        left = a.start().focused("pane", "12")
        right = b.start().focused("pane", "12")
        for i in range(24):
            size = Size(rng.choice((6, 12, 24)) if i % 5 == 0 else 12, height)
            key = Key(rng.choice((KeyCode.DOWN, KeyCode.UP)))
            step = a.key(left, key, size=size)
            ref = b.key(right, key, size=size)
            assert not isinstance(step, Done) and not isinstance(ref, Done)
            left, right = step[0], ref[0]
            assert left.cells(size) == right.cells(size)
            assert left.hit_test(size, 0, 0) == right.hit_test(size, 0, 0)


def test_wrapped_rows_move_only_by_the_hidden_lines() -> None:
    rows = PressableRows(range(20), key=str, content=lambda i, _: Text(str(i) + "\nx" * (i % 3)).expand(), on_press=int)
    view = FocusGroup("r", ScrollView(rows, height=6))
    app = App[int, int](initial=0, view=lambda _: view, update=lambda m, _: (m, none()))
    current = app.start().focused("r", "14")
    size = Size(12, 6)
    all_rows = [str(i) for i in range(20) for _ in range(1 + i % 3)]
    top = all_rows.index("14") + 3 - 6
    for delta in [-1] * 10 + [1] * 12 + [-1] * 5:
        step = app.key(current, Key(KeyCode.UP if delta < 0 else KeyCode.DOWN), size=size)
        assert not isinstance(step, Done)
        current = step[0]
        assert current.focus is not None
        key = current.focus[-1]
        start = all_rows.index(key)
        top = min(start, max(top, start + all_rows.count(key) - size.height))
        assert [current.hit_test(size, 0, i) for i in range(6)] == [("r", k) for k in all_rows[top : top + 6]]
