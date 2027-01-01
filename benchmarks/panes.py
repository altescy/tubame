"""Interactive panes with overlapping height probes and chained bindings."""

from tubame.core import (
    App,
    Child,
    Done,
    Group,
    MouseButton,
    Plan,
    PressableRows,
    Proposal,
    ScrollView,
    Size,
    Slot,
    Text,
    View,
    none,
)


def _split(p: Proposal, children: tuple[Child, ...], /) -> Plan:
    width = p.width if p.width is not None else 120
    height = p.height if p.height is not None else 2
    left = width // 2
    slots = (Slot(0, 0, Proposal(left, height)), Slot(left, 0, Proposal(width - left, height)))
    for child, slot in zip(children, slots, strict=True):
        child.measure(Proposal(slot.proposal.width, min(2, height)))
    return Plan(Size(width, height), slots)


def marker(offset: int) -> str:
    # Change every marker cell so an ANSI diff always emits the whole token.
    return chr(65 + offset % 26) * 6


def label(pane: str, index: int, offset: int) -> str:
    if pane == "files":
        return f"file {index:06}"
    return f"{marker(offset) if index == 0 else 'line'} {offset + index:06}"


def panes(items: int, offset: int) -> View[int]:
    def pane(name: str) -> View[int]:
        rows = PressableRows(
            range(items),
            key=str,
            content=lambda i, _: Text(label(name, i, offset)).expand().frame(height=1),
            on_press=lambda _: 1,
        )
        return ScrollView(rows, height=512, follow_focus=False).bind(MouseButton.WHEEL_DOWN, 3).scope(name)

    view = Group(_split, pane("files"), pane("preview"))
    for key in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMN":
        view = view.bind(key, 0 if key == "q" else 1, priority=True)
    return view


def application(items: int) -> App[int, int]:
    return App[int, int](
        initial=0,
        view=lambda offset: panes(items, offset),
        update=lambda offset, step: (offset + step, none()) if step else Done(offset),
    )
