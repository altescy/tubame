import pytest

from tests.support.views import navigate, snapshot
from tubame.builtin.layout import ForEach, VStack
from tubame.builtin.widgets import Button
from tubame.core import Text, View


def test_for_each_identity_and_focus() -> None:
    def items(names: str) -> View[str]:
        return ForEach(iter(names), key=str, content=lambda n: Button("pick", n, on_press=n))

    first = items("abc")
    path = snapshot(first).focus
    assert path == ("a", "pick")
    assert snapshot(items("cba"), path).focus == path
    assert snapshot(items("cb"), path).focus == ("c", "pick")
    assert navigate(first, ("c", "pick"), "\t") == path
    assert snapshot(items(""), path).focus is None
    with pytest.raises(ValueError):
        VStack(first, first)
    with pytest.raises(ValueError):
        ForEach("aa", key=str, content=Text)
    with pytest.raises(ValueError):
        first.scope("")
