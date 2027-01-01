"""Immutable repository values shared by readers and writers."""

from dataclasses import dataclass, field
from typing import Literal

from .conflicts import Conflict
from .patches import Patch

type Section = Literal["staged", "unstaged", "untracked"]
type Kind = Literal["staged", "unstaged", "untracked", "branch", "commit", "stash", "file"]

STAGED: Section = "staged"
UNSTAGED: Section = "unstaged"
UNTRACKED: Section = "untracked"

UNMERGED_CODES = frozenset({"DD", "AU", "UD", "UA", "DU", "AA", "UU"})


@dataclass(frozen=True, slots=True)
class Entry:
    """One changed path in one section of the Files panel."""

    section: Section
    status: str
    raw: bytes
    path: str

    @property
    def conflicted(self) -> bool:
        return self.status in UNMERGED_CODES


@dataclass(frozen=True, slots=True)
class Branch:
    """One local branch, newest commit first."""

    name: str
    sha: str
    current: bool
    upstream: str
    track: str
    date: str
    subject: str


@dataclass(frozen=True, slots=True)
class Commit:
    """One commit of the current branch's log."""

    sha: str
    subject: str
    date: str
    oid: str
    parents: tuple[str, ...]
    graph: str = "● "
    connectors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Stash:
    """One stash entry, newest first."""

    index: int
    message: str
    oid: bytes


@dataclass(frozen=True, slots=True)
class FileChange:
    """One path an opened commit touched, with its change kind."""

    status: str
    raw: bytes
    path: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One reading of the repository: index, branches, log and stashes."""

    branch: str
    upstream: str
    ahead: int
    behind: int
    staged: tuple[Entry, ...]
    unstaged: tuple[Entry, ...]
    untracked: tuple[Entry, ...]
    branches: tuple[Branch, ...]
    commits: tuple[Commit, ...]
    stashes: tuple[Stash, ...]
    rebase: str | None = None

    changed_count: int = field(init=False)
    conflicts: tuple[Entry, ...] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "conflicts", tuple(entry for entry in self.unstaged if entry.conflicted))
        # A partially staged file appears twice but counts as one changed path.
        object.__setattr__(self, "changed_count", len({entry.raw for entry in self.flat()}))

    def entries(self, section: Section) -> tuple[Entry, ...]:
        return self.staged if section == STAGED else self.untracked if section == UNTRACKED else self.unstaged

    def flat(self) -> tuple[Entry, ...]:
        """One list across the index sections, in the panel's display order."""
        return (*self.unstaged, *self.staged, *self.untracked)

    def find(self, section: Section, path: str) -> Entry | None:
        return next((entry for entry in self.entries(section) if entry.path == path), None)

    def branch_of(self, name: str) -> Branch | None:
        return next((branch for branch in self.branches if branch.name == name), None)

    def stash(self, index: int) -> Stash | None:
        return next((stash for stash in self.stashes if stash.index == index), None)


@dataclass(frozen=True, slots=True)
class Diff:
    """The textual change of one selection, ready for row rendering."""

    kind: Kind
    name: str
    lines: tuple[str, ...]
    patch: Patch | None = None
    companion: "Diff | None" = None
    added: int = 0
    removed: int = 0
    conflict: Conflict | None = None
