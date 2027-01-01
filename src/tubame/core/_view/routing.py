"""Pure input routing. Bindings carry the same covariant messages as controls."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Generic, Never, TypeVar

from .._events import Emit
from .._input import FocusPath, Input, Key, KeyCode, Mouse, MouseButton, Paste
from .._render.geometry import Pan, PaneKey
from .._render.geometry import Position as ScrollPosition
from .._render.reuse import Projections
from ..style import Theme

M_co = TypeVar("M_co", covariant=True)


type Anchor = tuple[FocusPath, int | None]


@dataclass(frozen=True, slots=True)
class Viewport:
    """Membership in a focus-following scroll, independent of modal input routing."""

    lookup: Callable[[FocusPath], int | None]
    prefix: FocusPath = ()
    height: int = 0
    depth: int = 0

    slot: tuple[int, ...] = ()
    offset: int | None = 0
    follow: bool = True
    active: bool = True

    @property
    def key(self) -> PaneKey:
        return self.prefix, self.slot, self.offset

    def inside(self, index: int) -> "Viewport":
        return self if self.prefix else replace(self, slot=(index, *self.slot))

    def contains(self, path: FocusPath) -> bool:
        n = len(self.prefix)
        return path[:n] == self.prefix and self.lookup(path[n:]) is not None


@dataclass(frozen=True, slots=True)
class Context:
    focus: FocusPath | None
    cursor: int | None = None
    prefix: FocusPath = ()
    anchors: tuple[Anchor, ...] = ()
    anchor: FocusPath | None = None
    positions: tuple[ScrollPosition, ...] = ()
    depth: int = 0
    previous: ScrollPosition | None = None
    selection: int | None = None
    theme: Theme = field(default_factory=Theme)
    slot: tuple[int, ...] = ()
    pans: tuple[Pan, ...] = ()
    manual: Pan | None = None
    projections: Projections | None = None
    monochrome: bool = False

    @property
    def disabled(self) -> bool:
        """Disabled projections use an empty leading segment to exclude hits."""
        return bool(self.prefix) and self.prefix[0] == ""

    @property
    def reveal(self) -> FocusPath | None:
        return self.anchor or self.focus


@dataclass(frozen=True, slots=True)
class Reply(Generic[M_co]):  # noqa: UP046
    message: Emit[M_co] | None = None
    cursor: int | None = None
    anchor: int | None = None

    def map[N](self, lift: Callable[[M_co], N]) -> "Reply[N]":
        return Reply(None if self.message is None else Emit(lift(self.message.value)), self.cursor, self.anchor)


@dataclass(frozen=True, slots=True)
class Control(Generic[M_co]):  # noqa: UP046
    path: FocusPath
    handle: Callable[[Input, int | None, int | None], Reply[M_co] | None]
    group: FocusPath = ()
    multiline: bool = False
    stops: tuple[int, ...] | range | None = None
    value: str | None = None

    def map[N](self, lift: Callable[[M_co], N]) -> "Control[N]":
        def handle(event: Input, cursor: int | None, anchor: int | None) -> Reply[N] | None:
            reply = self.handle(event, cursor, anchor)
            if reply is None:
                return None
            return reply.map(lift)

        return Control(self.path, handle, self.group, self.multiline, self.stops, self.value)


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
            duplicate = next(key for i, key in enumerate(self.keys) if positions[key] != i)
            raise ValueError(f"duplicate control path: {duplicate!r}")
        object.__setattr__(self, "_positions", MappingProxyType(positions))

    def find(self, key: str) -> int | None:
        return self._positions.get(key)


@dataclass(frozen=True, slots=True)
class KeyPaths:
    order: _Keys
    prefix: FocusPath = ()

    @classmethod
    def from_keys(cls, keys: tuple[str, ...]) -> "KeyPaths":
        return cls(_Keys(keys))

    @property
    def keys(self) -> tuple[str, ...]:
        return self.order.keys

    def scope(self, name: str) -> "KeyPaths":
        return KeyPaths(self.order, (name, *self.prefix))

    def find(self, path: FocusPath) -> int | None:
        if path and path[:-1] == self.prefix:
            return self.order.find(path[-1])
        return None

    def at(self, index: int) -> FocusPath:
        return (*self.prefix, self.keys[index])


@dataclass(frozen=True, slots=True)
class Run(Generic[M_co]):  # noqa: UP046
    """One focus group with one target per key, handled by local ordinal."""

    paths: KeyPaths
    handle: Callable[[int, Input, int | None], Reply[M_co] | None]
    group: FocusPath = ()

    def map[N](self, lift: Callable[[M_co], N]) -> "Run[N]":
        def handle(index: int, event: Input, cursor: int | None) -> Reply[N] | None:
            reply = self.handle(index, event, cursor)
            if reply is None:
                return None
            return reply.map(lift)

        return Run(self.paths, handle, self.group)


type Entry[M] = Control[M] | Run[M]
type Position = tuple[int, int]


def _path(entry: Entry[object], index: int) -> FocusPath:
    return entry.path if isinstance(entry, Control) else entry.paths.at(index)


def _check(entries: tuple[Entry[object], ...], hidden: tuple[FocusPath | KeyPaths, ...]) -> None:
    """Validate siblings before modal filtering. Only overlapping runs need a key scan."""
    if len(entries) + len(hidden) < 2:
        return
    singles: set[FocusPath] = set()
    groups: dict[FocusPath, list[KeyPaths]] = {}
    keys = tuple(c.path if isinstance(c, Control) else c.paths for c in entries)
    for key in keys + hidden:
        if isinstance(key, KeyPaths):
            groups.setdefault(key.prefix, []).append(key)
        elif key in singles:
            raise ValueError(f"duplicate control path: {key!r}")
        else:
            singles.add(key)
    if not groups:
        return
    overlaps: dict[FocusPath, set[str]] = {}
    for prefix, siblings in groups.items():
        if len(siblings) == 1:
            continue
        seen: set[str] = set()
        for paths in siblings:
            if not seen.isdisjoint(paths.keys):
                duplicate = next(k for k in paths.keys if k in seen)
                raise ValueError(f"duplicate control path: {(*prefix, duplicate)!r}")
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
            raise ValueError(f"duplicate control path: {path!r}")


@dataclass(frozen=True, slots=True)
class Binding(Generic[M_co]):  # noqa: UP046
    key: Key | MouseButton
    message: Callable[[], M_co]
    paths: frozenset[FocusPath]
    priority: bool
    runs: tuple[KeyPaths, ...] = ()

    def matches(self, path: FocusPath | None) -> bool:
        if path is None:
            return not self.paths and not self.runs
        return path in self.paths or any(run.find(path) is not None for run in self.runs)

    def map[N](self, lift: Callable[[M_co], N]) -> "Binding[N]":
        return Binding(self.key, lambda: lift(self.message()), self.paths, self.priority, self.runs)


@dataclass(frozen=True, slots=True)
class _Targets:
    """Membership for a chain of bindings on the same validated route tuples."""

    entries: tuple[Entry[object], ...]
    hidden: tuple[FocusPath | KeyPaths, ...]
    paths: frozenset[FocusPath]
    runs: tuple[KeyPaths, ...]


@dataclass(frozen=True, slots=True)
class Routes(Generic[M_co]):  # noqa: UP046
    entries: tuple[Entry[M_co], ...] = ()
    bindings: tuple[Binding[M_co], ...] = ()
    modals: tuple[FocusPath, ...] = ()
    viewports: tuple[Viewport, ...] = ()
    hidden: tuple[FocusPath | KeyPaths, ...] = ()
    panes: tuple[Viewport, ...] = ()
    _targets: _Targets | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        targets = self._targets
        if targets is not None:
            if targets.entries is self.entries and targets.hidden is self.hidden:
                return
            # dataclasses.replace can change the active or hidden siblings.
            object.__setattr__(self, "_targets", None)
        _check(self.entries, self.hidden)

    @property
    def active_panes(self) -> tuple[Viewport, ...]:
        if not self.modals:
            return self.panes
        # A shared key cannot identify which layer was hit or moved.
        blocked = {p.key for p in self.panes if not p.active}
        return tuple(p for p in self.panes if p.key not in blocked)

    def single(self) -> bool:
        return len(self.entries) == 1 and (isinstance(self.entries[0], Control) or len(self.entries[0].paths.keys) == 1)

    def remember(self, anchors: tuple[Anchor, ...], focus: FocusPath | None) -> tuple[Anchor, ...]:
        """Keep only the newest surviving anchor for each inactive viewport."""
        if not anchors or not self.viewports:
            return ()
        keep: set[FocusPath] = set()
        for pane in self.viewports:
            if focus is not None and pane.contains(focus):
                continue
            for path, _ in anchors:
                if pane.contains(path):
                    keep.add(path)
                    break
        return tuple(anchor for anchor in anchors if anchor[0] in keep)

    def row_lookup(self) -> Callable[[FocusPath], int | None]:
        """Return a path-to-ordinal lookup without retaining any handlers."""
        if len(self.entries) == 1 and isinstance(self.entries[0], Run):
            return self.entries[0].paths.find
        indices: dict[FocusPath, int] = {}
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

        def lookup(path: FocusPath) -> int | None:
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
            self.modals,
            self.viewports,
            self.hidden,
            self.panes,
        )

    def scope(self, name: str, *, group: bool = False) -> "Routes[M_co]":
        def scope_entry(c: Entry[M_co]) -> Entry[M_co]:
            new_group = (name, *c.group) if c.group or group else ()
            if isinstance(c, Control):
                return Control((name, *c.path), c.handle, new_group, c.multiline, c.stops, c.value)
            return Run(c.paths.scope(name), c.handle, new_group)

        bindings = tuple(
            replace(b, paths=frozenset((name, *p) for p in b.paths), runs=tuple(r.scope(name) for r in b.runs))
            for b in self.bindings
        )
        return Routes(
            tuple(scope_entry(c) for c in self.entries),
            bindings,
            tuple((name, *p) for p in self.modals),
            tuple(replace(v, prefix=(name, *v.prefix)) for v in self.viewports),
            tuple(k.scope(name) if isinstance(k, KeyPaths) else (name, *k) for k in self.hidden),
            tuple(replace(v, prefix=(name, *v.prefix)) for v in self.panes),
        )

    def bind[N](self, key: Key | MouseButton, message: N, priority: bool) -> "Routes[M_co|N]":
        targets = self._targets
        if targets is None:
            targets = _Targets(
                self.entries,
                self.hidden,
                frozenset(c.path for c in self.entries if isinstance(c, Control)),
                tuple(c.paths for c in self.entries if isinstance(c, Run)),
            )
        binding: Binding[M_co | N] = Binding(key, lambda: message, targets.paths, priority, targets.runs)
        return Routes(
            self.entries, (*self.bindings, binding), self.modals, self.viewports, self.hidden, self.panes, targets
        )

    def _locate(self, path: FocusPath | None) -> Position | None:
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

    def editor(self, path: FocusPath | None) -> Control[M_co] | None:
        found = self._locate(path)
        if found is None:
            return None
        entry = self.entries[found[0]]
        return entry if isinstance(entry, Control) and entry.stops is not None else None

    def contains(self, path: FocusPath) -> bool:
        return self._locate(path) is not None

    def paths(self) -> Iterator[FocusPath]:
        for entry in self.entries:
            if isinstance(entry, Control):
                yield entry.path
            else:
                for i in range(len(entry.paths.keys)):
                    yield entry.paths.at(i)

    def resolve(self, path: FocusPath | None) -> FocusPath | None:
        if not self.entries:
            return None
        i, index = self._locate(path) or (0, 0)
        return _path(self.entries[i], index)

    def _move(self, position: Position, delta: int, *, tab: bool) -> FocusPath:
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
        self,
        path: FocusPath | None,
        event: Input,
        cursor: int | None,
        *,
        hit: FocusPath | None = None,
        vertical: Callable[[int], int | None] | None = None,
        insertion: int | None = None,
        anchor: int | None = None,
    ) -> tuple[FocusPath | None, Reply[M_co]]:
        active = self._locate(path)
        if path is not None and active is None:
            raise ValueError("unknown focus path")

        recipient = hit if hit is not None else path

        def bound(priority: bool) -> Reply[M_co] | None:
            if isinstance(event, Mouse) and event.drag:
                return None
            for b in reversed(self.bindings) if priority else self.bindings:
                if (
                    b.priority == priority
                    and b.key == (event.button if isinstance(event, Mouse) else event)
                    and b.matches(recipient)
                ):
                    return Reply(Emit(b.message()), cursor, anchor)
            return None

        reply = bound(True)
        if reply is None and active is not None:
            i, index = active
            entry = self.entries[i]
            if isinstance(entry, Control) and entry.stops is not None:
                if isinstance(event, Mouse) and insertion is not None:
                    if event.drag or event.shift:
                        end = cursor if cursor is not None else entry.stops[-1]
                        return path, Reply(cursor=insertion, anchor=end if anchor is None else anchor)
                    return path, Reply(cursor=insertion)
                if (
                    vertical is not None
                    and entry.multiline
                    and isinstance(event, Key)
                    and not event.ctrl
                    and not event.alt
                    and event.value in (KeyCode.UP, KeyCode.DOWN)
                ):
                    moved = vertical(-1 if event.value == KeyCode.UP else 1)
                    if moved is not None:
                        end = cursor if cursor is not None else entry.stops[-1]
                        return path, Reply(
                            cursor=moved, anchor=(end if anchor is None else anchor) if event.shift else None
                        )
            reply = (
                entry.handle(event, cursor, anchor)
                if isinstance(entry, Control)
                else entry.handle(index, event, cursor)
            )
        if reply is None:
            reply = bound(False)
        if reply is not None:
            return path, reply
        if active is None:
            return path, Reply()
        if isinstance(event, Paste):
            return path, Reply(cursor=cursor, anchor=anchor)
        if isinstance(event, Mouse):
            return path, Reply(cursor=cursor, anchor=anchor)
        if event.value == KeyCode.TAB and not (event.alt or event.ctrl):
            target = self._move(active, -1 if event.shift else 1, tab=True)
        elif event.plain and event.value in (KeyCode.LEFT, KeyCode.RIGHT, KeyCode.UP, KeyCode.DOWN):
            delta = -1 if event.value in (KeyCode.LEFT, KeyCode.UP) else 1
            target = self._move(active, delta, tab=False)
        else:
            return path, Reply(cursor=cursor, anchor=anchor)
        return target, Reply(cursor=cursor if target == path else None)


EMPTY: Routes[Never] = Routes()


def combine[M](children: tuple[Routes[M], ...]) -> Routes[M]:
    if len(children) == 1:
        return children[0]
    if all(child is EMPTY for child in children):
        return EMPTY
    entries = tuple(c for child in children for c in child.entries)
    viewports = tuple(v for child in children for v in child.viewports)
    for index in reversed(range(len(children))):
        child = children[index]
        if child.modals:
            layers = tuple(layer for item in children for layer in item.modals)
            if len(set(layers)) != len(layers):
                raise ValueError("duplicate modal path")
            # Keep identities, never inactive handlers. An outer composition
            # must see the same collisions regardless of intermediate stacks.
            hidden = tuple(key for item in children for key in item.hidden) + tuple(
                c.path if isinstance(c, Control) else c.paths
                for i, item in enumerate(children)
                if i != index
                for c in item.entries
            )
            # Preserve background origins, but never route through them.
            panes = tuple(
                v.inside(i) if i == index else replace(v.inside(i), active=False)
                for i, item in enumerate(children)
                for v in item.panes
            )
            return replace(child, modals=layers, viewports=viewports, hidden=hidden, panes=panes)
    panes = tuple(v.inside(i) for i, c in enumerate(children) for v in c.panes)
    return Routes(entries, tuple(b for child in children for b in child.bindings), viewports=viewports, panes=panes)
