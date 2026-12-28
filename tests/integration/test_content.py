import pytest

from tubame import App, Cell, ColorDepth, Done, Link, Size, Span, Text, VStack
from tubame._render.paint import differences
from tubame._terminal.ansi import encode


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
    assert len(differences(frame, app.snapshot(url + "/a", None).cells(size))) == 3
