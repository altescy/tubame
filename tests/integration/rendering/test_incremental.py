"""Model changes and session reuse must agree with independent headless snapshots."""

import gc
from typing import Never
from weakref import ref

import pytest

from tubame.builtin.layout import HStack, Overlay, VStack
from tubame.builtin.widgets import Column, ListView, Table, Tree, TreeNode
from tubame.core import (
    App,
    Child,
    Color,
    ControlState,
    Done,
    FlexibleText,
    FocusGroup,
    FullScreen,
    Group,
    Inline,
    Key,
    LazyVStack,
    Palette,
    Plan,
    Pressable,
    PressableRows,
    Proposal,
    ScrollView,
    Size,
    Slot,
    Span,
    Style,
    Text,
    Theme,
    View,
)
from tubame.core._app import Renderer


@pytest.mark.parametrize("mode", [FullScreen(), Inline(), Inline(height=5), Inline(max_height=3)])
def test_incremental_matches_cold_draws(mode: Inline | FullScreen) -> None:
    theme = Theme(primary=Color.green)
    renderer = Renderer()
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
        body = ScrollView(VStack(Text("head"), view).foreground(Palette.primary if step % 3 else Color.red), height=5)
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
            return ScrollView(FocusGroup("r", rows), height=4)
        return ListView(
            "r",
            range(10),
            key=str,
            content=lambda i: Text(str(n) if i == 8 else str(i)),
            on_select=lambda i: n + i,
            height=4,
        )

    app = App[int, int](initial=0, view=view, update=lambda _, i: Done(i))
    renderer = Renderer()
    first = app.start().focused("r", "9")
    renderer.render(first, FullScreen(), 25, 4)
    previous = renderer.previous
    assert {path for path, _ in previous} == {("r", str(i)) for i in range(6, 10)}
    second = app.snapshot(100, focus=first.focus)
    assert renderer.render(second, FullScreen(), 25, 4)[1] == second.cells(Size(25, 4), fill=True)
    assert previous.keys() == renderer.previous.keys()
    for key, entry in renderer.previous.items():
        assert (entry[1] is previous[key][1]) == (key[0] != ("r", "8"))
    assert app.key(second, Key("\r")) == Done(109)
    third = second.focused("r", "8")
    renderer.render(third, FullScreen(), 25, 4)
    assert all(path != ("r", "9") for path, _ in renderer.previous)
    other = Renderer()
    other.render(third, FullScreen(), 25, 4)
    assert all(other.previous[k][1] is not v[1] for k, v in renderer.previous.items())


def test_partial_failure_does_not_publish_or_retain_handlers() -> None:
    class Model:
        pass

    def view(m: Model) -> View[Model]:
        return Pressable("p", lambda _: Text(str(type(m).__name__)), on_press=m)

    renderer = Renderer()
    app = App(initial=Model(), view=view, update=lambda _, m: Done(m))
    weak = ref(app.initial)
    renderer.render(app.start(), FullScreen(), 12, 1)
    del app
    gc.collect()
    assert weak() is None
    previous = renderer.previous
    strips = renderer.strips
    assert previous

    def fail(_: int) -> tuple[Span, ...]:
        raise ValueError("aborted")

    invalid = VStack(Pressable("q", Text("new"), on_press=1), FlexibleText(fail, natural_width=1))
    broken = App[int, int](initial=0, view=lambda _: invalid, update=lambda _, n: Done(n))
    with pytest.raises(ValueError, match="aborted"):
        renderer.render(broken.start(), FullScreen(), 12, 2)
    assert renderer.previous is previous
    assert renderer.strips is strips
    empty = App[int, int](initial=0, view=lambda _: Text("done"), update=lambda _, n: Done(n))
    renderer.render(empty.start(), FullScreen(), 12, 2)
    assert not renderer.previous


@pytest.mark.parametrize("mode", [FullScreen(mouse=True), Inline(), Inline(height=6)])
def test_changed_header_reuses_equal_panel_with_current_style_and_links(
    mode: FullScreen | Inline, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tubame.core import Spacer
    from tubame.core._render import geometry
    from tubame.core._render.cells import Line

    wraps: list[str] = []
    original = geometry.wrap

    def count(spans: tuple[Span, ...], p: Proposal, *, isolated: bool = False) -> tuple[Line, ...]:
        wraps.extend(s.text for s in spans)
        return original(spans, p, isolated=isolated)

    def view(n: int) -> View[Never]:
        link = f"https://example.org/{n // 2}"
        panel = HStack(Text(Span("日本", link=link)), Spacer(), Text("OK")).frame(height=1)
        return VStack(Text(str(n)), panel).foreground(Color.green if n else Color.red)

    app = App[int, Never](initial=0, view=view, update=lambda n, _: Done(n))
    renderer = Renderer()
    monkeypatch.setattr(geometry, "wrap", count)
    for n, width, changed in ((0, 20, True), (1, 20, False), (2, 20, True), (3, 12, True), (3, 12, False)):
        state = app.snapshot(n)
        wraps.clear()
        size, frame = renderer.render(state, mode, width, 6)
        assert ("日本" in wraps) == changed
        assert frame == state.cells(size, fill=isinstance(mode, FullScreen))
        assert frame[1][0].link == f"https://example.org/{n // 2}"
        assert frame[1][0].style.foreground == (Color.green if n else Color.red)


def test_reused_button_group_dispatches_current_messages_and_paths() -> None:
    from tubame.core import Mouse, MouseButton

    def view(n: int) -> View[int]:
        label = Pressable("go", Text("Go"), on_press=n, hit_area="glyphs")
        return HStack(label, Text("!")).scope(str(n // 2))

    app = App[int, int](initial=0, view=view, update=lambda _, n: Done(n))
    renderer = Renderer()
    previous = None
    for n in range(4):
        state = app.snapshot(n, focus=(str(n // 2), "go"))
        size, frame = renderer.render(state, FullScreen(mouse=True), 12, 1)
        assert frame == state.cells(size, fill=True)
        assert renderer.displayed is not None
        root = renderer.displayed[2]
        assert (root is previous) == bool(n % 2)
        assert renderer.pointer(app, state, Mouse(0, 0, MouseButton.LEFT), size) == Done(n)
        previous = root


def test_style_inheritance_repaints_reused_box_and_flexible_content_changes() -> None:
    renderer = Renderer()

    def view(n: int) -> View[int]:
        fixed = Pressable("fixed", Text("fixed"), on_press=n)
        flexible = Pressable("dynamic", FlexibleText(lambda w: (Span(f"{n}/{w}"),), natural_width=8), on_press=n)
        return VStack(fixed, flexible).foreground(Color.green if n else Color.red)

    app = App[int, int](initial=0, view=view, update=lambda _, n: Done(n))
    initial = app.start()
    first = renderer.render(initial, FullScreen(), 10, 2)[1]
    original = renderer.previous
    assert original and all(path == ("fixed",) for path, _ in original)
    changed = app.snapshot(1, focus=initial.focus)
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
    renderer = Renderer()
    first = app.snapshot(Owner())
    weak = ref(first.model)
    renderer.render(first, FullScreen(), 24, 4)
    second = app.snapshot(Owner(), focus=first.focus)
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
    renderer = Renderer()
    first = renderer.render(app.start(), FullScreen(), 32, 5)
    previous = renderer.previous
    with pytest.raises(ValueError, match="failed width probe"):
        renderer.render(app.snapshot(-1), FullScreen(), 32, 5)
    assert renderer.previous is previous
    changed = app.snapshot(15)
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
    renderer = Renderer()
    for mode in (FullScreen(), Inline(), Inline(height=6)):
        for width in (10, 2, 15, 0):
            state = app.snapshot(width, focus=("r", "99"))
            size, frame = renderer.render(state, mode, 61, 8)
            x = 3 + 2 * max(1, width)
            assert frame[0][x].text == "|"
            assert state.hit_test(size, x - 1, 3) == state.focus
            assert frame == state.cells(size, fill=isinstance(mode, FullScreen))


def test_live_pointer_reuses_only_matching_frame() -> None:
    from tubame.core import LazyVStack, Mouse, MouseButton, none

    calls: list[int] = []

    def row(i: int) -> View[Never]:
        calls.append(i)
        return Text(f"{i:04} 日").expand()

    body = ScrollView(LazyVStack(200, content=row), height=5)
    app = App[int, int](initial=0, view=lambda _: body, update=lambda m, _: (m, none()))
    mode = FullScreen(mouse=True)
    renderer = Renderer()
    state = app.start()
    size, _ = renderer.render(state, mode, 12, 5)
    event = Mouse(1, 1, MouseButton.WHEEL_DOWN)
    calls.clear()
    step = renderer.pointer(app, state, event, size)
    assert not isinstance(step, Done) and not calls
    assert step[0].lines(size)[0].startswith("0003")
    for other, extent in ((step[0], size), (state, Size(4, 5))):
        calls.clear()
        hit = renderer.pointer(app, other, event, extent)
        assert calls and hit == app.mouse(other, event, size=extent)
    renderer.render(step[0], mode, 12, 5)
    assert step[0].cells(size, fill=True) == renderer.render(step[0], mode, 12, 5)[1]
    weak = ref(state)
    renderer.render(state, mode, 12, 5)
    del state, other
    gc.collect()
    assert weak() is None


def test_coalesced_wheel_matches_single_steps_through_wrapping() -> None:
    from tubame.core import LazyVStack, Mouse, MouseButton, PressableRows, none

    def row(i: int) -> View[Never]:
        return Text(str(i) + "日" * (i % 7)).expand()

    content: tuple[View[int], ...] = (
        LazyVStack(120, content=row),
        PressableRows(range(120), key=str, content=lambda i, _: row(i), on_press=int),
    )
    for body in content:
        app = App[int, int](
            initial=0, view=lambda _, body=body: ScrollView(body, height=7), update=lambda m, _: (m, none())
        )
        renderer = Renderer()
        state = reference = app.start()
        for direction in [MouseButton.WHEEL_DOWN] * 14 + [MouseButton.WHEEL_UP] * 14:
            size, frame = renderer.render(state, FullScreen(mouse=True), 7, 7)
            assert frame == reference.cells(size, fill=True)
            event = Mouse(1, 1, direction)
            step = renderer.pointer(app, state, event, size, 6)
            assert not isinstance(step, Done)
            state = step[0]
            for _ in range(6):
                single = app.mouse(reference, event, size=size)
                assert not isinstance(single, Done)
                reference = single[0]
            assert state.lines(size) == reference.lines(size)


@pytest.mark.parametrize("resize", [False, True])
def test_live_lazy_scroll_matches_single_steps_across_modals(resize: bool) -> None:
    from random import Random

    from tubame.builtin.layout import ZStack
    from tubame.core import KeyCode, LazyVStack, Mouse, MouseButton, none

    def row(i: int) -> View[Never]:
        return Text(f"{i:02} " + "日" * (i % 5)).expand()

    toggle = Key(KeyCode.ESCAPE)

    def application(rows: View[Never]) -> App[bool, bool]:
        def view(opened: bool) -> View[bool]:
            pane = ScrollView(rows, height=5).scope("help")
            if opened:
                return ZStack(pane, FocusGroup("help", Text("Help"), modal=True)).bind(toggle, False)
            return pane.bind(toggle, True)

        return App(initial=False, view=view, update=lambda _, opened: (opened, none()))

    live = application(LazyVStack(48, content=row))
    # Lazy panes retain a row ordinal on reflow; eager stacks retain a line offset.
    baseline = live if resize else application(VStack(*(row(i) for i in range(48))))
    state, reference = live.start(), baseline.start()
    renderer = Renderer()
    rng = Random(42)
    mode = FullScreen(mouse=True)
    for i in range(60):
        width = (12, 7, 9)[i // 5 % 3] if resize else 7
        size, frame = renderer.render(state, mode, width, 5)
        assert state.model == reference.model
        assert frame == state.cells(size, fill=True) == reference.cells(size, fill=True)
        if i % 10 in (4, 7):
            step = renderer.keyboard(live, state, toggle, size)
            other = baseline.key(reference, toggle, size=size)
            assert not isinstance(other, Done)
            reference = other[0]
        else:
            event = Mouse(0, 2, rng.choice((MouseButton.WHEEL_DOWN, MouseButton.WHEEL_UP)))
            steps = 1 if state.model else rng.randint(1, 6)
            step = renderer.pointer(live, state, event, size, steps)
            for _ in range(steps):
                other = baseline.mouse(reference, event, size=size)
                assert not isinstance(other, Done)
                reference = other[0]
        assert not isinstance(step, Done)
        state = step[0]
        assert state.cells(size, fill=True) == reference.cells(size, fill=True)


@pytest.mark.parametrize("count", [100, 1000, 10_000, 100_000, 1_000_000])
def test_live_scroll_cost_depends_on_window(count: int) -> None:
    from tubame.core import LazyVStack, Mouse, MouseButton, request_scroll
    from tubame.core._render.reuse import MAX_ENTRIES

    calls: list[int] = []

    def row(i: int) -> View[Never]:
        calls.append(i)
        assert len(calls) <= 40
        return Text(str(i)).expand()

    body = ScrollView(LazyVStack(count, content=row), height=20).scope("body").bind(Key("j"), 3, priority=True)
    app = App[int, int](initial=0, view=lambda _: body, update=lambda m, n: (m, request_scroll("body", by=n)))
    renderer = Renderer()
    state = app.start()
    mode = FullScreen(mouse=True)
    size, _ = renderer.render(state, mode, 80, 20)
    for i in range(1, 7):
        calls.clear()
        previous = renderer.previous
        if i % 2:
            result = renderer.pointer(app, state, Mouse(1, 1, MouseButton.WHEEL_DOWN), size)
        else:
            result = renderer.keyboard(app, state, Key("j"), size)
        assert not isinstance(result, Done) and not calls
        state = result[0]
        _, frame = renderer.render(state, mode, 80, 20)
        assert "".join(c.text for c in frame[0]).strip() == str(i * 3)
        assert len(renderer.previous) <= MAX_ENTRIES
        reused = {
            key[0] for key, value in renderer.previous.items() if key in previous and previous[key][1] is value[1]
        }
        assert len(reused) >= 17

    # A whole burst fits inside the last measurement; it needs no new row builders.
    calls.clear()
    step = renderer.pointer(app, state, Mouse(1, 1, MouseButton.WHEEL_DOWN), size, 6)
    assert not isinstance(step, Done) and not calls
    _, frame = renderer.render(step[0], mode, 80, 20)
    assert "".join(c.text for c in frame[0]).strip() == "36"

    # Crossing the leading edge needs intermediate layouts. Their overlapping
    # windows should build each row once, including the three rows above it.
    calls.clear()
    back = renderer.pointer(app, step[0], Mouse(1, 1, MouseButton.WHEEL_UP), size, 6)
    assert not isinstance(back, Done)
    assert len(calls) == len(set(calls)) <= 35
    calls.clear()
    _, frame = renderer.render(back[0], mode, 80, 20)
    assert "".join(c.text for c in frame[0]).strip() == "18"


def test_reverse_wheel_refits_only_the_passive_pane_and_preserves_reflow() -> None:
    from tubame.core import Mouse, MouseButton, none

    probes: list[Proposal] = []

    def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
        probes.append(p)
        assert p.width is not None
        offer = Proposal(p.width - 3, 9)
        size = children[1].measure(offer)
        return Plan(Size(p.width, size.height), (Slot(0, 0, Proposal(3, 9)), Slot(3, 0, offer)))

    files = PressableRows(range(100), key=str, content=lambda i, _: Text(f"{i:03}"), on_press=int)
    lines = LazyVStack(200, content=lambda i: Text(f"{i:03} " + "日" * (i % 6)).expand())
    body = Group(layout, ScrollView(files, height=9), ScrollView(lines, height=9))
    app = App[int, int](initial=0, view=lambda _: body, update=lambda n, _: (n, none()))
    renderer = Renderer()
    state = app.start()
    mode = FullScreen(mouse=True)
    down = Mouse(5, 1, MouseButton.WHEEL_DOWN)
    for _ in range(6):
        size, _ = renderer.render(state, mode, 12, 9)
        step = renderer.pointer(app, state, down, size, 2)
        assert not isinstance(step, Done)
        state = step[0]

    size, _ = renderer.render(state, mode, 12, 9)
    probes.clear()
    up = Mouse(5, 1, MouseButton.WHEEL_UP)
    back = renderer.pointer(app, state, up, size, 6)
    assert not isinstance(back, Done)
    assert not probes
    for _ in range(6):
        single = app.mouse(state, up, size=size)
        assert not isinstance(single, Done)
        state = single[0]
    for width in (12, 8, 18):
        size, frame = renderer.render(back[0], mode, width, 9)
        assert frame == state.cells(size, fill=True)
        assert back[0].hit_test(size, 1, 1) == state.hit_test(size, 1, 1) == ("1",)


def test_keyboard_scroll_measures_changed_model() -> None:
    from tubame.core import request_scroll

    def view(n: int) -> View[int]:
        return ScrollView(Text("\n".join(map(str, range(n)))), height=3).scope("body").bind(Key("j"), 10, priority=True)

    app = App[int, int](initial=1, view=view, update=lambda _, n: (n, request_scroll("body", by="page_down")))
    state = app.start()
    renderer = Renderer()
    size, _ = renderer.render(state, FullScreen(mouse=True), 20, 4)
    result = renderer.keyboard(app, state, Key("j"), size)
    assert not isinstance(result, Done)
    assert result[0].lines(size)[0].startswith("3")


@pytest.mark.parametrize("kind", ["follow", "independent", "passive"])
@pytest.mark.parametrize("mode", [FullScreen(mouse=True), Inline(height=8), None])
def test_overlapping_row_probes_share_only_the_current_projection(kind: str, mode: FullScreen | Inline | None) -> None:
    built: list[int] = []

    def label(i: int) -> View[Never]:
        built.append(i)
        return Text(f"{i:03}")

    def probe(p: Proposal, children: tuple[Child, ...]) -> Plan:
        children[0].measure(Proposal(3, 2))
        return Plan(Size(3, 6), (Slot(0, 0, Proposal(3, 6)),))

    def view(_: int) -> View[int]:
        rows: View[int]
        if kind == "passive":
            rows = LazyVStack(1000, content=label)
        else:
            rows = PressableRows(range(1000), key=str, content=lambda i, _: label(i), on_press=int)
        return Group(probe, ScrollView(rows, height=512, follow_focus=kind == "follow"))

    app = App[int, int](initial=0, view=view, update=lambda m, _: Done(m))
    renderer = Renderer()
    for _ in range(2):
        built.clear()
        current = app.start()
        if mode is None:
            assert current.lines(Size(3, 8))[:6] == tuple(f"{i:03}" for i in range(6))
        else:
            renderer.render(current, mode, 4, 8)
        assert built == list(range(6))
        if kind != "passive":
            assert current.hit_test(Size(3, 8), 1, 4) == ("4",)


def test_moving_rows_reuse_projections_and_pixels_across_panes() -> None:
    from tubame.core import LazyVStack, Mouse, MouseButton, none

    calls: list[tuple[str, int]] = []

    def label(side: str, i: int) -> View[Never]:
        calls.append((side, i))
        return Text(Span(f"{side}{i}日", link=f"https://example.org/{i}")).expand()

    files = PressableRows(range(100), key=str, content=lambda i, _: label("L", i), on_press=int)
    diff = LazyVStack(100, content=lambda i: label("R", i))
    body = HStack(ScrollView(files, height=8).frame(width=12), ScrollView(diff, height=8).frame(width=12))
    app = App[int, int](initial=0, view=lambda _: body, update=lambda n, _: (n, none()))
    state = app.start()
    renderer = Renderer()
    mode = FullScreen(mouse=True)
    size, _ = renderer.render(state, mode, 24, 8)
    for x, side in ((13, "R"), (2, "L")):
        prior = renderer.strips
        calls.clear()
        step = renderer.pointer(app, state, Mouse(x, 1, MouseButton.WHEEL_DOWN), size)
        assert not isinstance(step, Done)
        state = step[0]
        _, frame = renderer.render(state, mode, 24, 8)
        assert calls == [(side, i) for i in range(8, 11)]
        assert sum(prior.get(k) is strip for k, strip in renderer.strips.items()) == 13
        assert frame == state.cells(size, fill=True)
    assert state.hit_test(size, 2, 1) == ("4",)


def test_cache_invalidation_for_theme_focus_and_backdrop() -> None:
    from tubame.builtin.layout import ZStack

    def row(i: int, control: ControlState) -> View[Never]:
        return Text(f"{control.theme.marker(control.focused)}{i}").foreground(Palette.primary).expand()

    rows = PressableRows(range(20), key=str, content=row, on_press=int)

    def view(n: int) -> View[int]:
        back = Text("日" * 12 if n % 2 else "").frame(width=20, height=4)
        return ZStack(back, ScrollView(rows, height=4)).scope(str(n // 4))

    app = App[int, int](
        initial=0, view=view, update=lambda _, n: Done(n), theme=lambda n: Theme.dark() if n % 3 else Theme.light()
    )
    renderer = Renderer()
    for n in (0, 0, 1, 2, 3, 4, 5, 6, 7):
        state = app.snapshot(n, focus=(str(n // 4), str(n % 4)))
        for w, h in ((20, 4), (9, 2), (20, 4)):
            size, frame = renderer.render(state, FullScreen(), w, h)
            assert frame == state.cells(size, fill=True)


def test_cached_strips_are_bounded_and_dropped_after_replacement() -> None:
    from tubame.core import LazyVStack
    from tubame.core._render.paint import MAX_CELLS

    def view(n: int) -> View[Never]:
        return ScrollView(LazyVStack(n, content=lambda i: Text(str(i)).expand()), height=100)

    app = App[int, Never](initial=200, view=view, update=lambda m, _: Done(m))
    renderer = Renderer()
    renderer.render(app.start(), FullScreen(), 500, 100)
    assert 0 < sum(len(row) for _, _, _, frame in renderer.strips.values() for row in frame) <= MAX_CELLS
    renderer.render(app.snapshot(0), FullScreen(), 500, 100)
    assert not renderer.strips and not renderer.rows


def test_layered_reuse_respects_changed_underlying_wide_cells() -> None:
    from tubame.core import LazyVStack

    cover = ScrollView(LazyVStack(2, content=lambda i: Text(f"{i}").expand()), height=2)

    def view(n: int) -> View[Never]:
        return Overlay(Text("日本語\n日本語" if n else "      \n      "), cover)

    app = App[int, Never](initial=0, view=view, update=lambda m, _: Done(m))
    renderer = Renderer()
    for n in (0, 0, 1, 1, 0):
        state = app.snapshot(n)
        size, frame = renderer.render(state, FullScreen(), 6, 2)
        assert frame == state.cells(size, fill=True)
        if n:
            assert not renderer.strips
            assert frame[0][1].text == " " and frame[0][2].text == "本"
        else:
            assert renderer.strips


def test_reused_rows_drop_opaque_layout_and_model_references() -> None:
    from tubame.core import LazyVStack

    class Model:
        pass

    def view(m: Model) -> View[Never]:
        def label(i: int) -> View[Never]:
            if i == 1:
                return FlexibleText(lambda _: (Span(type(m).__name__),), natural_width=5).expand()
            return Text(type(m).__name__).expand()

        return ScrollView(LazyVStack(30, content=label), height=4)

    app = App[Model, Never](initial=Model(), view=view, update=lambda m, _: Done(m))
    renderer = Renderer()
    state = app.start()
    renderer.render(state, FullScreen(mouse=True), 10, 4)
    assert len(renderer.rows) == 3
    weak = ref(app.initial)
    del state, app
    gc.collect()
    assert weak() is None
