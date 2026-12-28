"""Pure, cell-indexed painting. No terminal control codes or environment reads."""

from dataclasses import dataclass
from functools import lru_cache

from ..layout import Proposal, Size
from ..style import Cell, Frame, ResolvedStyle, Row, Style, Theme
from .cells import Line
from .geometry import Box, Outline, Reuse, Tree, needs_refit, solve, viewport

_DEFAULT = Style()


@dataclass(frozen=True, slots=True)
class _Clip:
    left: int
    top: int
    right: int
    bottom: int

    def intersect(self, x: int, y: int, size: Size) -> "_Clip":
        return _Clip(
            max(x, self.left), max(y, self.top), min(x + size.width, self.right), min(y + size.height, self.bottom)
        )


class _Canvas:
    """A short-lived writable buffer; callers only receive frozen rows."""

    def __init__(self, size: Size, theme: Theme, base: Style, *, probe: int | None = None) -> None:
        self.theme = theme
        self.probe = probe
        self.target: tuple[str, ...] | None = None

        self.base = base.resolve(theme)
        self.ascii: dict[str, Cell] = {}
        blank = Cell(" ", self.base)
        self.grid = [[blank] * size.width for _ in range(size.height if probe is None else 1)]

    def row(self, y: int) -> list[Cell]:
        """Hit testing clips traversal to one row and reuses its storage."""
        return self.grid[y if self.probe is None else 0]

    def clear_wide(self, cells: list[Cell], index: int) -> None:
        """An overwrite on either half erases the whole underlying glyph."""
        if self.probe == index:
            self.target = None
        cell = cells[index]
        if cell.width != 1:
            start = index if cell.width == 2 else index - 1
            if self.probe in (start, start + 1):
                self.target = None
            cells[start] = cells[start + 1] = Cell(" ", cell.style)

    def draw_line(
        self,
        line: Line,
        x: int,
        y: int,
        clip: _Clip,
        style: Style,
        *,
        overlay: bool = False,
        target: tuple[str, ...] | None = None,
    ) -> None:
        cells = self.row(y)
        previous: Style | None = None
        ink = self.base
        base_ink = False
        for glyph in line:
            if x >= clip.right:
                break
            end = x + glyph.width
            if clip.left <= x and end <= clip.right:
                if not overlay and (cells[x].text != " " or (glyph.width == 2 and cells[x + 1].text != " ")):
                    raise ValueError("overlapping glyphs")
                if overlay:
                    for index in range(x, end):
                        self.clear_wide(cells, index)
                if self.probe is not None and x <= self.probe < end:
                    self.target = target
                if glyph.style is not previous:
                    ink = _resolve(self.theme, style, glyph.style)
                    base_ink = ink == self.base
                    previous = glyph.style
                if base_ink and glyph.link is None and len(glyph.text) == 1 and glyph.text.isascii():
                    cell = self.ascii.get(glyph.text)
                    if cell is None:
                        cell = self.ascii[glyph.text] = Cell(glyph.text, self.base)
                    cells[x] = cell
                else:
                    cells[x] = Cell(glyph.text, ink, glyph.width, glyph.link)
                if glyph.width == 2:
                    cells[x + 1] = Cell("", ink, 0, glyph.link)
            x = end

    def outline(self, border: Outline, x: int, y: int, size: Size, clip: _Clip, style: Style) -> None:
        tl, tr, bl, br, h, v = border.border.value
        edge = style.merge(border.style)
        ink = edge.resolve(self.theme)
        right = x + size.width - 1
        bottom = y + size.height - 1
        for row in range(clip.top, clip.bottom):
            cells = self.row(row)
            if row in (y, bottom):
                for col in range(clip.left, clip.right):
                    self.clear_wide(cells, col)
                    cells[col] = Cell(h, ink)
            if clip.left <= x < clip.right:
                self.clear_wide(cells, x)
                cells[x] = Cell(tl if row == y else bl if row == bottom else v, ink)
            if right > x and clip.left <= right < clip.right:
                self.clear_wide(cells, right)
                cells[right] = Cell(tr if row == y else br if row == bottom else v, ink)
        if border.title and clip.top <= y < clip.bottom and size.width >= 5:
            title_clip = _Clip(clip.left, clip.top, min(clip.right, right - 1), clip.bottom)
            self.draw_line(border.title, x + 2, y, title_clip, edge, overlay=True)

    def paint(self, box: Box, x: int, y: int, region: _Clip, parent: Style, layered: bool = False) -> None:
        clip = region.intersect(x, y, box.plan.size)
        if clip.left >= clip.right or clip.top >= clip.bottom:
            return
        inherited = box.style == _DEFAULT
        style = parent if inherited else parent.merge(box.style)
        if box.style.background is not None or (not layered and (not inherited or not box.children)):
            blank = Cell(" ", style.resolve(self.theme))
            for row in range(clip.top, clip.bottom):
                cells = self.row(row)
                for col in range(clip.left, clip.right):
                    if layered:
                        self.clear_wide(cells, col)
                    if layered or cells[col].text == " ":
                        cells[col] = blank
        if box.outline:
            self.outline(box.outline, x, y, box.plan.size, clip, style)
        for row in range(clip.top - y, min(clip.bottom - y, len(box.lines))):
            self.draw_line(box.lines[row], x, y + row, clip, style, overlay=layered, target=box.target)
        for slot, child in zip(box.plan.slots, box.children, strict=True):
            self.paint(child, x + slot.x, y + slot.y, clip, style, layered or box.plan.layered)
        if box.children and box.target is not None and self.probe is not None and clip.left <= self.probe < clip.right:
            self.target = box.target


@lru_cache(maxsize=512)
def _resolve(theme: Theme, parent: Style, local: Style) -> ResolvedStyle:
    return parent.merge(local).resolve(theme)


def _viewport(tree: Tree, size: Size, measured: Box | None = None, reuse: Reuse | None = None) -> Box:
    if measured is None:
        box = solve(tree.root, Proposal(size.width), reuse=reuse, fit_height=size.height)
    else:
        box = measured
        if needs_refit(tree.root, box, size.height):
            return solve(tree.root, Proposal(size.width, size.height), reuse=reuse)
    return viewport(box, size.height, tree.selected) if box.plan.size.height > size.height else box


def snapshot(
    tree: Tree, size: Size, theme: Theme, *, fill: bool = False, measured: Box | None = None, reuse: Reuse | None = None
) -> Frame:
    """Resolve layout and style into an immutable rectangular frame."""
    box = _viewport(tree, size, measured, reuse)
    extent = size if fill else box.plan.size
    base = Style(background=tree.root.style.background) if fill else Style()
    canvas = _Canvas(extent, theme, base)
    canvas.paint(box, 0, 0, _Clip(0, 0, extent.width, extent.height), base)
    return tuple(tuple(row) for row in canvas.grid)


def plain(frame: Frame) -> tuple[str, ...]:
    return tuple("".join(cell.text for cell in row) for row in frame)


def differences(previous: Frame | None, current: Frame) -> tuple[tuple[int, Row], ...]:
    """Compare text and style. An empty replacement erases a stale row."""
    if previous is None:
        return tuple(enumerate(current))
    return tuple(
        (i, current[i] if i < len(current) else ())
        for i in range(max(len(previous), len(current)))
        if i >= len(previous) or i >= len(current) or current[i] != previous[i]
    )


def hit(tree: Tree, size: Size, theme: Theme, x: int, y: int) -> tuple[str, ...] | None:
    """Run the same paint order and clips, retaining ownership of the requested cell."""
    if not (0 <= x < size.width and 0 <= y < size.height):
        return None
    box = _viewport(tree, size)
    canvas = _Canvas(box.plan.size, theme, Style(), probe=x)
    canvas.paint(box, 0, 0, _Clip(0, y, size.width, y + 1), Style())
    return canvas.target


def intervals(old: Row, new: Row) -> tuple[tuple[int, int], ...]:
    """Return half-open changed ranges, keeping both frames' wide glyphs intact."""
    result: list[tuple[int, int]] = []
    start: int | None = None
    for x, (a, b) in enumerate(zip(old, new, strict=True)):
        if a is not b and a != b:
            if start is None:
                start = x
        elif start is not None and b.width:
            # An equal continuation can belong to two different leading cells.
            result.append((start, x))
            start = None
    if start is not None:
        result.append((start, len(new)))
    return tuple(result)
