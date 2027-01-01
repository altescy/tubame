import pytest

from tubame.core import Proposal, Span
from tubame.core._render.caret import Editor
from tubame.core._render.cells import columns, wrap


@pytest.mark.parametrize("monochrome", [True, False])
def test_insertion_offsets_match_wrapped_prefixes(monochrome: bool) -> None:
    # Independent oracle: render each possible caret placement from scratch.
    for raw in ("abcd", "a日b界", "ab\nc\n\nxyz", "abcdefghi\n12", "日\nabc界de"):
        for width in (1, 2, 3, 4, 6, 10):

            def position(text: str, glyph: str, width: int = width) -> tuple[int, int]:
                lines = wrap((Span("> " + text + glyph),), Proposal(width))
                return len(lines) - 1, columns(lines[-1][:-1])

            glyphs = [ch if not monochrome and ch != "\n" else "_" for ch in raw] + ["_"]
            stops = [position(raw[:i], glyph) for i, glyph in enumerate(glyphs)]
            for i, (row, col) in enumerate(stops):
                covered = int(glyphs[i] != "_")
                editor = Editor(
                    "> " + raw[:i] + glyphs[i] + raw[i + covered :], 2, i + 2, covered, monochrome=monochrome
                )
                assert editor.click(width, col, row) == i
                for delta in (-1, 1):
                    candidates = [(abs(x - col), j) for j, (y, x) in enumerate(stops) if y == row + delta]
                    assert editor.vertical(width, delta) == min(candidates, default=(0, i))[1], (raw, width, i, delta)


def test_normalized_source_offsets() -> None:
    editor = Editor("> e\u0301日x_", 2, 6, 0, monochrome=True)
    assert [editor.click(None, i, 0) for i in range(7)] == [0, 0, 0, 2, 2, 3, 4]
    assert editor.click(4, 0, 1) == 2
    assert editor.click(4, 1, 1) == 2
    assert editor.click(4, 2, 1) == 3
    assert editor.click(4, 3, 0) is None
