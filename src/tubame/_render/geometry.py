"""Measure the element tree. Presentation follows the chosen boxes, never the cache key alone."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from functools import cache

from ..layout import Alignment, Child, Layout, Plan, Proposal, Size, Slot, Stack, Tracks, cap
from ..layout._bounds import Bounds, FrameLayout
from ..layout._composition import natural_tracks
from ..style import Border, RichText, Span, Style
from .caret import Editor
from .cells import Line, columns, wrap
from .history import History, text_extent, text_window


@dataclass(frozen=True, slots=True)
class Outline:
    border: Border
    title: Line
    style: Style


@dataclass(frozen=True, slots=True)
class Text:
    spans: tuple[Span, ...]
    style: Style = field(default_factory=Style)
    target: tuple[str, ...] | None = None
    caret: int | None = None
    editor: Editor | None = None


@dataclass(frozen=True, slots=True)
class Stretch:
    """A single line that adapts to the proposed width."""

    content: Callable[[int], tuple[Span, ...]]
    natural: int
    style: Style = field(default_factory=Style)


@dataclass(frozen=True, slots=True)
class Spacer:
    weight: int = 1
    style: Style = field(default_factory=Style)

    def __post_init__(self) -> None:
        if self.weight <= 0:
            raise ValueError("non-positive spacer weight")


@dataclass(frozen=True, slots=True)
class Group:
    layout: Layout
    children: tuple["Element", ...]
    style: Style = field(default_factory=Style)
    outline: Outline | None = None
    target: tuple[str, ...] | None = None
    ordinal: int | None = None


@dataclass(frozen=True, slots=True)
class Position:
    """A control's top relative to one enclosing scroll, in terminal lines."""

    path: tuple[str, ...]
    depth: int
    row: int


type PaneKey = tuple[tuple[str, ...], tuple[int, ...], int | None]


@dataclass(frozen=True, slots=True)
class Pan:
    """A manual origin, relative to a keyed row for virtual windows."""

    key: PaneKey
    offset: int | None
    anchor: Position | None = None
    index: int = 0


@dataclass(frozen=True, slots=True)
class ClipInfo:
    key: PaneKey
    depth: int | None
    before: bool = False
    after: bool = False
    windowed: bool = False
    ordinal: bool = False


@dataclass(frozen=True, slots=True)
class Lazy:
    count: int
    rows: Callable[[int, int], Group]
    index: int = 0
    keyed: bool = False
    selected: int | None = None


@dataclass(frozen=True, slots=True)
class Window:
    """A projected slice plus the complete stack for intrinsic probes and underfill."""

    first: int
    full: Callable[[], "Tree"]
    batches: Callable[[], Iterator[Group]] | None = None
    last: bool = False


@dataclass(frozen=True, slots=True)
class DeferredRows:
    """Project a keyed window once the enclosing layout assigns its height."""

    project: Callable[[int], "Scroll"]


@dataclass(frozen=True, slots=True)
class Scroll:
    child: "Tree | History | DeferredRows"
    height: int
    offset: int | None
    follow: bool
    style: Style = field(default_factory=Style)
    window: Window | None = None
    position: Position | None = None
    depth: int | None = None
    pane: PaneKey | None = None
    manual: bool = False
    lazy: Lazy | None = None


type Element = Text | Stretch | Spacer | Group | Scroll


@dataclass(frozen=True, slots=True)
class Tree:
    root: Element
    selected: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True)
class Box:
    plan: Plan
    lines: tuple[Line, ...] = ()
    children: tuple["Box", ...] = ()
    style: Style = field(default_factory=Style)
    target: tuple[str, ...] | None = None
    outline: Outline | None = None
    caret_row: int | None = None
    first_child: int = 0
    editor: tuple[Editor, int | None] | None = None
    position: Position | None = None
    clip: ClipInfo | None = None


def shift(box: Box, delta: int) -> Pan | None:
    """Move in physical lines. An omitted neighbor is still scrollable."""
    info = box.clip
    assert info is not None
    child = box.children[0]
    top = -box.plan.slots[0].y
    limit = max(0, child.plan.size.height - box.plan.size.height)
    target = top + delta
    if not info.before:
        target = max(0, target)
    if not info.after:
        target = min(limit, target)
    if target == top:
        return None
    if info.ordinal and child.children:
        row = 0
        for i, slot in enumerate(child.plan.slots):
            if slot.y > target:
                break
            row = i
        return Pan(info.key, target - child.plan.slots[row].y, index=child.first_child + row)
    anchor = None
    if info.windowed and info.depth is not None:
        # Keep the nearest measured row, even for a step beyond this slice.
        for slot, row in zip(child.plan.slots, child.children, strict=True):
            if row.target is not None:
                anchor = Position(row.target, info.depth, slot.y - target)
                if slot.y + row.plan.size.height > target:
                    break
    return Pan(info.key, target, anchor)


def _visible_position(box: Box, depth: int, top: int, height: int) -> Position | None:
    """Remember an actually visible target after clipping, including at either edge."""
    if top >= height or top + box.plan.size.height <= 0:
        return None
    if box.target is not None and box.target[0]:
        return Position(box.target, depth, top)
    for slot, child in zip(box.plan.slots, box.children, strict=True):
        found = _visible_position(child, depth, top + slot.y, height)
        if found is not None:
            return found
    return None


def _leaf(box: Box, selected: tuple[int, ...]) -> tuple[int, Box]:
    y = 0
    for index in selected:
        index -= box.first_child
        y += box.plan.slots[index].y
        box = box.children[index]
    return y, box


def _locate(box: Box, path: tuple[str, ...]) -> int | None:
    if box.target == path:
        return 0
    for slot, child in zip(box.plan.slots, box.children, strict=True):
        y = _locate(child, path)
        if y is not None:
            return slot.y + y
    return None


def _start(box: Box, height: int, selected: tuple[int, ...] | None, offset: int) -> int:
    if selected is None:
        return offset
    y, leaf = _leaf(box, selected)
    if leaf.caret_row is not None:
        y += leaf.caret_row
    bottom = y + (1 if leaf.caret_row is not None else leaf.plan.size.height)
    return min(y, max(offset, bottom - height))


def viewport(box: Box, height: int, selected: tuple[int, ...] | None, offset: int = 0, *, reserve: bool = False) -> Box:
    """Clip a measured subtree. Inner viewports already expose their translated slots."""
    width = box.plan.size.width
    start = _start(box, height, selected, offset)
    start = max(0, min(start, box.plan.size.height - height))
    extent = height if reserve else min(height, box.plan.size.height)
    return Box(Plan(Size(width, extent), (Slot(0, -start, Proposal(width)),)), children=(box,))


def _covers(box: Box, selected: tuple[int, ...] | None, first: int, width: int | None, height: int) -> bool:
    """Prove omitted rows cannot affect width or the focused viewport."""
    if box.plan.size.width != width or box.plan.size.height < height:
        return False
    if first == 0:
        return True
    # The last candidate must push all omitted predecessors above the clip.
    # Check the actual bottom: custom layouts can underfill their assigned slot.
    assert selected == (len(box.children) - 1,)
    last = box.children[-1]
    return last.caret_row is None and box.plan.slots[-1].y + last.plan.size.height >= height


def _plain_width(node: Element) -> int | None:
    """Exact natural width for text, unconstrained frames, horizontal stacks and grids.

    In a vertical stack each row gets its own natural height. For these
    elements that offer preserves the width; custom policies need both passes.
    """
    if isinstance(node, Text):
        return max(map(columns, wrap(node.spans, Proposal(), isolated=node.editor is not None)), default=0)
    if isinstance(node, Group):
        layout = node.layout
        if (
            type(layout) is FrameLayout
            and len(node.children) == 1
            and all(b.fixed is None and b.maximum is None and not b.minimum for b in (layout.x, layout.y))
        ):
            return _plain_width(node.children[0])
        if type(layout) is Stack and layout.axis == "x":
            total = layout.gap * max(0, len(node.children) - 1)
            for child in node.children:
                width = _plain_width(child)
                if width is None:
                    return None
                total += width
            return total
        if type(layout) is Tracks:
            widest = 0
            for child in node.children:
                width = _plain_width(child)
                if width is None:
                    return None
                widest = max(widest, width)
            return natural_tracks(layout, len(node.children), widest)[1]
    return None


def _batch_width(group: Group) -> int:
    """An unbounded gapless vertical stack assigns rows independently."""
    widest = 0
    for row in group.children:
        width = _plain_width(row)
        if width is None:
            return solve(group, Proposal()).plan.size.width
        widest = max(widest, width)
    return widest


type Reuse = Callable[[Group, Proposal, Callable[[Group, Proposal], Box]], Box]


def repan(node: Element, box: Box, key: PaneKey, reuse: Reuse) -> Box | None:
    """Refit one passive lazy pane in an otherwise unchanged flat layout."""
    if isinstance(node, Scroll):
        info = box.clip
        if (
            node.pane != key
            or node.lazy is None
            or node.lazy.keyed
            or info is None
            or info.key != key
            or not info.ordinal
            or not (info.before or info.after)
        ):
            return None
        # A partial lazy slice proves it filled the offered width. The pane
        # reserves its height, and its natural width is independent of offset.
        # Thus the parent receives the same size even for discarded probes.
        size = box.plan.size
        updated = solve(node, Proposal(size.width, size.height), reuse=reuse)
        return updated if updated.plan.size == size else None
    if isinstance(node, Group) and len(node.children) == len(box.children):
        for i, (child, prior) in enumerate(zip(node.children, box.children, strict=True)):
            updated = repan(child, prior, key, reuse)
            if updated is not None:
                return replace(box, children=(*box.children[:i], updated, *box.children[i + 1 :]))
    return None


def document(node: Element, width: int | None, height: int, offset: int | None = 0) -> Box | None:
    """Window a natural-height text or gapless stack without changing its full extent."""
    if not width or not height:
        return None
    if isinstance(node, Text):
        if len(node.spans) <= height and not any("\n" in s.text or len(s.text) > width * height for s in node.spans):
            return None
        children = (node,)
        style = Style()
    elif (
        isinstance(node, Group)
        and type(node.layout) is Stack
        and node.layout.axis == "y"
        and not node.layout.gap
        and node.layout.alignment is Alignment.top_leading
        and node.target is None
        and node.outline is None
    ):
        # Avoid a width pass for short stacks of single-line labels.
        if len(node.children) <= height and not any(
            isinstance(c, Text) and any("\n" in s.text for s in c.spans) for c in node.children
        ):
            return None
        children = node.children
        style = node.style
    else:
        return None

    fragments: dict[str, bytes] = {}
    blocks: list[tuple[Text | Stretch, str, int, int]] = []
    widest = total = 0
    for child in children:
        if isinstance(child, Text) and child.target is None and child.editor is None and child.caret is None:
            text = "".join(span.text for span in child.spans)
            w, h = text_extent(text, width, fragments)
        elif isinstance(child, Stretch):
            text, w, h = "", width, 1
        else:
            return None
        blocks.append((child, text, w, h))
        widest = max(widest, w)
        total += h
    if total <= height:
        return None

    top = total - height if offset is None else max(0, min(offset, total - height))
    bottom = top + height
    slots: list[Slot] = []
    boxes: list[Box] = []
    y = 0
    for child, text, w, h in blocks:
        if y >= bottom:
            break
        if y + h > top:
            start = max(y, top)
            visible = min(y + h, bottom) - start
            if isinstance(child, Stretch):
                runs, skip = child.content(width), 0
            else:
                skip, runs = text_window(child.spans, text, width, start - y, visible, fragments)
            rows = wrap(runs, Proposal(width, skip + visible))[skip:]
            slots.append(Slot(0, start, Proposal(width, visible)))
            boxes.append(Box(Plan(Size(w, visible), ()), rows, style=child.style))
        y += h
    return Box(Plan(Size(widest, total), tuple(slots)), children=tuple(boxes), style=style)


def needs_refit(root: Element, box: Box, height: int) -> bool:
    """Refit root scrolls before clipping so their visible height is the actual limit."""
    natural = box.plan.size.height
    return natural < height or (natural > height and isinstance(root, Scroll))


def _simple_row(node: Element) -> bool:
    """Does offering the natural height leave this entire row unchanged?"""
    while isinstance(node, Group):
        layout = node.layout
        if (
            type(layout) is not FrameLayout
            or len(node.children) != 1
            or type(layout.x) is not Bounds
            or type(layout.y) is not Bounds
            or layout.y.minimum
            or layout.y.grow
        ):
            return False
        node = node.children[0]
    return isinstance(node, Text) and node.editor is None and node.caret is None


def solve(root: Element, proposal: Proposal, *, reuse: Reuse | None = None, fit_height: int | None = None) -> Box:
    """Share exact proposals across natural and fitted passes; optionally reuse eligible rows from the previous frame."""
    # Recursive helpers form cycles. Keep the root out of their closures so
    # its projection and row builders are released when the solve returns.
    root_key = id(root)
    nodes: dict[int, Element] = {}

    def visit(node: Element, p: Proposal) -> Box:
        nodes[id(node)] = node
        return build(id(node), p)

    def proxy(node: Element, *, probe: bool = False) -> Child:
        def measure(p: Proposal) -> Size:
            if probe and p.width is None:
                nodes[id(node)] = node
                return intrinsic(id(node), p.height)
            return visit(node, p).plan.size

        if isinstance(node, Group) and isinstance(node.layout, FrameLayout):
            return Child(measure, grow_x=node.layout.x.grow, grow_y=node.layout.y.grow)
        return Child(measure, node.weight if isinstance(node, Spacer) else 0)

    widths: dict[int, int] = {}

    @cache
    def projected(key: int, height: int) -> int:
        node = nodes[key]
        assert isinstance(node, Scroll) and isinstance(node.child, DeferredRows)
        # Even a zero-height probe can contribute width to its parent.
        actual = replace(node.child.project(max(1, height)), style=node.style)
        nodes[id(actual)] = actual
        return id(actual)

    @cache
    def intrinsic(key: int, height: int | None) -> Size:
        """Measure an ideal width without building boxes for discarded slots."""
        node = nodes[key]
        if isinstance(node, Scroll):
            # Every scroll reserves its own height and offers the content
            # unbounded height. Neither the outer height nor offset changes width.
            if isinstance(node.child, DeferredRows):
                return intrinsic(projected(key, cap(node.height, height)), height)
            if isinstance(node.child, History):
                return Size(node.child.natural.width, cap(node.height, height))
            if node.lazy is not None:
                return build(key, Proposal(None, height)).plan.size
            if node.window is None:
                root = node.child.root
                nodes[id(root)] = root
                return Size(intrinsic(id(root), None).width, cap(node.height, height))
            batches = node.window.batches
            if batches is not None:
                if key not in widths:
                    widths[key] = max((_batch_width(batch) for batch in batches()), default=0)
                return Size(widths[key], cap(node.height, height))

        p = Proposal(None, height)
        if isinstance(node, Group) and (
            type(node.layout) is Stack or (type(node.layout) is FrameLayout and len(node.children) == 1)
        ):
            # These policies measure every final proposal. Delegate allocation
            # (including shrinkage and frame bounds) to the policy itself.
            return node.layout(p, tuple(proxy(child, probe=True) for child in node.children)).size
        # Opaque layouts still validate and place every slot. Use the same
        # solve so repeated probes share boxes and complete projections.
        return build(key, p).plan.size

    @cache
    def complete(key: int) -> Tree:
        node = nodes[key]
        assert isinstance(node, Scroll) and node.window is not None
        return node.window.full()

    @cache
    def lazy_group(key: int, start: int, end: int) -> Group:
        # The group identity lets visit reuse its box under an equal width.
        node = nodes[key]
        assert isinstance(node, Scroll) and node.lazy is not None
        return node.lazy.rows(start, end)

    def lazy_scroll(key: int, node: Scroll, p: Proposal, lazy: Lazy) -> Box:
        """Measure enough passive rows to prove both edges and the final width."""
        height = cap(node.height, p.height)
        index = min(lazy.index, max(0, lazy.count - 1))
        distance = node.offset or 0
        if node.offset is None:
            first = max(0, lazy.count - height)
            stop = lazy.count
        else:
            first = max(0, index + min(0, distance))
            stop = min(lazy.count, index + max(0, distance) + max(height, 1))
            if stop == lazy.count:
                first = min(first, max(0, stop - height))
        # A surrounding viewport may need the absolute position of an
        # off-screen target even when this pane does not reveal focus.
        if p.width is None or (key != root_key and lazy.selected is not None and not first <= lazy.selected < stop):
            first, stop = 0, lazy.count

        def measure(start: int, end: int) -> tuple[Box, int]:
            body = visit(lazy_group(key, start, end), Proposal(p.width))
            if node.offset is None:
                return body, body.plan.size.height
            origin = body.plan.slots[index - start].y if start <= index < end else 0
            return body, origin + distance

        child, top = measure(first, stop)
        # A row may be empty or narrower than its proposal. Never infer a
        # hidden extent or width when the visible slice cannot establish it.
        if (first or stop < lazy.count) and (
            child.plan.size.width != p.width
            or (first and (top < 0 or child.plan.size.height < height))
            or (stop < lazy.count and max(0, top) + height > child.plan.size.height)
        ):
            first, stop = 0, lazy.count
            child, top = measure(first, stop)
        clipped = viewport(replace(child, first_child=first), height, None, top, reserve=True)
        info = (
            ClipInfo(node.pane, None, first > 0, stop < lazy.count, ordinal=not lazy.keyed)
            if node.pane is not None
            else None
        )
        return replace(clipped, style=node.style, clip=info)

    def log_scroll(node: Scroll, p: Proposal, history: History) -> Box:
        height = cap(node.height, p.height)
        size = history.measure(p.width)
        limit = max(0, size.height - height)
        top = limit if node.offset is None else min(limit, node.offset)
        offer = Proposal(p.width)
        slots: list[Slot] = []
        boxes: list[Box] = []
        for y, entry in history.visible(p.width, size, top, height):
            slots.append(Slot(0, y, offer))
            boxes.append(visit(Text(RichText(entry).spans), offer))
        # Keep the full extent for wheel, page and relative scroll requests.
        body = Box(Plan(size, tuple(slots)), children=tuple(boxes))
        clipped = viewport(body, height, None, top, reserve=True)
        info = ClipInfo(node.pane, None) if node.pane is not None else None
        return replace(clipped, style=node.style, clip=info)

    def scroll(key: int, node: Scroll, p: Proposal) -> Box:
        if isinstance(node.child, DeferredRows):
            return build(projected(key, cap(node.height, p.height)), p)
        if isinstance(node.child, History):
            return log_scroll(node, p, node.child)
        if node.lazy is not None:
            return lazy_scroll(key, node, p, node.lazy)
        height = cap(node.height, p.height)
        offer = Proposal(p.width)
        tree = node.child
        window = node.window
        if window is not None and p.width is None:
            # A parent can probe intrinsic width even on a finite terminal.
            tree = complete(key)
        child = None
        if window is None and tree.selected is None and node.position is None:
            child = document(tree.root, p.width, height, node.offset)
        if child is None:
            child = visit(tree.root, offer)

        def origin(box: Box) -> int:
            if node.position is not None:
                y = _locate(box, node.position.path)
                if y is not None:
                    return y - node.position.row
            return box.plan.size.height if node.offset is None else node.offset

        if window is not None and tree is node.child:
            if node.manual and node.position is None:
                covered = (
                    child.plan.size.width == p.width
                    and child.plan.size.height >= height
                    and ((window.last and node.offset is None) or (window.first == 0 and node.offset == 0))
                )
            elif node.position is None:
                covered = _covers(child, tree.selected, window.first, p.width, height)
            else:
                # Both omitted ends must lie outside the unclamped clip.
                start = _start(child, height, None if node.manual else tree.selected, origin(child))
                covered = (
                    child.plan.size.width == p.width
                    and (window.first == 0 or start >= 0)
                    and (
                        window.first == 0
                        or node.offset is None
                        or _locate(child, node.position.path) is not None
                        or _covers(child, tree.selected, window.first, p.width, height)
                    )
                    and (window.last or max(0, start) + height <= child.plan.size.height)
                    and (window.first == 0 or child.plan.size.height >= height)
                )
            if covered:
                child = replace(child, first_child=window.first)
            else:
                tree = complete(key)
                child = visit(tree.root, offer)
        selected = tree.selected if node.follow else None
        if selected is not None and child.first_child:
            selected = (selected[0] + child.first_child,)
        clipped = viewport(child, height, selected, origin(child), reserve=True)
        position = None
        if selected is not None and node.depth is not None:
            y, leaf = _leaf(child, selected)
            if leaf.target is not None:
                position = Position(leaf.target, node.depth, y + clipped.plan.slots[0].y)
        info = None
        if node.pane is not None:
            sliced = window is not None and tree is node.child
            info = ClipInfo(
                node.pane,
                node.depth,
                bool(sliced and window and window.first),
                bool(sliced and window and not window.last),
                window is not None,
            )
        if node.manual and node.depth is not None:
            position = _visible_position(child, node.depth, clipped.plan.slots[0].y, height)
        return Box(clipped.plan, children=clipped.children, style=node.style, position=position, clip=info)

    @cache
    def build(key: int, p: Proposal) -> Box:
        node = nodes[key]
        if isinstance(node, Text):
            rows = wrap(node.spans, p, isolated=node.editor is not None)
            width = max(map(columns, rows), default=0)
            caret_row = None
            if node.caret is not None and rows:
                prefix = (
                    node.editor.parts(through_marker=True)
                    if node.editor
                    else (Span(node.spans[0].text[: node.caret + 1]),)
                )
                caret_row = len(wrap(prefix, p, isolated=node.editor is not None)) - 1
            return Box(
                Plan(Size(width, len(rows)), ()),
                rows,
                style=node.style,
                target=node.target,
                caret_row=caret_row,
                editor=(node.editor, p.width) if node.editor else None,
            )
        if isinstance(node, Stretch):
            width = node.natural if p.width is None else p.width
            rows = wrap(node.content(width), Proposal(width, cap(1, p.height)))
            return Box(Plan(Size(width, len(rows)), ()), rows, style=node.style)
        if isinstance(node, Scroll):
            return scroll(key, node, p)
        if isinstance(node, Spacer):
            return Box(Plan(Size(0, 0), ()))
        if reuse is not None and (node.target is not None or node.ordinal is not None):
            return reuse(node, p, group)
        return group(node, p)

    def group(node: Group, p: Proposal) -> Box:
        # A gapless list of simple framed labels cannot redistribute height
        # in an unconstrained vertical stack. Avoid measuring every row again
        # with its own natural height as the limit.
        if (
            type(node.layout) is Stack
            and node.layout.axis == "y"
            and not node.layout.gap
            and node.layout.alignment is Alignment.top_leading
            and p.height is None
            and p.width is not None
            and node.children
            and all(
                isinstance(c, Group) and (c.target is not None or c.ordinal is not None) and _simple_row(c)
                for c in node.children
            )
        ):
            boxes = tuple(visit(c, p) for c in node.children)
            slots: list[Slot] = []
            y = width = 0
            for box in boxes:
                slots.append(Slot(0, y, p))
                y += box.plan.size.height
                width = max(width, box.plan.size.width)
            return Box(
                Plan(Size(width, y), tuple(slots)),
                children=boxes,
                style=node.style,
                outline=node.outline,
                target=node.target,
            )
        horizontal = type(node.layout) is Stack and node.layout.axis == "x" and p.width is not None
        plan = node.layout(p, tuple(proxy(child, probe=horizontal) for child in node.children))
        if len(plan.slots) != len(node.children):
            raise ValueError("one slot per child required")
        if cap(plan.size.width, p.width) != plan.size.width or cap(plan.size.height, p.height) != plan.size.height:
            raise ValueError("layout exceeded proposal")
        boxes = tuple(visit(c, slot.proposal) for c, slot in zip(node.children, plan.slots, strict=True))
        return Box(plan, children=boxes, style=node.style, outline=node.outline, target=node.target)

    try:
        # A root viewport reserves a known height. Skip an unbounded first
        # pass when the terminal will immediately refit it to fewer rows.
        if fit_height is not None and proposal.height is None:
            if isinstance(root, Scroll):
                return visit(root, Proposal(proposal.width, fit_height))
            visible = document(root, proposal.width, fit_height)
            if visible is not None:
                return visible
        box = visit(root, proposal)
        if fit_height is not None and needs_refit(root, box, fit_height):
            return visit(root, Proposal(proposal.width, fit_height))
        return box
    finally:
        intrinsic.cache_clear()
        lazy_group.cache_clear()
        projected.cache_clear()
        complete.cache_clear()
        build.cache_clear()
        widths.clear()
        nodes.clear()
        reuse = None  # Release frame data even while the recursive closures await GC.
