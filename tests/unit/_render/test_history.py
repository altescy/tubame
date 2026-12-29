"""Log geometry must match independent wrapping at every physical offset."""

import pytest

from tubame import Proposal, RichText, Size, Span, Style
from tubame._render.cells import columns, wrap
from tubame._render.history import Entry, History


@pytest.mark.parametrize("width", [None, 0, 1, 2, 3, 4, 7, 12, 80])
def test_extents_and_intersections(width: int | None) -> None:
    entries: tuple[Entry, ...] = (
        "",
        "a",
        "b",
        "\n",
        "\n\n",
        "a\r\nb",
        "   ",
        "\u0301",
        "a\u0308b",
        "xyz界\u0301",
        "x\t\x00\x1b",
        "a👩‍💻b",
        "a🇺🇸b",
        "A1️⃣B",
        "a\u0600bc",
        "a界b日c",
        "xy\nz\n",
        RichText("prefix e", Span("\u0301界", Style(bold=True)), "abc"),
        Span("a\nb", link="https://example.org"),
        "hello",
        "world",
        "abcde",
        "long" * 12,
    )
    log = History.build(entries)
    y = widest = 0
    offsets: list[tuple[int, int, Entry]] = []
    for entry in entries:
        lines = wrap(RichText(entry).spans, Proposal(width))
        widest = max(widest, max(map(columns, lines), default=0))
        offsets.append((y, y + len(lines), entry))
        y += len(lines)
    size = log.measure(width)
    assert size == Size(widest, y)
    for top in range(y + 1):
        for height in (0, 1, 4, y):
            actual = sorted(log.visible(width, size, top, height), key=lambda pair: pair[0])
            expected = [
                (start, entry) for start, end, entry in offsets if height and start < top + height and end > top
            ]
            assert actual == expected


def test_repeated_shapes_share_geometry_without_merging_content() -> None:
    entries = tuple(f"{i:06d} 日本語\nline" for i in range(10000))
    log = History.build(entries)
    assert len(log.runs) == 1
    size = log.measure(8)
    assert size == Size(7, 30000)
    assert list(log.visible(8, size, 15001, 3)) == [(15000, entries[5000]), (15003, entries[5001])]


def test_large_log_wraps_only_entries_in_the_actual_root_viewport(monkeypatch: pytest.MonkeyPatch) -> None:
    from tubame import App, Done, FullScreen, Inline, LogView
    from tubame._app import Renderer
    from tubame._render import geometry
    from tubame._render.cells import Line

    calls: list[str] = []
    original = geometry.wrap

    def count(spans: tuple[Span, ...], p: Proposal, *, isolated: bool = False) -> tuple[Line, ...]:
        calls.append(spans[0].text)
        return original(spans, p, isolated=isolated)

    monkeypatch.setattr(geometry, "wrap", count)
    for mode in (FullScreen(), Inline()):
        for offset in (None, 0, 5000):
            view = LogView(map(str, range(10000)), height=10000, offset=offset)
            state = App[int, int](initial=0, view=lambda _, view=view: view, update=lambda n, _: Done(n)).start()
            calls.clear()
            Renderer().render(state, mode, 24, 4)
            start = 9996 if offset is None else offset
            assert calls == list(map(str, range(start, start + 4)))
