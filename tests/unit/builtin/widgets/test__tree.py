import pytest

from tests.support.views import message, navigate, snapshot
from tubame.builtin.widgets import Tree, TreeNode
from tubame.core import Key, KeyCode, Size, View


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
        assert message(view, path, " ") == ("p", not opened)
        assert message(view, path, Key(KeyCode.LEFT)) == ("p", False)
        assert message(view, path, "\r") is True
        assert snapshot(view, ("tree", "c")).focus == (("tree", "c") if opened else path)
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
    snapshot(outer, leaf).cells(Size(30, 1))
    assert navigate(outer, branch, "\t") == leaf
    assert message(outer.bind(Key(" "), "capture", priority=True), branch, " ") == "capture"
    assert message(outer, leaf, right) == "outer"
    assert not calls
    assert message(outer, branch, right) is None
    assert message(outer, branch, " ") is None
    assert message(outer, branch, "\r") is None
    assert message(outer, leaf, " ") is None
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

    assert navigate(build("other"), ("tree", "1499"), "\t") == ("tree", "other")
    with pytest.raises(ValueError, match="tree keys"):
        build("end")
