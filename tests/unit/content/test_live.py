import pytest

from tubame import App, Done, LogView, Palette, Size, Spinner, Text


def test_tail_follows_wrapped_rows() -> None:
    app = App[int, int](
        initial=0, view=lambda _: LogView(iter(["old", "a", "日bcde"]), height=2, limit=2), update=lambda n, _: Done(n)
    )
    assert app.start().lines(Size(3, 2)) == ("日b", "cde")
    assert app.start().lines(Size(6, 2)) == ("a     ", "日bcde")
    assert app.start().lines(Size(3, 1)) == ("cde",)
    with pytest.raises(ValueError):
        LogView([], limit=0)


def test_explicit_offset_and_tick() -> None:
    app = App[int, int](
        initial=0, view=lambda _: LogView(["one", "two", "three"], height=1, offset=1), update=lambda n, _: Done(n)
    )
    assert app.start().lines(Size(10, 1)) == ("two  ",)
    assert Spinner(3, frames=("a", "b")).project(None) == Text("b").foreground(Palette.primary).project(None)
    with pytest.raises(ValueError):
        Spinner(0, frames=())
