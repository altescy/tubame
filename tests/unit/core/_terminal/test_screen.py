import pytest

from tubame.core import Cell, ColorDepth, Frame
from tubame.core._terminal.screen import Alternate, InPlace, Screen


def frame(*rows: str) -> Frame:
    return tuple(tuple(Cell(ch) for ch in row) for row in rows)


def test_shrink_and_no_changes() -> None:
    writes: list[str] = []
    screen = Screen(writes.append, 3, full=False, keep=True)
    screen.enter()
    screen.draw(frame("foo", "bar"))
    screen.draw(frame("foo", "bar"))
    assert len(writes) == 2
    screen.draw(frame("foo"))
    assert "foo" not in writes[-1]
    assert "\x1b[2K" in writes[-1]
    screen.leave()
    assert writes[-1].count("\r\n") == 1
    assert "\x1b[2J" not in "".join(writes)


def test_failed_write_does_not_commit_frame() -> None:
    writes: list[str] = []

    def flaky(s: str) -> None:
        writes.append(s)
        if len(writes) == 1:
            raise OSError("output unavailable")

    screen = Screen(flaky, 1, full=False, keep=False)
    with pytest.raises(OSError):
        screen.draw(frame("test"))
    screen.draw(frame("test"))
    assert len(writes) == 2
    assert writes[0] == writes[1]


def test_clear_returns_to_origin() -> None:
    writes: list[str] = []
    screen = Screen(writes.append, 3, full=False, keep=False)
    screen.enter()
    screen.leave()
    assert "\r\x1b[3M" in writes[-1]


def test_full_screen_absolute_addressing_and_invalidation() -> None:
    writes: list[str] = []
    screen = Screen(writes.append, 2, full=True, keep=False)
    screen.enter()
    assert "\x1b[?1049h" in writes[0]
    screen.draw(frame("abcd", "efgh"))
    screen.draw(frame("abcd", "EFGH"))
    assert writes[-1] == "\x1b[2;1HEFGH\r\x1b[H"
    screen.draw(frame("abcd", "EFGH"), reservation=(2, 2))
    assert "\x1b[2J" in writes[-1] and "abcd" in writes[-1]
    screen.leave()
    assert "\x1b[?1049l" in writes[-1]


def test_inline_reflow_uses_physical_height_and_preserves_history() -> None:
    writes: list[str] = []
    screen = Screen(writes.append, 1, full=False, keep=False)
    screen.draw(frame("a long line"))
    screen.draw(frame("a", "b"), reservation=(2, 9))
    assert writes[-1].startswith("\r\x1b[9M")
    assert "\x1b[2J" not in writes[-1] and "\x1b[3J" not in writes[-1]
    screen.leave()
    assert "\x1b[2M" in writes[-1]


def test_mouse_reporting_is_opt_in_and_paired() -> None:
    for full in (True, False):
        for mouse in (True, False):
            writes: list[str] = []
            screen = Screen(writes.append, 3, full=full, keep=False, mouse=mouse)
            screen.enter()
            screen.leave()
            assert ("\x1b[?1002h\x1b[?1006h" in writes[0]) == (full and mouse)
            assert ("\x1b[?1006l\x1b[?1002l" in writes[1]) == (full and mouse)


def test_growth_is_incremental_and_atomic() -> None:
    writes: list[str] = []

    def write(output: str) -> None:
        writes.append(output)
        if len(writes) == 2:
            raise OSError("retry")

    screen = Screen(write, 2, full=False, keep=False)
    screen.draw(frame("first", "second"))
    with pytest.raises(OSError):
        screen.draw(frame("first", "second", "third", "fourth"), grow_limit=6)
    screen.draw(frame("first", "second", "third", "fourth"), grow_limit=6)
    assert writes[1] == writes[2]
    assert writes[2].startswith("\x1b[1B\r\n\r\n\x1b[3A")
    assert "first" not in writes[2] and "second" not in writes[2]
    screen.draw(frame("first"), grow_limit=6)
    assert writes[-1].count("\x1b[2K") == 3
    screen.draw(frame("first", "second", "third"), grow_limit=6)
    assert "\n" not in writes[-1]
    screen.leave()
    assert "\x1b[4M" in writes[-1]


def test_resize_restarts_reservation() -> None:
    writes: list[str] = []
    screen = Screen(writes.append, 1, full=False, keep=True)
    screen.draw(frame("a", "b", "c"), grow_limit=6)
    screen.suspend(6)
    screen.draw(frame("a"), reservation=(1, 6))
    screen.draw(frame("a", "b"), grow_limit=6)
    assert writes[-1].count("\n") == 1
    screen.draw(frame("a"), grow_limit=6)
    screen.leave()
    assert writes[-1].count("\n") == 1


@pytest.mark.parametrize("full", [False, True])
def test_partial_runs_and_link_cost(full: bool) -> None:
    surface = Alternate() if full else InPlace(True)
    depth = ColorDepth.TRUECOLOR
    old = frame("." * 80)
    near = surface.render(old, frame("..x..y" + "." * 74), depth)
    assert "x..y" in near and "..." not in near
    far = surface.render(old, frame("..x" + "." * 74 + "y.."), depth)
    assert "x" in far and "y" in far and "." not in far
    url = "https://example.org/" + "a" * 100

    def linked(text: str) -> Frame:
        return (tuple(Cell(ch, link=url) for ch in text),)

    changed = linked("x" + "." * 78 + "y")
    patch = surface.render(linked("." * 80), changed, depth)
    assert patch.count(url) == 1
    assert len(patch.encode()) <= len(surface.render(None, changed, depth).encode())


def test_retry_does_not_lose_a_partial_update() -> None:
    writes: list[str] = []

    def write(data: str) -> None:
        writes.append(data)
        if len(writes) == 2:
            raise OSError("retry")

    screen = Screen(write, 1, full=False, keep=False)
    screen.draw(frame("unchanged 1"))
    with pytest.raises(OSError):
        screen.draw(frame("unchanged 2"))
    screen.draw(frame("unchanged 2"))
    assert writes[1] == writes[2] and "unchanged" not in writes[2]


def test_fragmented_updates_fall_back_to_a_complete_row() -> None:
    before = frame("." * 200)
    after = frame("x........." * 20)
    surface = Alternate()
    depth = ColorDepth.TRUECOLOR
    assert surface.render(before, after, depth) == surface.render(None, after, depth)


@pytest.mark.parametrize("surface", [Alternate(), InPlace(True)])
def test_sparse_runs_keep_color_and_close_links_before_moving(surface: Alternate | InPlace) -> None:
    from tubame.core import Color, ResolvedStyle

    link = "https://example.org/a"
    green = ResolvedStyle(foreground=Color.green)

    def cells(ch: str) -> Frame:
        return (
            tuple(Cell(ch if i in (2, 62) else " ", green, link=link if i in (2, 62) else None) for i in range(120)),
        )

    patch = surface.render(cells("a"), cells("b"), ColorDepth.TRUECOLOR)
    assert patch.count("\x1b[32m") == patch.count("\x1b[0m") == 1
    assert patch.count(link) == patch.count("b\x1b]8;;\x1b\\") == 2
