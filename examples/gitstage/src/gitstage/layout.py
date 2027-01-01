"""Responsive workspace geometry, independent of repository data and Git I/O."""

from tubame.builtin.layout import Split
from tubame.core import Child, Layout, Plan, Proposal, Size, Slot

SIDEBAR = Split("x", weights=(1, 2), minimum=26, maximum=52)


def panel_heights(height: int, active: int) -> list[int]:
    """Budget a status row and four bordered lists, favoring the active list."""
    heights = [0] * 5
    if height < 12:
        heights[active] = height
        return heights
    heights = [3 if height >= 17 else 0, 3, 3, 3, 3]
    extra = height - sum(heights)
    # Spend the first two spare rows on the current selection, then give
    # files and history more room than branches and stashes.
    order = (active, active, 1, 3, 2, 3, 1, 4)
    for i in range(extra):
        heights[order[i % len(order)]] += 1
    return heights


def workspace(active: int, preview: bool, zoom: bool) -> Layout:
    """Lay out status, four lists, preview and shortcut bar in source order."""

    def layout(p: Proposal, children: tuple[Child, ...]) -> Plan:
        width = 80 if p.width is None else p.width
        height = 1 if p.height is None else p.height
        body = max(0, height - 1)
        side, _ = SIDEBAR.sizes(width)
        if width < 66 or zoom:
            side = 0 if preview else width
        slots: list[Slot] = []
        y = 0
        heights = panel_heights(body, active)
        if zoom:
            heights = [body if index == active else 0 for index in range(5)]
        for rows in heights:
            slots.append(Slot(0, y, Proposal(side, rows)))
            y += rows
        slots.append(Slot(side, 0, Proposal(width - side, body)))
        slots.append(Slot(0, body, Proposal(width, height - body)))
        return Plan(Size(width, height), tuple(slots))

    return layout
