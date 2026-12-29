import pytest

from tubame import Button, ForEach, Text, View, VStack
from tubame._view.core import routes_of, view_key


def test_for_each_identity_and_focus() -> None:
    def items(names: str) -> View[str]:
        return ForEach(iter(names), key=str, content=lambda n: Button("pick", n, on_press=n))

    first = items("abc")
    path = routes_of(first).resolve(None)
    assert path == ("a", "pick")
    assert routes_of(items("cba")).resolve(path) == path
    assert routes_of(items("cb")).resolve(path) == ("c", "pick")
    assert view_key(first, ("c", "pick"), "\t")[0] == path
    assert routes_of(items("")).resolve(path) is None
    with pytest.raises(ValueError):
        VStack(first, first)
    with pytest.raises(ValueError):
        ForEach("aa", key=str, content=Text)
    with pytest.raises(ValueError):
        first.scope("")
