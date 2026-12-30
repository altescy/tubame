"""Pure, cell-indexed painting. No terminal control codes or environment reads."""

from dataclasses import dataclass
from functools import lru_cache

from ..layout import Proposal, Size
from ..style import Cell, Frame, ResolvedStyle, Row, Style, Theme
from .cells import Line
from .geometry import Box, Outline, Position, Reuse, Tree, needs_refit, solve, viewport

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


@lru_cache(maxsize=64)
def _ascii(ink: ResolvedStyle) -> dict[str, Cell]:
    """Share only immutable single-column ASCII cells, at most 128 per style."""
    return {" ": Cell(" ", ink)}


# Only fully visible measured groups on a clean rectangle can be copied.
# Identity pins the measured box; placement is intentionally not part of the key.
MAX_CELLS = 32768

type Strip = tuple[Box, Style, bool, Frame]
type Strips = dict[int, Strip]


class RowPaint:
    """One draw's bounded reuse of the previous draw's resolved cells."""

    def __init__(self, previous: Strips, eligible: set[int]) -> None:
        self.previous = previous
        self.eligible = eligible
        self.current: Strips = {}
        self.remaining = MAX_CELLS


class _Canvas:
    """A short-lived writable buffer; callers only receive frozen rows."""

    def __init__(self, size: Size, theme: Theme, base: Style, *, probe: int | None = None) -> None:
        self.theme = theme
        self.probe = probe
        self.stack: tuple[Box, ...] = ()
        self.panes: tuple[Box, ...] = ()
        self.cursor: int | None = None
        self.target: tuple[str, ...] | None = None

        self.base = base.resolve(theme)
        self.cache: RowPaint | None = None
        self.blank = blank = _ascii(self.base)[" "]
        self.grid = [[blank] * size.width for _ in range(size.height if probe is None else 1)]

    def row(self, y: int) -> list[Cell]:
        """Hit testing clips traversal to one row and reuses its storage."""
        return self.grid[y if self.probe is None else 0]

    def clear_wide(self, cells: list[Cell], index: int) -> None:
        """An overwrite on either half erases the whole underlying glyph."""
        if self.probe == index:
            self.target = None
            self.panes = self.stack
            self.cursor = None
        cell = cells[index]
        if cell.width != 1:
            start = index if cell.width == 2 else index - 1
            if self.probe in (start, start + 1):
                self.target = None
                self.panes = self.stack
                self.cursor = None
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
        ascii_cells: dict[str, Cell] = {}
        for glyph in line:
            if x >= clip.right:
                break
            end = x + glyph.width
            if clip.left <= x and end <= clip.right:
                if not overlay and (cells[x].text != " " or (glyph.width == 2 and cells[x + 1].text != " ")):
                    raise ValueError("overlapping glyphs")
                if overlay:
                    # The new glyph takes ownership below. Only wide cells
                    # can leave a second half outside the overwritten range.
                    if cells[x].width != 1:
                        self.clear_wide(cells, x)
                    if glyph.width == 2 and cells[x + 1].width != 1:
                        self.clear_wide(cells, x + 1)
                if self.probe is not None and x <= self.probe < end:
                    self.target = target
                    self.panes = self.stack
                    self.cursor = None
                if glyph.style is not previous:
                    ink = _resolve(self.theme, style, glyph.style)
                    ascii_cells = _ascii(ink)
                    previous = glyph.style
                if glyph.link is None and len(glyph.text) == 1 and glyph.text.isascii():
                    cell = ascii_cells.get(glyph.text)
                    if cell is None:
                        cell = ascii_cells[glyph.text] = Cell(glyph.text, ink)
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
        cache = self.cache
        save = False
        if cache is not None and id(box) in cache.eligible:
            w, h = box.plan.size.width, box.plan.size.height
            if (
                clip.left == x
                and clip.top == y
                and clip.right == x + w
                and clip.bottom == y + h
                and w * h <= cache.remaining
                and all(self.grid[j][x : x + w].count(self.blank) == w for j in range(y, y + h))
            ):
                cache.remaining -= w * h
                old = cache.previous.get(id(box))
                if old is not None and old[0] is box and old[1] == parent and old[2] == layered:
                    for j, strip in enumerate(old[3], y):
                        self.grid[j][x : x + w] = strip
                    cache.current[id(box)] = old
                    return
                save = True
        prior = self.stack
        if self.probe is not None and box.clip is not None and clip.left <= self.probe < clip.right:
            self.stack = (*prior, box)
            self.panes = self.stack
        inherited = box.style == _DEFAULT
        style = parent if inherited else parent.merge(box.style)
        if box.style.background is not None or (not layered and (not inherited or not box.children)):
            blank = _ascii(style.resolve(self.theme))[" "]
            fill = [blank] * (clip.right - clip.left) if layered else None
            for row in range(clip.top, clip.bottom):
                cells = self.row(row)
                if fill is not None:
                    # Only the edges can split a wide glyph. The interior
                    # is fully replaced, including any previous hit target.
                    if cells[clip.left].width == 0:
                        self.clear_wide(cells, clip.left)
                    if cells[clip.right - 1].width == 2:
                        self.clear_wide(cells, clip.right - 1)
                    if self.probe is not None and clip.left <= self.probe < clip.right:
                        self.target = self.cursor = None
                        self.panes = self.stack
                    cells[clip.left : clip.right] = fill
                else:
                    for col in range(clip.left, clip.right):
                        if cells[col].text == " ":
                            cells[col] = blank
        if box.outline:
            self.outline(box.outline, x, y, box.plan.size, clip, style)
        for row in range(clip.top - y, min(clip.bottom - y, len(box.lines))):
            self.draw_line(box.lines[row], x, y + row, clip, style, overlay=layered, target=box.target)
        if self.probe is not None and box.editor and self.target == box.target:
            editor, width = box.editor
            self.cursor = editor.click(width, self.probe - x, clip.top - y)
        for slot, child in zip(box.plan.slots, box.children, strict=True):
            self.paint(child, x + slot.x, y + slot.y, clip, style, layered or box.plan.layered)
        if box.children and box.target is not None and self.probe is not None and clip.left <= self.probe < clip.right:
            self.target = box.target
            self.cursor = None
            self.panes = self.stack
        if save and cache is not None:
            strips = tuple(tuple(self.grid[j][x : clip.right]) for j in range(y, clip.bottom))
            cache.current[id(box)] = (box, parent, layered, strips)
        self.stack = prior


@lru_cache(maxsize=512)
def _resolve(theme: Theme, parent: Style, local: Style) -> ResolvedStyle:
    return parent.merge(local).resolve(theme)


def layout(tree: Tree, size: Size, measured: Box | None = None, reuse: Reuse | None = None) -> Box:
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
    box = layout(tree, size, measured, reuse)
    return raster(tree, box, size, theme, fill=fill)


def raster(tree: Tree, box: Box, size: Size, theme: Theme, *, fill: bool, cache: RowPaint | None = None) -> Frame:
    """Paint a completed layout without measuring it again."""
    extent = size if fill else box.plan.size
    base = Style(background=tree.root.style.background) if fill else Style()
    canvas = _Canvas(extent, theme, base)
    canvas.cache = cache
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


def positions(root: Box) -> tuple[Position, ...]:
    """Capture only paths and coordinates, never measured nodes or callbacks."""
    found: list[Position] = []

    def visit(box: Box) -> None:
        if box.position is not None:
            found.append(box.position)
        for child in box.children:
            visit(child)

    visit(root)
    return tuple(found)


def hit(box: Box, size: Size, theme: Theme, x: int, y: int) -> tuple[tuple[str, ...] | None, int | None]:
    """Probe one painted position, including its optional text insertion offset."""
    if not (0 <= x < size.width and 0 <= y < size.height):
        return None, None
    canvas = _Canvas(box.plan.size, theme, Style(), probe=x)
    canvas.paint(box, 0, 0, _Clip(0, y, size.width, y + 1), Style())
    return canvas.target, canvas.cursor


def wheel_hit(box: Box, size: Size, theme: Theme, x: int, y: int) -> tuple[tuple[str, ...] | None, tuple[Box, ...]]:
    """Probe the same paint order as clicks, including passive viewport space."""
    if not (0 <= x < size.width and 0 <= y < size.height):
        return None, ()
    canvas = _Canvas(box.plan.size, theme, Style(), probe=x)
    canvas.paint(box, 0, 0, _Clip(0, y, size.width, y + 1), Style())
    return canvas.target, canvas.panes


def vertical(root: Box, delta: int, focus: tuple[str, ...] | None) -> int | None:
    """Use the editor's final proposal, including parent padding and nested scrolls."""
    stack = [root]
    while stack:
        box = stack.pop()
        if box.editor is not None and box.target == focus and box.caret_row is not None:
            editor, width = box.editor
            return editor.vertical(width, delta)
        stack.extend(box.children)
    return None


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
