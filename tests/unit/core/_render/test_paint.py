import pytest

from tubame.core import Color, Frame, Group, Plan, Proposal, Size, Slot, Spacer, Span, Style, Text, Theme
from tubame.core._render.cells import glyphs
from tubame.core._render.geometry import Tree
from tubame.core._render.paint import differences, intervals, plain, snapshot
from tubame.core._view.core import project
from tubame.core.layout import Stack
from tubame.core.style import Row


def lines(tree: Tree, size: Size) -> tuple[str, ...]:
    return plain(snapshot(tree, size, Theme()))


def test_bounds_and_snapshots() -> None:
    row = Group(Stack("x", gap=1), Text("abcd"), Text("日本語"))
    assert lines(project(row, None), Size(5, 3)) == ("ab 日", "cd 本", "   語")
    a = Text("ab").padding().frame(width=3)
    b = Text("ab").frame(width=3).padding()
    assert lines(project(a, None), Size(5, 4)) == ("   ", " a ", " b ", "   ")
    assert lines(project(b, None), Size(5, 4)) == ("     ", " ab  ", "     ")
    for view in (
        row,
        a,
        b,
        Group(Stack("y"), row, Spacer(), Text("Z")),
        Group(Stack("x"), Spacer(), Text("X")),
        Text(""),
    ):
        for width in range(17):
            for height in range(9):
                output = lines(project(view, None), Size(width, height))
                assert len(output) <= height
                assert all(sum(n for _, n in glyphs(s)) <= width for s in output)


def test_custom_layout_clips_wide_glyphs() -> None:
    for x in (-1, 0):
        tree = Group(lambda p, c, x=x: Plan(Size(1, 1), (Slot(x, 0, Proposal()),)), Text("日"))
        assert lines(project(tree, None), Size(1, 1)) == (" ",)
    for invalid in (Plan(Size(2, 1), ()), Plan(Size(3, 1), (Slot(0, 0, Proposal()),))):
        with pytest.raises(ValueError):
            lines(project(Group(lambda p, c, invalid=invalid: invalid, Text("X")), None), Size(2, 1))


def test_row_replacement_matches_full_draw() -> None:
    frames: tuple[Frame, ...] = (
        *[
            snapshot(project(Text(s), None), Size(20, 8), Theme())
            for s in ("日本\nunchanged\nold", "a\nunchanged", "x\ny\nz")
        ],
        (),
    )
    assert differences(None, frames[0]) == tuple(enumerate(frames[0]))
    for prev in frames:
        assert not differences(prev, prev)
        for current in frames:
            rows = [*prev, (), (), ()]
            for index, text in differences(prev, current):
                rows[index] = text
            assert tuple(rows[: len(current)]) == current
            assert not any(rows[len(current) :])


def test_ascii_cells_preserve_links_style_and_theme() -> None:
    url = "https://example.org/a"
    text = Text("x", Span("x", link=url), Span("x", Style(bold=True)), "x", Span("日", link=url))
    for color in (Color.green, Color.red):
        row = snapshot(project(text, None), Size(6, 1), Theme(foreground=color))[0]
        assert row[0] == row[3] and not row[0].style.bold
        assert all(c.style.foreground == color for c in row)
        assert row[2].style.bold
        assert [c.link for c in row] == [None, url, None, None, url, url]
        assert (row[4].width, row[5].width) == (2, 0)


def test_layered_background_clears_both_split_wide_edges() -> None:
    slots = (Slot(0, 0, Proposal()), Slot(1, 0, Proposal()))
    cover = Text("    ").background(Color.red)
    view = Group(lambda p, c: Plan(Size(6, 1), slots, layered=True), Text("日ab本"), cover)
    (row,) = snapshot(project(view, None), Size(6, 1), Theme())
    assert all(cell.text == " " and cell.width == 1 for cell in row)
    assert [cell.style.background for cell in row] == [Color.default] + [Color.red] * 4 + [Color.default]


def test_overlap_on_second_cell_of_a_wide_glyph() -> None:
    slots = (Slot(1, 0, Proposal()), Slot(0, 0, Proposal()))
    view = Group(lambda p, c: Plan(Size(2, 1), slots), Text("x"), Text("界"))
    with pytest.raises(ValueError, match="overlapping glyphs"):
        snapshot(project(view, None), Size(2, 1), Theme())


def test_changed_intervals_do_not_split_either_frames_wide_glyphs() -> None:
    def row(text: str) -> Row:
        return snapshot(project(Text(text), None), Size(30, 1), Theme())[0]

    assert intervals(row("a日b"), row("a界b")) == ((1, 3),)
    assert intervals(row("a日b"), row("ab日")) == ((1, 4),)
    assert intervals(row("ab日"), row("a日b")) == ((1, 4),)
    assert intervals(row("日a語"), row("本a界")) == ((0, 2), (3, 5))
    assert intervals(row("abc"), row("abc")) == ()
