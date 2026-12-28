from typing import Never, assert_type

from tubame import Button, HStack, Pressable, Proposal, Size, Text, TextField, View, VStack
from tubame._events import Emit
from tubame._render.geometry import Scroll, solve


def test_map_scope_and_types() -> None:
    a = Button("run", "OK", on_press=2)
    b = TextField("name", "E", on_change=str)
    assert_type(Text("plain"), View[Never])
    assert_type(HStack(Text("title"), a, b), View[int | str])
    control = a.scope("side").map(lambda n: n + 1).map(str)
    path = ("side", "run")
    assert control.resolve(None) == path
    for key in ("x", " ", "\t"):
        assert control.dispatch(path, key) == a.map(lambda n: str(n + 1)).scope("side").dispatch(path, key)
    assert control.dispatch(path, "\n") == (path, Emit("3"))


def test_window_limits_projection_but_retains_routes() -> None:
    calls: list[int] = []

    def row(i: int) -> View[int]:
        def project(active: bool) -> View[Never]:
            calls.append(i)
            return Text(f"{active}:{i}").expand()

        return Pressable(str(i), project, on_press=i)

    view = VStack(*(row(i) for i in range(1000))).map(str).scroll(height=3).scope("items")
    tree = view.project(("items", "954"))
    assert calls == [952, 953, 954]
    assert tree.selected == (0, 954)
    assert view.resolve(("items", "2")) == ("items", "2")
    assert view.dispatch(("items", "954"), "\t")[0] == ("items", "955")
    assert solve(tree.root, Proposal(25)).plan.size == Size(25, 3)
    assert calls == [952, 953, 954]


def test_offset_and_gaps_keep_full_stack() -> None:
    rows = tuple(Button(str(i), "ok", on_press=i) for i in range(10))
    for view in (
        VStack(*rows).scroll(height=2, offset=1),
        VStack(*rows).scroll(height=2, offset=None),
        VStack(*rows).scroll(height=2, follow_focus=False),
        VStack(*rows, gap=1).scroll(height=2),
    ):
        root = view.project(("7",)).root
        assert isinstance(root, Scroll) and root.window is None
