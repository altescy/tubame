"""One selection moves through the repository; jobs keep the views honest."""

from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import Literal, assert_never

from tubame.core import FocusPath

from gitstage.dialogs import merge, tree
from gitstage.lines import Selection
from gitstage.repository import history, records
from gitstage.repository.records import Diff, FileChange, Kind, Section, Snapshot

type Panel = Literal["side", "main"]
type Tab = Literal["files", "branches", "commits", "stash"]

SIDE: Panel = "side"
MAIN: Panel = "main"
FILES: Tab = "files"
BRANCHES: Tab = "branches"
COMMITS: Tab = "commits"
STASH: Tab = "stash"


PANELS: tuple[Tab, ...] = (FILES, BRANCHES, COMMITS, STASH)


class Sheet(Enum):
    """The help page and forms that share the model's input fields."""

    HELP = auto()
    COMMIT = auto()
    REWORD = auto()
    BRANCH = auto()
    STASH = auto()


class Pending(Enum):
    """An operation waiting for explicit confirmation."""

    DIRECTORY = auto()

    DELETE_BRANCH = auto()
    DROP_STASH = auto()
    RESET = auto()
    RESOLVE = auto()
    SAVE_RESOLUTION = auto()
    REBASE = auto()
    REWORD = auto()
    CONTINUE = auto()
    ABORT = auto()


@dataclass(frozen=True)
class Search:
    query: str = ""
    index: int = 0


@dataclass(frozen=True)
class Confirm:
    """One destructive operation presented behind an explicit choice."""

    question: str
    pending: Pending
    label: str


@dataclass(frozen=True)
class Cursor:
    """The remembered selection of each side-panel tab."""

    files: tuple[Kind, str] | None = None
    branches: tuple[Kind, str] | None = None
    commits: tuple[Kind, str] | None = None
    stash: tuple[Kind, str] | None = None

    def at(self, tab: Tab) -> tuple[Kind, str] | None:
        match tab:
            case "files":
                return self.files
            case "branches":
                return self.branches
            case "commits":
                return self.commits
            case "stash":
                return self.stash

    def with_pick(self, tab: Tab, pick: tuple[Kind, str] | None) -> "Cursor":
        match tab:
            case "files":
                return replace(self, files=pick)
            case "branches":
                return replace(self, branches=pick)
            case "commits":
                return replace(self, commits=pick)
            case "stash":
                return replace(self, stash=pick)


@dataclass(frozen=True)
class Review:
    hunk: int
    selection: Selection | None = None


@dataclass(frozen=True)
class Model:
    folder: Path
    snapshot: Snapshot
    tab: Tab = FILES
    cursors: Cursor = Cursor()
    diff: Diff | None = None
    panel: Panel = SIDE
    zoom: bool = False
    review: Review | None = None
    polling: bool = False
    edit: bytes | None = None
    # Only a confirmation can cover another dialog.
    modal: tree.Browser | Sheet | history.Plan | merge.Editor | Search | None = None
    opened: str | None = None
    files: tuple[FileChange, ...] | None = None
    summary: str = ""
    description: str = ""
    name: str = ""
    confirm: Confirm | None = None
    busy: bool = False
    status: str = ""

    @property
    def sheet(self) -> Sheet | None:
        return self.modal if isinstance(self.modal, Sheet) else None

    @property
    def plan(self) -> history.Plan | None:
        return self.modal if isinstance(self.modal, history.Plan) else None

    @property
    def resolution(self) -> merge.Editor | None:
        return self.modal if isinstance(self.modal, merge.Editor) else None

    @property
    def on_conflict(self) -> bool:
        return any(self.pick == (records.UNSTAGED, entry.path) for entry in self.snapshot.conflicts)

    @property
    def hunk(self) -> int | None:
        return self.review.hunk if self.review else None

    @property
    def selection(self) -> Selection | None:
        return self.review.selection if self.review else None

    @property
    def pick(self) -> tuple[Kind, str] | None:
        """The current tab's selection."""
        return self.cursors.at(self.tab)


def initial_pick(snapshot: Snapshot) -> tuple[Section, str] | None:
    """Open on the first visible row of the Files panel."""
    for section in (records.UNSTAGED, records.STAGED, records.UNTRACKED):
        entries = snapshot.entries(section)
        if entries:
            return section, entries[0].path
    return None


def start(folder: Path, snapshot: Snapshot, diff: Diff | None) -> Model:
    return Model(folder, snapshot, cursors=Cursor(files=initial_pick(snapshot)), diff=diff)


def panel_for(kind: Kind) -> Tab:
    """A click can come from any of the visible panels."""
    match kind:
        case "branch":
            return BRANCHES
        case "commit" | "file":
            return COMMITS
        case "stash":
            return STASH
        case "unstaged" | "staged" | "untracked":
            return FILES


def entry_key(section: Section, path: str) -> str:
    """A partially staged file appears twice in the same list."""
    return f"{section}:{path}"


def path_of(pick: tuple[Kind, str]) -> FocusPath:
    """The focus path of one row, under its panel's scope."""
    kind, ident = pick
    match kind:
        case "unstaged" | "staged" | "untracked":
            return ("status", entry_key(kind, ident))
        case "branch":
            return ("branches", ident)
        case "commit":
            return ("commits", ident)
        case "stash":
            return ("stash", ident)
        case "file":
            return ("commits", ident)
        case _:
            assert_never(kind)


def file_ident(sha: str, path: str) -> str:
    """The row identity of one file inside an opened commit."""
    return f"{sha}:{path}"


def items_of(m: Model, snapshot: Snapshot, kind: Kind) -> tuple[tuple[Kind, str], ...]:
    """The rows of one kind against one reading of the repository."""
    match kind:
        case "unstaged" | "staged" | "untracked":
            return tuple((entry.section, entry.path) for entry in snapshot.entries(kind))
        case "branch":
            return tuple(("branch", branch.name) for branch in snapshot.branches)
        case "commit":
            return tuple(("commit", commit.sha) for commit in snapshot.commits)
        case "stash":
            return tuple(("stash", str(stash.index)) for stash in snapshot.stashes)
        case "file":
            sha = m.opened
            if sha is None or m.files is None:
                return ()
            return tuple(("file", file_ident(sha, file.path)) for file in m.files)
        case _:
            assert_never(kind)


def listing_of(m: Model, snapshot: Snapshot, tab: Tab) -> tuple[tuple[Kind, str], ...]:
    """The rows one tab walks over, against one reading of the repository."""
    if tab == "files":
        return tuple((entry.section, entry.path) for entry in snapshot.flat())
    if tab == "commits":
        return items_of(m, snapshot, "file" if m.opened is not None else "commit")
    return items_of(m, snapshot, "branch" if tab == "branches" else "stash")


def listing(m: Model) -> tuple[tuple[Kind, str], ...]:
    """The rows the current tab walks over, against its own snapshot."""
    return listing_of(m, m.snapshot, m.tab)


def scope(kind: Kind, ident: str, hunk: int | None = None) -> str:
    """Give a focused hunk an independent scroll position."""
    if hunk is not None:
        return f"hunk:{hunk}:{kind}:{ident}"
    return f"{kind}:{ident}"
