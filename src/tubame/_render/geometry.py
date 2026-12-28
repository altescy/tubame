"""Measure the element tree. Presentation follows the chosen boxes, never the cache key alone."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from functools import cache

from ..layout import Child, FrameLayout, Layout, Plan, Proposal, Size, Slot, Stack, Tracks, cap
from ..layout.composition import natural_tracks
from ..style import Border, Span, Style
from .cells import Line, columns, wrap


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


@dataclass(frozen=True, slots=True)
class Window:
    """A projected slice plus the complete stack for intrinsic probes and underfill."""

    first: int
    full: Callable[[], "Tree"]
    batches: Callable[[], Iterator[Group]] | None = None


@dataclass(frozen=True, slots=True)
class Scroll:
    child: "Tree"
    height: int
    offset: int | None
    follow: bool
    style: Style = field(default_factory=Style)
    window: Window | None = None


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


def viewport(box: Box, height: int, selected: tuple[int, ...] | None, offset: int = 0, *, reserve: bool = False) -> Box:
    """Clip a measured subtree. Inner viewports already expose their translated slots."""
    width = box.plan.size.width
    start = offset
    if selected is not None:
        y, leaf = 0, box
        for index in selected:
            index -= leaf.first_child
            y += leaf.plan.slots[index].y
            leaf = leaf.children[index]
        if leaf.caret_row is not None:
            y += leaf.caret_row
        bottom = y + (1 if leaf.caret_row is not None else leaf.plan.size.height)
        start = min(y, max(offset, bottom - height))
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
        return max(map(columns, wrap(node.spans, Proposal())), default=0)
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


def needs_refit(root: Element, box: Box, height: int) -> bool:
    """Use spare height, or refit a tail follower before clipping its last rows."""
    natural = box.plan.size.height
    return natural < height or (natural > height and isinstance(root, Scroll) and root.offset is None)


def solve(root: Element, proposal: Proposal, *, reuse: Reuse | None = None, fit_height: int | None = None) -> Box:
    """Share exact proposals across natural and fitted passes; optionally reuse eligible rows from the previous frame."""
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
    def intrinsic(key: int, height: int | None) -> Size:
        """Measure an ideal width without building boxes for discarded slots."""
        node = nodes[key]
        if isinstance(node, Scroll):
            # Every scroll reserves its own height and offers the content
            # unbounded height. Neither the outer height nor offset changes width.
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

    def scroll(key: int, node: Scroll, p: Proposal) -> Box:
        height = cap(node.height, p.height)
        offer = Proposal(p.width)
        tree = node.child
        window = node.window
        if window is not None and p.width is None:
            # A parent can probe intrinsic width even on a finite terminal.
            tree = complete(key)
        child = visit(tree.root, offer)
        if window is not None and tree is node.child:
            if _covers(child, tree.selected, window.first, p.width, height):
                child = replace(child, first_child=window.first)
            else:
                tree = complete(key)
                child = visit(tree.root, offer)
        selected = tree.selected if node.follow else None
        if selected is not None and child.first_child:
            selected = (selected[0] + child.first_child,)
        clipped = viewport(
            child, height, selected, child.plan.size.height if node.offset is None else node.offset, reserve=True
        )
        return Box(clipped.plan, children=clipped.children, style=node.style)

    @cache
    def build(key: int, p: Proposal) -> Box:
        node = nodes[key]
        if isinstance(node, Text):
            rows = wrap(node.spans, p)
            width = max(map(columns, rows), default=0)
            caret_row = None
            if node.caret is not None and rows:
                prefix = node.spans[0].text[: node.caret + 1]
                caret_row = len(wrap((Span(prefix),), p)) - 1
            return Box(
                Plan(Size(width, len(rows)), ()), rows, style=node.style, target=node.target, caret_row=caret_row
            )
        if isinstance(node, Stretch):
            width = node.natural if p.width is None else p.width
            rows = wrap(node.content(width), Proposal(width, cap(1, p.height)))
            return Box(Plan(Size(width, len(rows)), ()), rows, style=node.style)
        if isinstance(node, Scroll):
            return scroll(key, node, p)
        if isinstance(node, Spacer):
            return Box(Plan(Size(0, 0), ()))
        if reuse is not None and node.target is not None:
            return reuse(node, p, group)
        return group(node, p)

    def group(node: Group, p: Proposal) -> Box:
        horizontal = type(node.layout) is Stack and node.layout.axis == "x" and p.width is not None
        plan = node.layout(p, tuple(proxy(child, probe=horizontal) for child in node.children))
        if len(plan.slots) != len(node.children):
            raise ValueError("one slot per child required")
        if cap(plan.size.width, p.width) != plan.size.width or cap(plan.size.height, p.height) != plan.size.height:
            raise ValueError("layout exceeded proposal")
        boxes = tuple(visit(c, slot.proposal) for c, slot in zip(node.children, plan.slots, strict=True))
        return Box(plan, children=boxes, style=node.style, outline=node.outline, target=node.target)

    try:
        box = visit(root, proposal)
        if fit_height is not None and needs_refit(root, box, fit_height):
            return visit(root, Proposal(proposal.width, fit_height))
        return box
    finally:
        intrinsic.cache_clear()
        complete.cache_clear()
        build.cache_clear()
        widths.clear()
        nodes.clear()
        reuse = None  # Release frame data even while the recursive closures await GC.
