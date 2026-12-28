import pytest

from tubame import Button, ForEach, Text, View, VStack


def test_for_each_identity_and_focus() -> None:
    def items(names: str) -> View[str]:
        return ForEach(iter(names), key=str, content=lambda n: Button("pick", n, on_press=n))

    first = items("abc")
    path = first.resolve(None)
    assert path == ("a", "pick")
    assert items("cba").resolve(path) == path
    assert items("cb").resolve(path) == ("c", "pick")
    assert first.dispatch(("c", "pick"), "\t")[0] == path
    assert items("").resolve(path) is None
    with pytest.raises(ValueError):
        VStack(first, first)
    with pytest.raises(ValueError):
        ForEach("aa", key=str, content=Text)
    with pytest.raises(ValueError):
        first.scope("")
