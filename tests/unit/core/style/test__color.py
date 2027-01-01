import pytest

from tubame.core import Color, Palette, Theme


def test_color_forms_and_semantic_defaults() -> None:
    assert Color.hex("#AAbbCC") == Color.rgb(170, 187, 204)
    assert Color.bright_blue == Color.indexed(12)
    theme = Theme(primary=Color.blue)
    assert theme.resolve(Palette.primary) == Color.blue
    assert theme.resolve(Color.default) == Color.default
    assert all(isinstance(theme.resolve(role), Color) for role in Palette)


@pytest.mark.parametrize("value", ["#abz012", "#123", "123456", "#111 22", "#１２３４５６"])
def test_invalid_hex(value: str) -> None:
    with pytest.raises(ValueError):
        Color.hex(value)


@pytest.mark.parametrize("n", [-1, 256])
def test_invalid_channels(n: int) -> None:
    with pytest.raises(ValueError):
        Color.indexed(n)
    with pytest.raises(ValueError):
        Color.rgb(12, n, 34)
