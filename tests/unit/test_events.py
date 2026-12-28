import pytest

from tubame import Key, KeyCode, Mouse


def test_input_normalization() -> None:
    assert Key("\r") == Key("\n") == Key(KeyCode.ENTER)
    assert Key("\t") == Key(KeyCode.TAB)
    assert Key("\x01") == Key("a", ctrl=True)
    with pytest.raises(ValueError):
        Key("no")
    with pytest.raises(ValueError):
        Mouse(-1, 0)
