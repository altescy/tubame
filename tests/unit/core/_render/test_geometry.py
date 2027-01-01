from tubame.core import Span
from tubame.core._render.geometry import Group, Lazy, Scroll, Spacer, Text, Tree, Window, solve
from tubame.core.layout import Child, Plan, Proposal, Size, Slot, Stack


def test_lazy_slice_reuses_measurement_only_for_matching_width_in_one_solve() -> None:
    built: list[tuple[int, int]] = []
    widths: list[int | None] = []

    def counted(p: Proposal, children: tuple[Child, ...]) -> Plan:
        widths.append(p.width)
        return Stack("y")(p, children)

    def rows(start: int, end: int) -> Group:
        built.append((start, end))
        return Group(counted, (Text((Span("abcd"),)),))

    def probe(p: Proposal, children: tuple[Child, ...]) -> Plan:
        assert children[0].measure(Proposal(2, 2)) == Size(2, 2)
        assert children[0].measure(Proposal(2, 4)) == Size(2, 4)
        return Plan(Size(4, 3), (Slot(0, 0, Proposal(4, 3)),))

    pane = Scroll(Tree(Group(Stack("y"), ())), 10, 0, False, lazy=Lazy(1, rows))
    root = Group(probe, (pane,))
    for _ in range(2):
        result = solve(root, Proposal(4, 3))
        assert result.children[0].children[0].plan.size == Size(4, 1)
    assert built == [(0, 1)] * 2
    assert widths == [2, 4] * 2


def test_lazy_root_releases_row_builder_without_waiting_for_cyclic_gc() -> None:
    from weakref import ref

    def rows(start: int, end: int) -> Group:
        return Group(Stack("y"), tuple(Text((Span(str(i)),)) for i in range(start, end)))

    builder = ref(rows)
    pane = Scroll(Tree(Group(Stack("y"), ())), 3, 0, False, lazy=Lazy(100, rows))
    box = solve(pane, Proposal(1, 3))
    del pane, rows
    assert builder() is None
    assert box.plan.size == Size(1, 3)


def test_cache_is_local_and_proposal_sensitive() -> None:
    calls: list[Proposal] = []

    def counted(p: Proposal, children: tuple[Child, ...]) -> Plan:
        calls.append(p)
        return Plan(children[0].measure(p), (Slot(0, 0, p),))

    def repeated(p: Proposal, children: tuple[Child, ...]) -> Plan:
        children[0].measure(Proposal(1))
        children[0].measure(p)
        return Plan(children[0].measure(p), (Slot(0, 0, p),))

    tree = Group(repeated, (Group(counted, (Text((Span("ab"),)),)),))
    for _ in range(2):
        assert solve(tree, Proposal(2)).plan.size == Size(2, 1)
    assert calls == [Proposal(1), Proposal(2)] * 2


def test_full_measurement_when_slice_cannot_determine_extent() -> None:
    def line(value: str) -> Text:
        return Text((Span(value),))

    def check(values: tuple[str, ...], width: int, expected: int) -> None:
        stack = Stack("y")
        rows = tuple(map(line, values))
        full = Tree(Group(stack, rows), (2,))
        last = Tree(Group(stack, rows[1:]), (1,))
        root = Scroll(last, 2, 0, True, window=Window(1, lambda: full))
        box = solve(root, Proposal(width))
        assert box.children[0].first_child == expected
        assert box.plan.size.width == width
        assert solve(root, Proposal()).children[0].first_child == 0

    check(("long", "ab", "c"), 4, 0)
    check(("long", "abcd", "c"), 4, 1)


def test_empty_predecessor_requires_more_rows() -> None:
    rows = (Text((Span("a"),)), Spacer(), Text((Span("b"),)))
    stack = Stack("y")
    all_rows = Tree(Group(stack, rows), (2,))
    last = Tree(Group(stack, rows[1:]), (1,))
    box = solve(Scroll(last, 2, 0, True, window=Window(1, lambda: all_rows)), Proposal(1))
    assert box.children[0].first_child == 0
    assert len(box.children[0].children) == 3


def test_focused_row_that_shrinks_under_its_final_offer() -> None:
    def shrink(p: Proposal, children: tuple[Child, ...]) -> Plan:
        return Plan(Size(1, 4 if p.height is None else 0), ())

    rows = (Text((Span("a"),)), Text((Span("b"),)), Group(shrink, ()))
    stack = Stack("y")
    full = Tree(Group(stack, rows), (2,))
    last = Tree(Group(stack, rows[1:]), (1,))
    box = solve(Scroll(last, 2, 0, True, window=Window(1, lambda: full)), Proposal(1))
    assert box.children[0].first_child == 0
    assert box.plan.slots[0].y == 0


def test_repeated_intrinsic_offers_share_opaque_child_measurements() -> None:
    offers: list[Proposal] = []

    def hidden(p: Proposal, children: tuple[Child, ...]) -> Plan:
        offers.append(p)
        width = 7 if p.height is None else 13
        return Plan(Size(width if p.width is None else min(p.width, width), 1), ())

    child = Group(Stack("y"), (Group(hidden, ()),))
    root = Group(Stack("x"), (Scroll(Tree(child), 3, 0, True), Text((Span("|"),))))
    box = solve(root, Proposal(40), fit_height=8)
    assert box.plan.slots[1].x == 13
    assert offers.count(Proposal()) == offers.count(Proposal(None, 1)) == 1


def test_natural_framed_rows_match_ordinary_stack_allocation() -> None:
    from tubame.core import Alignment, Theme
    from tubame.core._render.paint import plain, raster
    from tubame.core.layout import expand, frame

    stack = Stack("y")

    def generic(p: Proposal, children: tuple[Child, ...]) -> Plan:
        return stack(p, children)

    rows = tuple(
        Group(
            expand(),
            (
                Group(
                    frame(height=height, max_width=7, alignment=Alignment.bottom_trailing),
                    (Text((Span("日a\nbcdef"),)),),
                ),
            ),
            target=(str(height),),
        )
        for height in (0, 1, 2, 5, None)
    )
    for width in (0, 1, 2, 4, 10):
        natural = Tree(Group(stack, rows))
        reference = Tree(Group(generic, rows))
        a = solve(natural.root, Proposal(width))
        b = solve(reference.root, Proposal(width))
        assert a.plan.size == b.plan.size
        assert [s.y for s in a.plan.slots] == [s.y for s in b.plan.slots]
        assert plain(raster(natural, a, a.plan.size, Theme(), fill=False)) == plain(
            raster(reference, b, b.plan.size, Theme(), fill=False)
        )
