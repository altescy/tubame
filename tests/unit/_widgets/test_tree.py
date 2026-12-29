import pytest

from tubame import Key, KeyCode, Tree, TreeNode, View
from tubame._events import Emit
from tubame._view.core import project, routes_of, view_key


def test_disclosure() -> None:
    parent = TreeNode("p", "Parent", True, (TreeNode("c", "Child", False),))
    for opened in (True, False):
        view = Tree(
            "tree",
            (parent,),
            expanded=frozenset({"p"} if opened else ()),
            on_toggle=lambda k, v: (k, v),
            on_select=bool,
        )
        path = ("tree", "p")
        assert view_key(view, path, " ")[1] == Emit(("p", not opened))
        assert view_key(view, path, Key(KeyCode.LEFT))[1] == Emit(("p", False))
        assert view_key(view, path, "\r")[1] == Emit(True)
        assert routes_of(view).resolve(("tree", "c")) == (("tree", "c") if opened else path)
    with pytest.raises(ValueError):
        Tree("t", (parent, *parent.children), expanded=frozenset(), on_toggle=lambda k, v: v, on_select=bool)


def test_branch_bindings_deliver_only_the_winning_action() -> None:
    calls: list[tuple[str, bool] | int] = []

    def toggle(key: str, opened: bool) -> None:
        calls.append((key, opened))

    def select(value: int) -> None:
        calls.append(value)

    parent = TreeNode("p", "Parent", 1, (TreeNode("c", "Child", 2),))
    tree = Tree("tree", (parent,), expanded=frozenset({"p"}), on_toggle=toggle, on_select=select, height=1)
    right = Key(KeyCode.RIGHT)
    outer = tree.scope("panel").bind(right, "outer")
    branch, leaf = ("panel", "tree", "p"), ("panel", "tree", "c")
    project(outer, leaf)
    assert view_key(outer, branch, "\t")[0] == leaf
    assert view_key(outer.bind(Key(" "), "capture", priority=True), branch, " ")[1] == Emit("capture")
    assert view_key(outer, leaf, right)[1] == Emit("outer")
    assert not calls
    assert view_key(outer, branch, right)[1] == Emit(None)
    assert view_key(outer, branch, " ")[1] == Emit(None)
    assert view_key(outer, branch, "\r")[1] == Emit(None)
    assert view_key(outer, leaf, " ")[1] == Emit(None)
    assert calls == [("p", True), ("p", False), 1, 2]


def test_hidden_descendants_are_validated_without_recursion() -> None:
    node = TreeNode("end", "End", 0)
    for i in range(1500):
        node = TreeNode(str(i), "Parent", i, (node,))

    def build(key: str) -> View[int]:
        return Tree(
            "tree",
            (node, TreeNode(key, "Other", 1)),
            expanded=frozenset(),
            on_toggle=lambda _key, _opened: 0,
            on_select=int,
        )

    assert view_key(build("other"), ("tree", "1499"), "\t")[0] == ("tree", "other")
    with pytest.raises(ValueError, match="tree keys"):
        build("end")
