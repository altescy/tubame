from typing import Never

import pytest

from tubame.builtin.content import JSON, Code, Pretty
from tubame.core import App, Done, Size, Span, State, Style, View


def render(view: View[Never]) -> State[int, int]:
    return App[int, int](initial=0, view=lambda _: view, update=lambda n, _: Done(n)).start()


@pytest.mark.parametrize(
    "source", ["x = (", "if True:\n  pass\n x", "x = '''", "日 = 3 # text", "a = 'a'\n\n", "print(f'{x}')"]
)
def test_python_source_round_trip(source: str) -> None:
    state = render(Code(source, language="python"))
    assert "\n".join(line.rstrip() for line in state.lines(Size(80, 12))) == source


def test_line_numbers_and_multiline_styles() -> None:
    state = render(Code("def f():\r\n\t'''a\nb'''", language="py", line_numbers=True))
    size = Size(30, 5)
    assert [s.rstrip() for s in state.lines(size)] == ["1 │ def f():", "2 │     '''a", "3 │ b'''"]
    cells = state.cells(size)
    assert cells[0][4].style.bold and cells[0][0].style.dim
    assert cells[1][8].style.foreground == cells[2][4].style.foreground != cells[0][4].style.foreground


def test_external_lexer() -> None:
    view = Code("X", highlighter=lambda source: (Span(source, Style(reverse=True)),))
    assert render(view).cells(Size(8, 1))[0][0].style.reverse
    with pytest.raises(ValueError):
        Code("abc", highlighter=lambda _: (Span("bad"),))
    with pytest.raises(ValueError):
        Code("a", tab_size=0)


def test_data() -> None:
    size = Size(42, 8)
    values = {"日本": True, "a": None}
    assert [s.rstrip() for s in render(JSON(values, sort_keys=True)).lines(size)] == [
        "{",
        '  "a": null,',
        '  "日本": true',
        "}",
    ]
    assert render(Pretty({"x": 1})).lines(size) == ("{'x': 1}",)
    with pytest.raises(ValueError):
        JSON(float("nan"))
    with pytest.raises(ValueError):
        Pretty("x", width=0)


def test_numbered_excerpt_preserves_token_styles_and_links() -> None:
    def highlight(source: str) -> tuple[Span, ...]:
        return (Span(source, Style(italic=True), "https://example.com"),)

    state = render(Code("a\nb", line_numbers=True, start_line=9, highlight_lines=[10], highlighter=highlight))
    cells = state.cells(Size(15, 2))
    assert [line.rstrip() for line in state.lines(Size(15, 2))] == [" 9 │ a", "10 │ b"]
    assert cells[1][5].style.bold and cells[1][5].style.italic and not cells[0][5].style.bold
    assert cells[1][5].link == "https://example.com" and cells[1][0].link is None
    with pytest.raises(ValueError, match="positive"):
        Code("abc", highlight_lines=[0])
