from itertools import product

from tubame.core import Color, Palette, Style, Theme


def test_composition_laws() -> None:
    styles = (
        Style(),
        Style(bold=False),
        Style(bold=True, foreground=Palette.error),
        Style(foreground=Color.default, italic=True),
        Style(dim=True, reverse=False),
    )
    for a, b, c in product(styles, repeat=3):
        assert a.merge(Style()) == Style().merge(a) == a
        assert a.merge(b).merge(c) == a.merge(b.merge(c))


def test_reset_is_distinct_from_inheritance() -> None:
    theme = Theme(foreground=Color.white)
    base = Style(bold=True, foreground=Color.red, underline=True)
    result = base.merge(Style(bold=False, foreground=Color.default)).resolve(theme)
    assert result.foreground == Color.default
    assert not result.bold
    assert result.underline
    assert Style().resolve(theme).foreground == Color.white
