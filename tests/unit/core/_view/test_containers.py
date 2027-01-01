from tubame.core import FocusGroup, Group, Pressable, Text
from tubame.core._view.core import routes_of
from tubame.core.layout import Stack


def test_group_preserves_child_paths_and_focus_group_scopes_them() -> None:
    row = Pressable("item", Text("one"), on_press=1)
    group = Group(Stack("y"), row)
    assert routes_of(group).resolve(None) == ("item",)
    assert routes_of(FocusGroup("list", group)).resolve(None) == ("list", "item")
