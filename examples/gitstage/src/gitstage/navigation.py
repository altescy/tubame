"""Panel navigation and selection after a reload."""

from dataclasses import replace

from tubame.builtin.selection import move_selection, reconcile_selection
from tubame.core import Command, batch, none, request_focus, request_scroll

from gitstage import staging
from gitstage.commands import listing_job, show
from gitstage.messages import Loaded, Msg, Result
from gitstage.model import (
    COMMITS,
    FILES,
    MAIN,
    SIDE,
    Model,
    Tab,
    items_of,
    listing,
    listing_of,
    panel_for,
    path_of,
    scope,
)
from gitstage.repository.records import Kind, Snapshot


def select_entry(m: Model, pick: tuple[Kind, str]) -> tuple[Model, Command[Msg]]:
    """Move the selection, reveal it and fetch the change it names."""
    tab = panel_for(pick[0])
    updated = replace(m, tab=tab, cursors=m.cursors.with_pick(tab, pick), diff=None, panel=SIDE, review=None, status="")
    return updated, batch(request_focus(*path_of(pick)), show(updated))


def open_files(m: Model, sha: str) -> tuple[Model, Command[Msg]]:
    """List one commit's files in the panel, then select the first."""
    updated = replace(m, opened=sha, files=None, cursors=m.cursors.with_pick(COMMITS, None), diff=None, status="")
    return updated, listing_job(updated, sha)


def close_files(m: Model) -> Result:
    """Return from one commit's files to the log it came from."""
    sha = m.opened
    if sha is None:
        return replace(m, status=""), none()
    pick = ("commit", sha)
    updated = replace(m, opened=None, files=None, cursors=m.cursors.with_pick(COMMITS, pick), diff=None, status="")
    return updated, batch(request_focus(*path_of(pick)), show(updated))


def enter(m: Model, tab: Tab) -> tuple[Model, Command[Msg]]:
    """Switch the side panel and restore that tab's remembered selection."""
    if m.tab == tab:
        return switch(m) if m.panel == MAIN else (m, none())
    items = listing_of(m, m.snapshot, tab)
    pick = m.cursors.at(tab)
    if pick is None or pick not in items:
        pick = items[0] if items else None
    updated = replace(m, tab=tab, cursors=m.cursors.with_pick(tab, pick), panel=SIDE, diff=None, review=None, status="")
    if pick is None:
        return updated, none()
    return updated, batch(request_focus(*path_of(pick)), show(updated))


def move(m: Model, delta: int) -> Result:
    """Walk the panel's rows, or scroll the change once it owns the view."""
    pick = m.pick
    if pick is None:
        return m, none()
    if m.selection is not None:
        return staging.select_lines(m, m.selection.move(delta))
    if m.panel == MAIN:
        cleared = replace(m, status="") if m.status else m
        return cleared, request_scroll(scope(*pick, m.hunk), by=delta)
    items = listing(m)
    target = move_selection(items, pick, delta)
    if target is None or target == pick:
        return m, none()
    return select_entry(m, target)


def switch(m: Model) -> tuple[Model, Command[Msg]]:
    """Tab between the panel's rows and the change beside them."""
    focus = request_focus(*path_of(m.pick)) if m.pick and m.panel == MAIN else none()
    return replace(m, panel=MAIN if m.panel == SIDE else SIDE, review=None, status=""), focus


def resolve(m: Model, fresh: Snapshot, follow: tuple[tuple[Kind, str], ...]) -> tuple[Kind, str] | None:
    """Keep an entry a mutation moved, else its list and position, else any row."""
    for candidate in follow:
        if candidate in items_of(m, fresh, candidate[0]):
            return candidate
    previous = m.pick
    if previous is not None and previous in items_of(m, fresh, previous[0]):
        return previous
    target = follow[0] if follow else previous
    if target is not None:
        items = items_of(m, fresh, target[0])
        if items:
            return reconcile_selection(items_of(m, m.snapshot, target[0]), items, target)
    items = listing_of(m, fresh, m.tab)
    return items[0] if items else None


def settle(m: Model, loaded: Loaded) -> tuple[Model, Command[Msg]]:
    """Place the selection after a reload and fetch the change it names now."""
    if loaded.status.rebase and loaded.status.conflicts:
        m = replace(m, tab=FILES, panel=SIDE, zoom=False)
    pick = resolve(m, loaded.status, loaded.follow)
    updated = replace(
        m,
        snapshot=loaded.status,
        cursors=m.cursors.with_pick(m.tab, pick),
        diff=None,
        busy=False,
        summary="",
        description="",
        name="",
        panel=SIDE if m.hunk is not None else m.panel,
        review=None,
        status=loaded.summary,
    )
    if pick is None:
        return updated, none()
    return updated, batch(request_focus(*path_of(pick)), show(updated))
