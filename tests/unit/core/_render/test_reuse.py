from tubame.core import Group, Pressable, Text
from tubame.core.layout import Stack

"""Bounds and invalidation rules for the private session cache."""

from tubame.core import Alignment, Child, FlexibleText, Plan, Proposal, Size, Slot, Span, Style
from tubame.core._render import geometry as geo
from tubame.core._render.reuse import MAX_ENTRIES, MAX_UNITS, Measurements
from tubame.core._view.core import project
from tubame.core.layout._bounds import Bounds, FrameLayout


def test_same_path_needs_equal_content_and_exact_proposal() -> None:
    default = Proposal(12)

    def draw(pass_: Measurements, span: Span, p: Proposal = default, focus: bool = False) -> geo.Box:
        view = Pressable("id", Text(span), on_press=1)
        tree = project(view, ("id",) if focus else None)
        return geo.solve(tree.root, p, reuse=pass_.measure)

    original = Span("hello", link="https://example.org/a")
    first = Measurements({})
    old = draw(first, original)
    assert draw(Measurements(first.current), original) is old
    for p in (Proposal(11), Proposal(12, 1)):
        assert draw(Measurements(first.current), original, p) is not old
    assert draw(Measurements(first.current), original, focus=True) is not old
    for span in (
        Span("hey"),
        Span("hello", Style(bold=True), original.link),
        Span("hello", link="https://example.org/b"),
    ):
        assert draw(Measurements(first.current), span) is not old


def test_opaque_callbacks_bypass_equality() -> None:
    class Opaque:
        def __eq__(self, other: object) -> bool:
            raise AssertionError("must never compare user layout policies")

        def __call__(self, p: Proposal, children: tuple[Child, ...]) -> Plan:
            return Plan(Size(0, 0), (Slot(0, 0, Proposal(0, 0)),))

    passes = Measurements({})
    for _ in range(2):
        for body in (
            Group(Opaque(), Text("unused")),
            FlexibleText(lambda n: (Span(str(n)),), natural_width=2),
            Text("callback").padding(),
        ):
            root = project(Pressable("p", body, on_press=0), None).root
            geo.solve(root, Proposal(20), reuse=passes.measure)
        assert not passes.current


def test_cache_bounds_and_large_text_bypass() -> None:
    measurements = Measurements({})

    def draw(name: str, value: str) -> None:
        root = project(Pressable(name, Text(value), on_press=0), None).root
        geo.solve(root, Proposal(4, 1), reuse=measurements.measure)

    draw("huge", "x" * MAX_UNITS)
    assert not measurements.current
    for i in range(MAX_ENTRIES + 10):
        draw(str(i), "test")
    assert len(measurements.current) == MAX_ENTRIES
    assert 0 <= measurements.remaining < MAX_UNITS


def test_reject_text_subclasses_before_equality() -> None:
    class Misleading(str):
        def __eq__(self, other: object) -> bool:
            return True

    passes = Measurements({})
    root = project(Pressable("p", Text(Misleading("unsafe")), on_press=0), None).root
    geo.solve(root, Proposal(8), reuse=passes.measure)
    assert not passes.current


def test_passive_group_budget_counts_nested_misses_and_bounds_indexing() -> None:

    passes = Measurements({})
    panel = Group(Stack("x"), Text("x" * (MAX_UNITS // 2)), Text("y"))
    tree = project(Group(Stack("y"), panel, Text("z")), None)
    geo.solve(tree.root, Proposal(20, 2), reuse=passes.bind(tree.root))
    assert passes.current
    assert 0 <= passes.remaining < MAX_UNITS // 2
    assert all(node is not tree.root for node, _ in passes.current.values())

    many = project(Group(Stack("y"), *(Text(str(i)).expand() for i in range(MAX_ENTRIES + 1))), None)
    bounded = Measurements({})
    geo.solve(many.root, Proposal(20), reuse=bounded.bind(many.root))
    assert len(bounded.slots) <= MAX_ENTRIES
    assert len(bounded.current) <= MAX_ENTRIES


def test_subclassed_frame_bounds_are_opaque() -> None:
    class Offset(Bounds):
        def offer(self, limit: int | None) -> int | None:
            return 1

    custom = FrameLayout(Offset(), Bounds(), Alignment.top_leading)
    root = project(Pressable("q", Group(custom, Text("a")), on_press=1), None).root
    measurements = Measurements({})
    geo.solve(root, Proposal(8), reuse=measurements.measure)
    assert not measurements.current
