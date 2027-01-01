import pytest

from tubame.builtin.content import Link
from tubame.builtin.layout import VStack
from tubame.core import App, Cell, ColorDepth, Done, Size, Span, Text
from tubame.core._render.paint import differences
from tubame.core._terminal.ansi import encode


@pytest.mark.parametrize(
    "url",
    [
        "file:///tmp/a",
        "https://host\x07x",
        "https://host\x1b\\",
        "https://host\n",
        "https://x\x9c",
        "https://a b",
        "https://a:b@host",
        "http://",
        "https://example.org:65536",
        "https://a/" + "x" * 2048,
    ],
)
def test_unsafe_destination(url: str) -> None:
    with pytest.raises(ValueError):
        Link("x", url)
    with pytest.raises(ValueError):
        Cell("x", link=url)


@pytest.mark.parametrize("width", [1, 7, 22, 80])
def test_document_windows_match_complete_layout(width: int) -> None:
    from tubame.builtin.content import Code, Markdown
    from tubame.core import Color, ScrollView

    source = "x = '''日本語\n0123456789\nlast'''\n\nprint(x)\n"
    markdown = "# Header\n- [x] e\u0301\n[link](https://example.org)\n---\n```py\n" + source + "```\n\n> tail"
    for view in (
        Markdown(markdown).background(Color.blue),
        Code(source, language="python", start_line=98, line_numbers=True, highlight_lines=(99, 101)),
    ):
        # A zero inset forces ordinary measurement of the complete subtree.
        for offset in (0, 1, 4, 15, 1000, None):
            window = ScrollView(view, height=3, offset=offset)
            full = ScrollView(view.padding(0), height=3, offset=offset)
            size = Size(width, 3)
            a = App[int, int](initial=0, view=lambda _, v=window: v, update=lambda _, n: Done(n))
            b = App[int, int](initial=0, view=lambda _, v=full: v, update=lambda _, n: Done(n))
            assert a.start().cells(size) == b.start().cells(size)


def test_documents_wrap_only_visible_blocks_and_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    from tubame.builtin.content import Code, Markdown
    from tubame.core import FullScreen, Inline, Proposal, ScrollView
    from tubame.core._app import Renderer
    from tubame.core._render import geometry
    from tubame.core._render.cells import Line

    calls: list[str] = []
    original = geometry.wrap

    def count(spans: tuple[Span, ...], p: Proposal, *, isolated: bool = False) -> tuple[Line, ...]:
        calls.append("".join(s.text for s in spans))
        return original(spans, p, isolated=isolated)

    monkeypatch.setattr(geometry, "wrap", count)
    source = "\n".join(f"line {i}" for i in range(1000))
    for view in (Code(source), Markdown(source)):
        for mode in (FullScreen(), Inline()):
            for offset in (0, 500, None):
                body = ScrollView(view, height=4, offset=offset) if offset != 0 else view
                state = App[int, int](initial=0, view=lambda _, v=body: v, update=lambda _, n: Done(n)).start()
                calls.clear()
                Renderer().render(state, mode, 24, 4)
                start = 996 if offset is None else offset
                assert "\n".join(calls) == "\n".join(f"line {i}" for i in range(start, start + 4))


def test_osc8_boundaries_and_snapshots() -> None:
    url = "https://example.org"
    app = App[str, str](
        initial=url, view=lambda s: VStack(Link("日本a", s), Text(Span("x", link=s), "y")), update=lambda _, s: Done(s)
    )
    state = app.start()
    size = Size(3, 4)
    frame = state.cells(size)
    assert frame[0][1].link == url
    assert state.lines(size) == ("日 ", "本a", "xy ")
    opening = f"\x1b]8;;{url}\x1b\\"
    close = "\x1b]8;;\x1b\\"
    for row in frame:
        output = encode(row, ColorDepth.ANSI16)
        assert output.count(opening) == output.count(close) == 1
        assert "\x1b" not in encode(row, ColorDepth.MONO)
    assert close + "y" in encode(frame[2], ColorDepth.ANSI16)
    assert len(differences(frame, app.snapshot(url + "/a").cells(size))) == 3
