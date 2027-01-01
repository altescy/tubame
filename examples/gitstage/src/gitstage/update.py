"""Dispatch messages to the workflow that owns each transition."""

from dataclasses import replace
from typing import assert_never

from tubame.core import Done, batch, none, request_focus, request_scroll

from gitstage import actions, navigation, staging, watch
from gitstage.commands import refresh, show
from gitstage.dialogs import forms, rebase, tree
from gitstage.dialogs.merge import Resolve
from gitstage.lines import Selection
from gitstage.messages import (
    Action,
    Browse,
    Description,
    Edge,
    Failed,
    Goto,
    History,
    Jump,
    Loaded,
    Move,
    Msg,
    Name,
    Observation,
    Open,
    Opened,
    PreviewFailed,
    Result,
    Select,
    Shown,
    Summary,
)
from gitstage.model import COMMITS, FILES, MAIN, Model, Review, Search, Sheet, file_ident, path_of, scope
from gitstage.repository import records
from gitstage.repository.conflicts import Choice


def update(m: Model, msg: Msg) -> Result:
    # A pending write owns the selection until its snapshot arrives.
    if m.busy and isinstance(msg, (Goto, Move, Select)):
        return m, none()
    match msg:
        case History() | Jump():
            return rebase.update(m, msg)
        case Resolve() | Choice():
            return actions.edit_conflict(m, msg)
        case Action.POLL:
            return watch.poll(m)
        case Observation():
            m = replace(m, polling=False)
            if not watch.idle(m) or m.snapshot is not msg.previous or m.diff is not msg.preview or m.pick != msg.pick:
                return m, none()
            if msg.snapshot is None:
                return replace(m, status=msg.error), none()
            if msg.snapshot == m.snapshot and msg.diff == m.diff:
                return m, none()
            if navigation.resolve(m, msg.snapshot, ()) == m.pick:
                return replace(m, snapshot=msg.snapshot, diff=msg.diff, status=""), none()
            return navigation.settle(m, Loaded(msg.snapshot, (), "Files changed"))
        case Action.TREE:
            if m.busy or not m.snapshot.changed_count:
                return m, none()
            return replace(m, modal=tree.Browser()), none()
        case Browse(event):
            return actions.browse(m, event)
        case Action.EDIT:
            entry = staging.entry_of(m)
            if m.busy or entry is None:
                return m, none()
            return Done(replace(m, edit=entry.raw))
        case Action.ZOOM:
            return replace(m, zoom=not m.zoom, status=""), none()
        case Action.QUIT:
            return Done(m)
        case Action.FIND:
            if m.busy or (m.tab == COMMITS and m.opened and m.files is None):
                return m, none()
            return replace(m, modal=Search()), request_focus("find", "query")
        case Search():
            return replace(m, modal=msg), none()
        case Action.LINES:
            return staging.begin_lines(m)
        case Selection():
            return staging.select_lines(m, msg)
        case Action.REVIEW:
            return staging.review(m)
        case Action.NEXT_HUNK:
            return staging.review(m, 1)
        case Action.PREV_HUNK:
            return staging.review(m, -1)
        case Action.ACTIVATE:
            return actions.activate(m)
        case Action.ALL:
            if m.tab != FILES:
                return m, none()
            if m.snapshot.conflicts:
                return replace(m, status="Resolve conflicts individually first"), none()
            return staging.stage_everything(m)
        case Goto(tab):
            return navigation.enter(m, tab)
        case Action.SWITCH:
            return navigation.switch(m)
        case Action.COMMIT:
            if m.snapshot.rebase:
                return replace(m, status="Use C to continue the rebase"), none()
            if m.busy or m.tab != FILES:
                return m, none()
            if m.snapshot.conflicts:
                return replace(m, status="Resolve conflicts before committing"), none()
            if not m.snapshot.staged:
                return replace(m, status="Nothing staged to commit"), none()
            return replace(m, modal=Sheet.COMMIT, summary="", description="", status=""), request_focus(
                "commit", "summary"
            )
        case Action.NEW:
            if m.busy:
                return m, none()
            match m.tab:
                case "branches" | "commits":
                    return replace(m, modal=Sheet.BRANCH, name="", status=""), request_focus("create", "name")
                case "stash":
                    return replace(m, modal=Sheet.STASH, name="", status=""), request_focus("stash", "name")
                case _:
                    return m, none()
        case Action.CREATE:
            if m.sheet is Sheet.REWORD:
                return rebase.confirm_subject(m)
            if m.sheet is Sheet.BRANCH:
                return forms.create(m)
            if m.sheet is Sheet.STASH:
                return forms.stash(m)
            return m, none()
        case Open(sha):
            if m.busy or m.tab != COMMITS or m.opened == sha:
                return m, none()
            return navigation.open_files(m, sha)
        case Opened():
            if m.opened != msg.sha:
                return m, none()  # a newer drill or an escape replaced this listing
            updated = replace(m, files=msg.files, status="")
            if m.tab != COMMITS:
                return updated, none()
            if not msg.files:
                return updated, none()
            pick = ("file", file_ident(msg.sha, msg.files[0].path))
            updated = replace(updated, cursors=m.cursors.with_pick(COMMITS, pick), diff=None)
            return updated, batch(request_focus(*path_of(pick)), show(updated))
        case Action.DELETE:
            return actions.discard(m)
        case Action.PROCEED:
            return actions.proceed(m)
        case Action.REFUSE:
            return replace(m, confirm=None, status=""), none()
        case Action.SUBMIT:
            return forms.submit(m)
        case Action.FETCH:
            return actions.fetch(m)
        case Action.PULL:
            return actions.pull(m)
        case Action.PUSH:
            return actions.push(m)
        case Action.REFRESH:
            return refresh(m, "Reloaded")
        case Action.HELP:
            return replace(m, modal=Sheet.HELP), none()
        case Action.CLOSE:
            if isinstance(m.modal, Search):
                return replace(m, modal=None), none()
            if m.sheet is not None or m.confirm is not None:
                return (
                    replace(m, modal=None, confirm=None, summary="", description="", name="", status=""),
                    none(),
                )
            if m.selection is not None and m.hunk is not None:
                return replace(m, review=Review(m.hunk), status=""), none()
            if m.zoom:
                return replace(m, zoom=False), none()
            if m.panel == MAIN:
                return navigation.switch(m)
            if m.tab == COMMITS and m.opened is not None:
                return navigation.close_files(m)
            return replace(m, status=""), none()
        case Select():
            return navigation.select_entry(replace(m, modal=None), (msg.kind, msg.ident))
        case Move(delta):
            return navigation.move(m, delta)
        case Edge():
            if m.sheet is Sheet.HELP:
                return m, request_scroll("help", "keys", by=msg.direction)
            if m.selection is not None:
                return m, request_scroll("lines", by=msg.direction)
            pick = m.pick
            if pick is None:
                return m, none()
            cleared = replace(m, status="") if m.status else m
            return cleared, request_scroll(scope(*pick, m.hunk), by=msg.direction)
        case Summary():
            return replace(m, summary=msg.text), none()
        case Description():
            return replace(m, description=msg.text), none()
        case Name():
            return replace(m, name=msg.text), none()
        case Shown():
            if m.pick == (msg.kind, msg.ident):
                return replace(m, diff=msg.diff), none()
            return m, none()  # a newer selection already replaced this fetch
        case Loaded():
            return navigation.settle(m, msg)
        case PreviewFailed():
            if msg.pick is not None:
                if msg.pick != m.pick or m.busy:
                    return m, none()
                return replace(
                    m, status=msg.message, diff=records.Diff(*msg.pick, ("Preview failed; press r to reload",))
                ), none()
            if msg.sha != m.opened:
                return m, none()
            return replace(m, files=(), status=msg.message), none()
        case Failed():
            failed = replace(m, busy=False, status=msg.message, modal=msg.retry)
            if msg.retry is Sheet.COMMIT:
                return failed, request_focus("commit", "summary")
            if msg.retry in (Sheet.BRANCH, Sheet.REWORD):
                return failed, request_focus("create", "name")
            if msg.retry is Sheet.STASH:
                return failed, request_focus("stash", "name")
            return failed, none()
        case _:
            assert_never(msg)
