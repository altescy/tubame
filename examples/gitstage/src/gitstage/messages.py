"""User input and worker results accepted by the application update."""

from dataclasses import dataclass
from enum import Enum, auto
from typing import Literal

from tubame.core import Transition

from gitstage.dialogs import merge, tree
from gitstage.lines import Selection
from gitstage.model import Model, Search, Sheet, Tab
from gitstage.repository.records import Diff, FileChange, Kind, Snapshot


class Action(Enum):
    POLL = auto()
    TREE = auto()
    EDIT = auto()
    ZOOM = auto()
    FIND = auto()
    REVIEW = auto()
    LINES = auto()
    NEXT_HUNK = auto()
    PREV_HUNK = auto()
    ACTIVATE = auto()
    ALL = auto()
    SWITCH = auto()
    COMMIT = auto()
    SUBMIT = auto()
    CREATE = auto()
    NEW = auto()
    DELETE = auto()
    PROCEED = auto()
    REFUSE = auto()
    FETCH = auto()
    PULL = auto()
    PUSH = auto()
    REFRESH = auto()
    HELP = auto()
    CLOSE = auto()
    QUIT = auto()


class History(Enum):
    REWORD = auto()
    PLAN = auto()
    UP = auto()
    DOWN = auto()
    EARLIER = auto()
    LATER = auto()
    FIXUP = auto()
    RUN = auto()
    CANCEL = auto()
    CONTINUE = auto()
    ABORT = auto()


@dataclass(frozen=True)
class Jump:
    index: int


@dataclass(frozen=True)
class Goto:
    """The side panel switches to one tab and restores its selection."""

    tab: Tab


@dataclass(frozen=True)
class Select:
    """A click or activation names one row of one tab."""

    kind: Kind
    ident: str


@dataclass(frozen=True)
class Move:
    delta: int


@dataclass(frozen=True)
class Edge:
    direction: Literal["page_up", "page_down"]


@dataclass(frozen=True)
class Open:
    """The Commits panel lists the files one commit touched."""

    sha: str


@dataclass(frozen=True)
class Opened:
    """A finished listing for one opened commit."""

    sha: str
    files: tuple[FileChange, ...]


@dataclass(frozen=True)
class Summary:
    text: str


@dataclass(frozen=True)
class Description:
    text: str


@dataclass(frozen=True)
class Name:
    text: str


@dataclass(frozen=True)
class Shown:
    """A finished fetch for one selection."""

    kind: Kind
    ident: str
    diff: Diff


@dataclass(frozen=True)
class Loaded:
    """A fresh snapshot, with the entries a mutation wants kept selected."""

    status: Snapshot
    follow: tuple[tuple[Kind, str], ...]
    summary: str


@dataclass(frozen=True)
class Failed:
    message: str
    retry: Sheet | None = None


@dataclass(frozen=True)
class PreviewFailed:
    """A failed read must never release a pending write's busy flag."""

    message: str
    pick: tuple[Kind, str] | None = None
    sha: str | None = None


@dataclass(frozen=True)
class Browse:
    event: tree.Input


@dataclass(frozen=True)
class Observation:
    previous: Snapshot
    preview: Diff | None
    pick: tuple[Kind, str] | None
    snapshot: Snapshot | None
    diff: Diff | None
    error: str = ""


type Msg = (
    Action
    | Browse
    | Observation
    | History
    | Jump
    | merge.Input
    | Goto
    | Select
    | Selection
    | Move
    | Search
    | Edge
    | Open
    | Opened
    | Summary
    | Description
    | Name
    | Shown
    | Loaded
    | PreviewFailed
    | Failed
)
type Result = Transition[Model, Msg]
