from typing import Never, assert_type

import pytest

from tubame import (
    Badge,
    Border,
    Button,
    Color,
    Panel,
    ProgressBar,
    Rule,
    Size,
    Style,
    Text,
    Theme,
    View,
    VStack,
)
from tubame._render.paint import plain, snapshot
from tubame._view.core import project, view_key


def test_outline_and_title_do_not_override_children() -> None:
    tree = Panel(Button("id", "OK", on_press=1), title="日", style=Style(foreground=Color.red))
    assert_type(tree, View[int])
    frame = snapshot(project(tree, ("id",)), Size(20, 5), Theme())
    assert plain(frame) == ("╭─ 日 ─╮", "│› OK  │", "╰──────╯")
    assert frame[0][3].width == 2
    assert frame[1][0].style.foreground == Color.red
    assert frame[1][1].style.foreground == Theme().primary
    assert view_key(tree, ("id",), " ")[1] is not None


def test_decorations_at_small_sizes() -> None:
    for border in Border:
        for width in range(13):
            for height in range(5):
                frame = snapshot(
                    project(Text("Wide").border(border, title="Title日"), None), Size(width, height), Theme()
                )
                assert all(len(row) <= width for row in frame)
                for row in frame:
                    for i, cell in enumerate(row):
                        if cell.width == 2:
                            assert row[i + 1].width == 0
                        if cell.width == 0:
                            assert i > 0 and row[i - 1].width == 2


def test_widgets_adapt_to_width() -> None:
    widgets = VStack(Rule(), ProgressBar(0.5), Rule(), Badge("OK"))
    assert_type(widgets, View[Never])
    frame = snapshot(project(widgets, None), Size(6, 10), Theme())
    assert plain(frame) == ("──────", "███░░░", "──────", " OK   ")
    assert frame[3][0].style.reverse and frame[3][0].style.bold
    assert not frame[3][-1].style.reverse
    for invalid in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError):
            ProgressBar(invalid)
    with pytest.raises(ValueError):
        Text("x").border(title="bad\ntitle")
