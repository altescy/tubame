"""Pure input routing. Bindings carry the same covariant messages as controls."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Generic, Never, TypeVar

from .._events import Emit, Path
from ..events import Input, Key, KeyCode, Mouse, MouseButton

M_co = TypeVar("M_co", covariant=True)


@dataclass(frozen=True, slots=True)
class Context:
    focus: Path | None
    cursor: int | None = None
    prefix: Path = ()


@dataclass(frozen=True, slots=True)
class Reply(Generic[M_co]):  # noqa: UP046
    message: Emit[M_co] | None = None
    cursor: int | None = None

    def map[N](self, lift: Callable[[M_co], N]) -> "Reply[N]":
        return Reply(None if self.message is None else Emit(lift(self.message.value)), self.cursor)


@dataclass(frozen=True, slots=True)
class Control(Generic[M_co]):  # noqa: UP046
    path: Path
    handle: Callable[[Input, int | None], Reply[M_co] | None]
    group: Path = ()

    def map[N](self, lift: Callable[[M_co], N]) -> "Control[N]":
        def handle(event: Input, cursor: int | None) -> Reply[N] | None:
            reply = self.handle(event, cursor)
            if reply is None:
                return None
            return reply.map(lift)

        return Control(self.path, handle, self.group)


@dataclass(frozen=True, slots=True)
class _Keys:
    """Validated key order and its read-only inverse."""

    keys: tuple[str, ...]
    _positions: Mapping[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not self.keys or not all(self.keys):
            raise ValueError("expected nonempty row keys")
        positions = {key: i for i, key in enumerate(self.keys)}
        if len(positions) != len(self.keys):
            raise ValueError("duplicate control path")
        object.__setattr__(self, "_positions", MappingProxyType(positions))

    def find(self, key: str) -> int | None:
        return self._positions.get(key)


@dataclass(frozen=True, slots=True)
class KeyPaths:
    order: _Keys
    prefix: Path = ()

    @classmethod
    def from_keys(cls, keys: tuple[str, ...]) -> "KeyPaths":
        return cls(_Keys(keys))

    @property
    def keys(self) -> tuple[str, ...]:
        return self.order.keys

    def scope(self, name: str) -> "KeyPaths":
        return KeyPaths(self.order, (name, *self.prefix))

    def find(self, path: Path) -> int | None:
        if path and path[:-1] == self.prefix:
            return self.order.find(path[-1])
        return None

    def at(self, index: int) -> Path:
        return (*self.prefix, self.keys[index])


@dataclass(frozen=True, slots=True)
class Run(Generic[M_co]):  # noqa: UP046
    """One focus group with one target per key, handled by local ordinal."""

    paths: KeyPaths
    handle: Callable[[int, Input, int | None], Reply[M_co] | None]
    group: Path = ()

    def map[N](self, lift: Callable[[M_co], N]) -> "Run[N]":
        def handle(index: int, event: Input, cursor: int | None) -> Reply[N] | None:
            reply = self.handle(index, event, cursor)
            if reply is None:
                return None
            return reply.map(lift)

        return Run(self.paths, handle, self.group)


type Entry[M] = Control[M] | Run[M]
type Position = tuple[int, int]


def _path(entry: Entry[object], index: int) -> Path:
    return entry.path if isinstance(entry, Control) else entry.paths.at(index)


def _check(entries: tuple[Entry[object], ...]) -> None:
    """Validate siblings before modal filtering. Only overlapping runs need a key scan."""
    if len(entries) < 2:
        return
    singles: set[Path] = set()
    groups: dict[Path, list[KeyPaths]] = {}
    for entry in entries:
        if isinstance(entry, Control):
            if entry.path in singles:
                raise ValueError("duplicate control path")
            singles.add(entry.path)
        else:
            groups.setdefault(entry.paths.prefix, []).append(entry.paths)
    if not groups:
        return
    overlaps: dict[Path, set[str]] = {}
    for prefix, siblings in groups.items():
        if len(siblings) == 1:
            continue
        seen: set[str] = set()
        for paths in siblings:
            if not seen.isdisjoint(paths.keys):
                raise ValueError("duplicate control path")
            seen.update(paths.keys)
        overlaps[prefix] = seen
    for path in singles:
        if not path or (siblings := groups.get(path[:-1])) is None:
            continue
        if len(siblings) == 1:
            duplicate = siblings[0].find(path) is not None
        else:
            duplicate = path[-1] in overlaps[path[:-1]]
        if duplicate:
            raise ValueError("duplicate control path")


@dataclass(frozen=True, slots=True)
class Binding(Generic[M_co]):  # noqa: UP046
    key: Key | MouseButton
    message: Callable[[], M_co]
    paths: frozenset[Path]
    priority: bool
    runs: tuple[KeyPaths, ...] = ()

    def matches(self, path: Path | None) -> bool:
        if path is None:
            return not self.paths and not self.runs
        return path in self.paths or any(run.find(path) is not None for run in self.runs)

    def map[N](self, lift: Callable[[M_co], N]) -> "Binding[N]":
        return Binding(self.key, lambda: lift(self.message()), self.paths, self.priority, self.runs)


@dataclass(frozen=True, slots=True)
class Routes(Generic[M_co]):  # noqa: UP046
    entries: tuple[Entry[M_co], ...] = ()
    bindings: tuple[Binding[M_co], ...] = ()
    modal: bool = False

    def __post_init__(self) -> None:
        _check(self.entries)

    def single(self) -> bool:
        return len(self.entries) == 1 and (isinstance(self.entries[0], Control) or len(self.entries[0].paths.keys) == 1)

    def row_lookup(self) -> Callable[[Path], int | None]:
        """Return a path-to-ordinal lookup without retaining any handlers."""
        if len(self.entries) == 1 and isinstance(self.entries[0], Run):
            return self.entries[0].paths.find
        indices: dict[Path, int] = {}
        runs: list[tuple[KeyPaths, int]] = []
        offset = 0
        for entry in self.entries:
            if isinstance(entry, Control):
                indices[entry.path] = offset
                offset += 1
            else:
                runs.append((entry.paths, offset))
                offset += len(entry.paths.keys)
        if not runs:
            return indices.get

        def lookup(path: Path) -> int | None:
            if path in indices:
                return indices[path]
            for paths, start in runs:
                index = paths.find(path)
                if index is not None:
                    return start + index
            return None

        return lookup

    def map[N](self, lift: Callable[[M_co], N]) -> "Routes[N]":
        return Routes(
            tuple(c.map(lift) for c in self.entries),
            tuple(b.map(lift) for b in self.bindings),
            self.modal,
        )

    def scope(self, name: str, *, group: bool = False) -> "Routes[M_co]":
        def scope_entry(c: Entry[M_co]) -> Entry[M_co]:
            new_group = (name, *c.group) if c.group or group else ()
            if isinstance(c, Control):
                return Control((name, *c.path), c.handle, new_group)
            return Run(c.paths.scope(name), c.handle, new_group)

        bindings = tuple(
            replace(b, paths=frozenset((name, *p) for p in b.paths), runs=tuple(r.scope(name) for r in b.runs))
            for b in self.bindings
        )
        return Routes(tuple(scope_entry(c) for c in self.entries), bindings, self.modal)

    def bind[N](self, key: Key | MouseButton, message: N, priority: bool) -> "Routes[M_co|N]":
        binding = Binding(
            key,
            lambda: message,
            frozenset(c.path for c in self.entries if isinstance(c, Control)),
            priority,
            tuple(c.paths for c in self.entries if isinstance(c, Run)),
        )
        return Routes[M_co | N](self.entries, (*self.bindings, binding), self.modal)

    def _locate(self, path: Path | None) -> Position | None:
        if path is not None:
            for i, entry in enumerate(self.entries):
                if isinstance(entry, Control):
                    if entry.path == path:
                        return i, 0
                else:
                    index = entry.paths.find(path)
                    if index is not None:
                        return i, index
        return None

    def resolve(self, path: Path | None) -> Path | None:
        if not self.entries:
            return None
        i, index = self._locate(path) or (0, 0)
        return _path(self.entries[i], index)

    def _move(self, position: Position, delta: int, *, tab: bool) -> Path:
        i, index = position
        active = self.entries[i]
        if isinstance(active, Run) and 0 <= index + delta < len(active.paths.keys):
            return active.paths.at(index + delta)
        i += delta
        if tab:
            i %= len(self.entries)
        else:
            while 0 <= i < len(self.entries) and self.entries[i].group != active.group:
                i += delta
            if not 0 <= i < len(self.entries):
                return _path(active, index)
        return _path(self.entries[i], 0 if delta > 0 else -1)

    def dispatch(
        self, path: Path | None, event: Input, cursor: int | None, *, hit: Path | None = None
    ) -> tuple[Path | None, Reply[M_co]]:
        active = self._locate(path)
        if path is not None and active is None:
            raise ValueError("unknown focus path")

        recipient = hit if hit is not None else path

        def bound(priority: bool) -> Reply[M_co] | None:
            for b in reversed(self.bindings) if priority else self.bindings:
                if (
                    b.priority == priority
                    and b.key == (event.button if isinstance(event, Mouse) else event)
                    and b.matches(recipient)
                ):
                    return Reply(Emit(b.message()), cursor)
            return None

        reply = bound(True)
        if reply is None and active is not None:
            i, index = active
            entry = self.entries[i]
            reply = entry.handle(event, cursor) if isinstance(entry, Control) else entry.handle(index, event, cursor)
        if reply is None:
            reply = bound(False)
        if reply is not None:
            return path, reply
        if active is None:
            return path, Reply()
        if isinstance(event, Mouse):
            if event.button not in (MouseButton.WHEEL_UP, MouseButton.WHEEL_DOWN):
                return path, Reply(cursor=cursor)
            hovered = self._locate(hit)
            if hovered is not None and self.entries[hovered[0]].group != self.entries[active[0]].group:
                active = hovered
            event = Key(KeyCode.UP if event.button == MouseButton.WHEEL_UP else KeyCode.DOWN)
        if event.value == KeyCode.TAB and not (event.alt or event.ctrl):
            target = self._move(active, -1 if event.shift else 1, tab=True)
        elif event.plain and event.value in (KeyCode.LEFT, KeyCode.RIGHT, KeyCode.UP, KeyCode.DOWN):
            delta = -1 if event.value in (KeyCode.LEFT, KeyCode.UP) else 1
            target = self._move(active, delta, tab=False)
        else:
            return path, Reply(cursor=cursor)
        return target, Reply(cursor=cursor if target == path else None)


EMPTY: Routes[Never] = Routes()


def combine[M](children: tuple[Routes[M], ...]) -> Routes[M]:
    if len(children) == 1:
        return children[0]
    if all(child is EMPTY for child in children):
        return EMPTY
    entries = tuple(c for child in children for c in child.entries)
    for child in reversed(children):
        if child.modal:
            _check(entries)
            return child
    return Routes(entries, tuple(b for child in children for b in child.bindings))
