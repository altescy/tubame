import gc
from dataclasses import replace
from typing import assert_type
from weakref import ref

import pytest

from tubame.core import EditableText, FocusGroup, Group, Key, KeyCode, Pressable, Text, View
from tubame.core._events import Emit
from tubame.core._input import Input, Mouse, MouseButton
from tubame.core._view.core import routes_of, view_key
from tubame.core._view.routing import Control, KeyPaths, Reply, Routes, Run, combine
from tubame.core.layout import Stack


def test_control_then_bubble_or_capture() -> None:
    field = EditableText("search", "", on_change=str).bind(Key("q"), 1)
    assert_type(field, View[str | int])
    outer = field.bind(Key("q"), 2)
    assert view_key(outer, ("search",), "q")[1] == Emit("q")
    assert view_key(outer.bind(Key("q"), 3, priority=True), ("search",), "q")[1] == Emit(3)
    passive = Text("idle").bind(Key("x"), None)
    assert view_key(passive, None, "x")[1] == Emit(None)


def test_nearest_handler_and_scope() -> None:
    control = Pressable("a", Text("A"), on_press=1).bind(Key("q"), 2).scope("child").map(str)
    parent = Group(Stack("y"), control, Pressable("b", Text("B"), on_press="B")).bind(Key("q"), "quit")
    assert view_key(parent, ("child", "a"), "q")[1] == Emit("2")
    assert view_key(parent, ("b",), "q")[1] == Emit("quit")
    with pytest.raises(ValueError):
        view_key(parent, ("ghost",), "q")


def test_group_navigation_and_modal() -> None:
    group = FocusGroup(
        "tools", Group(Stack("y"), Pressable("a", Text("A"), on_press=1), Pressable("b", Text("B"), on_press=2))
    )
    parent = Group(Stack("y"), group, Pressable("c", Text("C"), on_press=3))
    assert view_key(parent, ("tools", "b"), Key(KeyCode.DOWN))[0] == ("tools", "b")
    assert view_key(parent, ("tools", "b"), "\t")[0] == ("c",)
    assert view_key(parent, ("tools", "a"), Key(KeyCode.TAB, shift=True))[0] == ("c",)
    modal = Group(Stack("y"), parent, FocusGroup("modal", Pressable("ok", Text("OK"), on_press=4), modal=True))
    assert routes_of(modal).resolve(("c",)) == ("modal", "ok")


def test_bound_messages_are_lifted_on_delivery_only() -> None:
    calls: list[str] = []

    def lift(value: str) -> int:
        calls.append(value)
        return len(value)

    view = Pressable("b", Text("Open"), on_press="go").bind(Key("q"), "close").map(lift)
    assert not calls
    assert view_key(view, ("b",), "q")[1] == Emit(5)
    assert calls == ["close"]


def test_passive_composition_preserves_sibling_and_wrapper_bindings() -> None:
    body = Group(Stack("y"), Text("one"), Text("two")).expand().bind(Key("x"), 1)
    assert view_key(Group(Stack("y"), Text("prefix"), body).padding(), None, "x")[1] == Emit(1)
    assert view_key(Group(Stack("y"), Text("prefix"), Text("two")), None, "x")[1] is None


def _rows(keys: tuple[str, ...], *, flat: bool = False) -> Routes[str]:
    def handle(index: int, event: Input, cursor: int | None) -> Reply[str] | None:
        if event in (Key("\r"), Mouse(0, 0)):
            return Reply(Emit(keys[index]), cursor)
        if event == Key("x"):
            return Reply(cursor=0)
        return None

    if flat:

        def control(i: int) -> Control[str]:
            return Control((keys[i],), lambda e, c, _: handle(i, e, c))

        return Routes(tuple(control(i) for i in range(len(keys))))
    return Routes((Run(KeyPaths.from_keys(keys), handle),))


def test_chained_bindings_share_membership_until_composition() -> None:
    rows = combine((_rows(("a",), flat=True), _rows(("b", "c"))))
    first = rows.bind(Key("q"), "local", False)
    second = first.bind(MouseButton.WHEEL_UP, "wheel", True)
    left, right = second.bindings
    assert left.paths is right.paths
    assert left.runs is right.runs
    assert first.bindings == (left,)
    outer = combine((second, _rows(("d",)))).bind(Key("q"), "outer", False)
    for name in ("a", "c", "d"):
        path = (name,)
        expected = "outer" if name == "d" else "local"
        assert outer.dispatch(path, Key("q"), None) == (path, Reply(Emit(expected)))


def test_replacing_bound_targets_rechecks_visible_and_hidden_collisions() -> None:
    bound = _rows(("a", "b")).bind(Key("q"), "local", False)
    with pytest.raises(ValueError, match="duplicate control path"):
        replace(bound, entries=bound.entries * 2)
    modal = replace(bound, modals=(("dialog",),))
    with pytest.raises(ValueError, match="duplicate control path"):
        combine((_rows(("b",), flat=True), modal))
    changed = replace(bound, entries=_rows(("c",)).entries).bind(Key("x"), "new", False)
    assert changed.bindings[-1].matches(("c",))
    assert not changed.bindings[-1].matches(("a",))


def test_run_mapping_scope_and_binding_types() -> None:
    calls: list[str] = []

    def lift(value: str) -> int:
        calls.append(value)
        return len(value)

    routes = _rows(("a", "bb")).bind(Key("q"), "local", False).scope("items", group=True).map(lift)
    assert_type(routes, Routes[int])
    mixed = routes.bind(Key("!"), None, True)
    assert_type(mixed, Routes[int | None])
    wide: Routes[object] = mixed
    path = ("items", "bb")
    assert wide.resolve(path) == path
    assert mixed.dispatch(path, Key("!"), 3) == (path, Reply(Emit(None), 3))
    assert mixed.dispatch(path, Key("x"), 3) == (path, Reply(cursor=0))
    assert not calls
    assert routes.dispatch(path, Key("\r"), 3) == (path, Reply(Emit(2), 3))
    assert routes.dispatch(path, Key("q"), 3) == (path, Reply(Emit(5), 3))
    assert calls == ["bb", "local"]


def test_mixed_routes_match_individual_controls() -> None:
    def fixture(flat: bool) -> Routes[str]:
        left = _rows(("a", "b", "c"), flat=flat).bind(Key("q"), "local", False).scope("g", group=True)
        other = _rows(("d", "e"), flat=flat).scope("h", group=True).bind(MouseButton.WHEEL_UP, "wheel", True)
        single = _rows(("f",), flat=True).scope("g", group=True)
        right = _rows(("i", "j"), flat=flat).scope("g", group=True)
        return combine((left, other, single, right)).scope("outer").bind(Key("q"), "global", False)

    compact, flat = fixture(False), fixture(True)
    paths = [("outer", "h" if k in "de" else "g", k) for k in "abcdefij"]
    lookup = compact.row_lookup()
    assert [lookup(p) for p in paths] == list(range(len(paths)))
    assert lookup(("outer", "g", "d")) is None
    assert compact.resolve(("ghost",)) == paths[0]
    with pytest.raises(ValueError, match="unknown focus"):
        compact.dispatch(("ghost",), Key("\t"), None)
    events = (
        Key("\t"),
        Key("\t", shift=True),
        Key("\t", alt=True),
        Key("q"),
        Key("\r"),
        Key("x"),
        *(Key(k) for k in (KeyCode.UP, KeyCode.DOWN, KeyCode.LEFT, KeyCode.RIGHT)),
    )
    for p in (None, *paths):
        assert compact.resolve(p) == flat.resolve(p)
        for key in events:
            assert compact.dispatch(p, key, 1) == flat.dispatch(p, key, 1)
        for button in MouseButton:
            mouse = Mouse(0, 0, button)
            for hit in (None, *paths):
                assert compact.dispatch(p, mouse, 1, hit=hit) == flat.dispatch(p, mouse, 1, hit=hit)
    assert compact.dispatch(paths[2], Key(KeyCode.DOWN), 1) == (paths[5], Reply())
    assert compact.dispatch(paths[0], Key("\t", shift=True), 1) == (paths[-1], Reply())
    assert compact.dispatch(paths[-1], Key(KeyCode.DOWN), 1) == (paths[-1], Reply(cursor=1))


def test_collisions_precede_modal_filtering() -> None:
    for keys in ((), ("",), ("id", "id")):
        with pytest.raises(ValueError):
            KeyPaths.from_keys(keys)
    a = _rows(("a", "b")).scope("group")
    modal = replace(_rows(("b", "c")).scope("group"), modals=(("group",),))
    with pytest.raises(ValueError, match="duplicate control path"):
        combine((a, modal))
    single = _rows(("b",), flat=True).scope("group")
    for siblings in ((single, modal), (modal, single), (a, _rows(("d",)).scope("group"), single)):
        with pytest.raises(ValueError, match="duplicate control path"):
            combine(siblings)
    background = a.scope("other")
    combined = combine((background, modal))
    assert combined.entries is modal.entries
    assert list(combined.paths()) == list(modal.paths())
    with pytest.raises(ValueError, match="duplicate control path"):
        combine((background, combined))


def test_large_run_only_invokes_the_active_handler() -> None:
    calls: list[int] = []

    def handle(i: int, event: Input, cursor: int | None) -> Reply[int] | None:
        calls.append(i)
        return Reply(Emit(i)) if event == Key("\r") else None

    paths = KeyPaths.from_keys(tuple(map(str, range(10000))))
    routes = Routes((Run(paths, handle),)).scope("rows", group=True)
    assert routes.row_lookup()(("rows", "9999")) == 9999
    assert not routes.single()
    assert _rows(("x",)).single()
    assert not calls
    assert routes.dispatch(("rows", "9999"), Key("\t"), None)[0] == ("rows", "0")
    assert routes.dispatch(("rows", "0"), Key("\r"), None)[1] == Reply(Emit(0))
    assert calls == [9999, 0]


def test_index_sharing_does_not_retain_handlers() -> None:
    class Owner:
        def handle(self, i: int, event: Input, cursor: int | None) -> Reply[int]:
            return Reply(Emit(i))

    owner = Owner()
    weak = ref(owner)
    paths = KeyPaths.from_keys(("a", "b"))
    run = Routes((Run(paths, owner.handle),))
    scoped = run.bind(Key("q"), 1, False).scope("outer")
    lookup = scoped.row_lookup()
    binding = scoped.bindings[0]
    assert binding.runs[0].order is paths.order
    del owner, run, scoped
    gc.collect()
    assert weak() is None
    assert lookup(("outer", "b")) == 1
    assert binding.matches(("outer", "b"))
    assert not binding.matches(None)


def test_run_can_consume_navigation_and_priority_can_override_it() -> None:
    def handle(i: int, event: Input, cursor: int | None) -> Reply[int] | None:
        return Reply(Emit(i)) if event == Key(KeyCode.RIGHT) else None

    routes = Routes((Run(KeyPaths.from_keys(("p", "c")), handle),))
    right = Key(KeyCode.RIGHT)
    assert routes.bind(right, 1, False).dispatch(("p",), right, None) == (("p",), Reply(Emit(0)))
    assert routes.bind(right, 1, True).dispatch(("p",), right, None) == (("p",), Reply(Emit(1)))
    assert routes.dispatch(("p",), Key(KeyCode.DOWN), None)[0] == ("c",)
