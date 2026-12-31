"""Review decisions belong to a particular side, path and patch, not an ordinal."""

import asyncio
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import Literal

from tubame import Command, Done, Transition, attempt, none, request_focus, request_scroll

from .git import Hunk, Snapshot, scan


class Action(Enum):
    NEXT = auto()
    PREVIOUS = auto()
    NEXT_FILE = auto()
    PREVIOUS_FILE = auto()
    CHECK = auto()
    FLAG = auto()
    FLAGGED = auto()
    PENDING = auto()
    UNDO = auto()
    SEARCH = auto()
    ACCEPT = auto()
    HELP = auto()
    CLOSE = auto()
    REFRESH = auto()
    QUIT = auto()


@dataclass(frozen=True)
class Open:
    index: int


@dataclass(frozen=True)
class Move:
    delta: int


@dataclass(frozen=True)
class Edge:
    direction: Literal["start", "end", "page_up", "page_down"]


@dataclass(frozen=True)
class Query:
    text: str


@dataclass(frozen=True)
class Failed:
    message: str


@dataclass(frozen=True)
class Marks:
    done: frozenset[str] = frozenset()
    flagged: frozenset[str] = frozenset()

    def retain(self, snapshot: Snapshot) -> "Marks":
        keys = {h.key for h in snapshot.hunks if not h.blocked}
        return Marks(self.done & keys, self.flagged & keys)


@dataclass(frozen=True)
class Decision:
    index: int
    marks: Marks


@dataclass(frozen=True)
class Model:
    folder: Path
    snapshot: Snapshot
    marks: Marks
    index: int = 0
    history: tuple[Decision, ...] = ()
    query: str | None = None
    choice: int = 0
    help: bool = False
    busy: bool = False
    status: str = ""

    @property
    def current(self) -> Hunk | None:
        return self.snapshot.hunks[self.index] if self.snapshot.hunks else None

    def matches(self) -> list[int]:
        query = (self.query or "").casefold()
        return [
            i
            for start, end in self.snapshot.files
            if query in self.snapshot.hunks[start].path.casefold()
            for i in range(start, end)
        ]


type Msg = Action | Open | Move | Edge | Query | Snapshot | Failed
type Result = Transition[Model, Msg]


def start(folder: Path, snapshot: Snapshot, marks: Marks) -> Model:
    marks = marks.retain(snapshot)
    index = next((i for i, h in enumerate(snapshot.hunks) if h.key not in marks.done and not h.blocked), 0)
    return Model(folder, snapshot, marks, index=index)


def file_id(h: Hunk) -> str:
    return f"{h.side}:{h.path}"


def jump(m: Model, index: int, status: str = "") -> tuple[Model, Command[Msg]]:
    h = m.snapshot.hunks[index]
    return replace(m, index=index, status=status, query=None, choice=0), request_focus("files", file_id(h))


def seek(m: Model, action: Action) -> tuple[Model, Command[Msg]]:
    current = m.current
    if current is None:
        return m, none()
    hunks = m.snapshot.hunks
    step = -1 if action in (Action.PREVIOUS, Action.PREVIOUS_FILE) else 1
    for offset in range(1, len(hunks) + 1):
        i = (m.index + step * offset) % len(hunks)
        h = hunks[i]
        if action is Action.FLAGGED and h.key not in m.marks.flagged:
            continue
        if action is Action.PENDING and (h.blocked or h.key in m.marks.done or h.key in m.marks.flagged):
            continue
        if action in (Action.PREVIOUS_FILE, Action.NEXT_FILE):
            if h.file == current.file:
                continue
            while i > 0 and hunks[i - 1].file == h.file:
                i -= 1
        return jump(m, i)
    if action is Action.PENDING:
        if m.marks.flagged:
            return seek(m, Action.FLAGGED)
        status = "All reviewed" if len(m.marks.done) == len(hunks) else "Skipped files need manual review"
    else:
        status = "No flagged changes" if action is Action.FLAGGED else "Only one file"
    return replace(m, status=status), none()


def decide(m: Model, action: Action) -> Result:
    h = m.current
    if h is None or h.blocked:
        return replace(m, status="Cannot mark an unreadable change"), none()
    key = h.key
    marks = m.marks
    if action is Action.CHECK:
        changed = Marks(marks.done ^ {key}, marks.flagged - {key})
    else:
        changed = Marks(marks.done - {key}, marks.flagged ^ {key})
    history = (*m.history[-99:], Decision(m.index, marks))
    updated = replace(m, marks=changed, history=history, status="")
    if key in changed.done:
        next_model, cmd = seek(updated, Action.PENDING)
        if not next_model.status:
            next_model = replace(next_model, status=f"Checked change {m.index + 1}   /   u undo")
        return next_model, cmd
    return updated, none()


def update(m: Model, msg: Msg) -> Result:
    match msg:
        case Open(index):
            return jump(m, index)
        case Action.QUIT:
            return Done(m)
        case Action.REFRESH:
            if m.busy:
                return m, none()

            return replace(m, busy=True, status=""), attempt(
                lambda: asyncio.to_thread(scan, m.folder, staged_only=m.snapshot.staged_only),
                key="refresh",
                catch=OSError,
                success=lambda snapshot: snapshot,
                failure=lambda error: Failed(str(error)),
            )
        case Failed(message):
            return replace(m, busy=False, status=message), none()
        case Snapshot():
            fresh = start(m.folder, msg, m.marks)
            count = len(m.marks.done) - len(fresh.marks.done)
            status = f"Reloaded  /  {count} old checks retired"
            if not msg.hunks:
                return replace(fresh, status=status), none()
            return jump(fresh, fresh.index, status)
        case Action.SEARCH:
            return replace(m, query="", choice=0), request_focus("find", "path")
        case Query(text):
            return replace(m, query=text, choice=0), none()
        case Action.ACCEPT:
            matches = m.matches()
            if matches:
                return jump(m, matches[m.choice])
            return m, none()
        case Action.HELP:
            return replace(m, help=True), none()
        case Action.CLOSE:
            return replace(m, query=None, help=False, status=""), none()
        case Move(delta) if m.query is not None:
            return replace(m, choice=max(0, min(len(m.matches()) - 1, m.choice + delta))), none()
        case Move() | Edge():
            if m.current is None:
                return m, none()
            cleared = replace(m, status="") if m.status else m
            if isinstance(msg, Move):
                return cleared, request_scroll(m.current.key, by=msg.delta)
            return cleared, request_scroll(m.current.key, by=msg.direction)
        case Action.CHECK | Action.FLAG:
            return decide(m, msg)
        case Action.UNDO:
            if not m.history:
                return replace(m, status="No decisions to undo"), none()
            last = m.history[-1]
            return jump(replace(m, marks=last.marks, history=m.history[:-1]), last.index, "Undone")
        case Action():
            return seek(m, msg)
