"""Interactive file selection with a clean stdout stream for shell pipelines.

Example: uv run python -m workbench.file_picker -0 src | xargs -0 wc -l
"""

import argparse
import os
import sys
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from tubame import (
    App,
    Button,
    ButtonVariant,
    Checkbox,
    Done,
    ForEach,
    FullScreen,
    HStack,
    Inline,
    Spacer,
    Text,
    TextField,
    Transition,
    View,
    VStack,
    none,
)

PAGE = 8


@dataclass(frozen=True)
class Catalog:
    root: Path
    names: tuple[str, ...]
    truncated: bool
    inaccessible: int


def scan(root: Path, *, hidden: bool, limit: int) -> Catalog:
    """Index regular files once, without descending into symbolic links."""
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")
    inaccessible = 0

    def on_error(error: OSError) -> None:
        nonlocal inaccessible
        if error.filename == str(root):
            raise error
        inaccessible += 1

    names: list[str] = []
    for folder, dirs, files in os.walk(root, onerror=on_error, followlinks=False):
        dirs[:] = sorted(d for d in dirs if hidden or not d.startswith("."))
        for name in sorted(files):
            if not hidden and name.startswith("."):
                continue
            path = Path(folder, name)
            if path.is_symlink() or not path.is_file():
                continue
            if len(names) == limit:
                return Catalog(root, tuple(names), True, inaccessible)
            names.append(str(path.relative_to(root)))
    return Catalog(root, tuple(names), False, inaccessible)


@dataclass(frozen=True)
class Model:
    catalog: Catalog
    query: str = ""
    page: int = 0
    selected: frozenset[str] = frozenset()
    accepted: bool = False


@dataclass(frozen=True)
class Filter:
    query: str


@dataclass(frozen=True)
class Toggle:
    name: str


class Action(Enum):
    PREVIOUS = auto()
    NEXT = auto()
    MARK = auto()
    CLEAR = auto()
    ACCEPT = auto()
    CANCEL = auto()


type Msg = Filter | Toggle | Action


def matches(m: Model) -> tuple[str, ...]:
    terms = m.query.casefold().split()
    if not terms:
        return m.catalog.names
    return tuple(name for name in m.catalog.names if all(term in name.casefold() for term in terms))


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Filter(q):
            return replace(m, query=q, page=0), none()
        case Toggle(name):
            return replace(m, selected=m.selected ^ {name}), none()
        case Action.PREVIOUS:
            return replace(m, page=max(0, m.page - 1)), none()
        case Action.NEXT:
            last = max(0, (len(matches(m)) - 1) // PAGE)
            return replace(m, page=min(last, m.page + 1)), none()
        case Action.MARK:
            return replace(m, selected=m.selected.union(matches(m))), none()
        case Action.CLEAR:
            return replace(m, selected=frozenset()), none()
        case Action.ACCEPT:
            return Done(replace(m, accepted=True))
        case Action.CANCEL:
            return Done(m)
        case _:
            assert_never(msg)


def label(name: str) -> str:
    """Escape unusual file names for display; selection always uses the original."""
    return name if name.isprintable() else repr(name)


def view(m: Model) -> View[Msg]:
    found = matches(m)
    start = m.page * PAGE
    pages = max(1, (len(found) + PAGE - 1) // PAGE)

    def row(name: str) -> View[Toggle]:
        return Checkbox("pick", label(name), name in m.selected, on_change=lambda _: Toggle(name))

    return VStack(
        HStack(Text(f"Files: {len(found)}"), Spacer(), Text(f"Selected: {len(m.selected)}"), gap=1),
        Text("Tab: move   Space/Enter: activate   Ctrl+C: cancel"),
        TextField("filter", m.query, label="Find: ", on_change=Filter),
        ForEach(found[start : start + PAGE], key=str, content=row).scope("files")
        if found
        else Text("No matching files"),
        HStack(
            Button("previous", "Prev", on_press=Action.PREVIOUS),
            Text(f"{m.page + 1}/{pages}"),
            Button("next", "Next", on_press=Action.NEXT),
            gap=1,
        )
        if pages > 1
        else Text(""),
        HStack(
            Button("mark", "Add matches", on_press=Action.MARK),
            Button("clear", "Clear all", on_press=Action.CLEAR),
            gap=1,
        ),
        HStack(
            Button("accept", "Accept", on_press=Action.ACCEPT, variant=ButtonVariant.primary),
            Button("cancel", "Cancel", on_press=Action.CANCEL),
            gap=1,
        ),
    )


def encode(m: Model, *, nul: bool) -> bytes:
    """Emit absolute paths in catalog order. Never silently split a record."""
    paths = [os.fsencode(m.catalog.root / name) for name in m.catalog.names if name in m.selected]
    if not nul and any(b"\n" in path or b"\r" in path for path in paths):
        raise ValueError("selection contains line breaks; use --print0")
    if sys.stdout.isatty() and any(not os.fsdecode(path).isprintable() for path in paths):
        raise ValueError("unsafe characters in path; redirect output and use --print0")
    delimiter = b"\0" if nul else b"\n"
    return b"".join(path + delimiter for path in paths)


@dataclass
class Options:
    directory: Path = Path(".")
    limit: int = 10000
    hidden: bool = False
    full: bool = False
    print0: bool = False


def main() -> int:
    parser = argparse.ArgumentParser(description="Choose files interactively and write absolute paths to stdout.")
    parser.add_argument("directory", nargs="?", type=Path, default=Path("."))
    parser.add_argument("--hidden", action="store_true", help="include dotfiles and hidden directories")
    parser.add_argument("--full", action="store_true", help="use the alternate screen")
    parser.add_argument("-0", "--print0", action="store_true", help="terminate each path with NUL")
    parser.add_argument("--limit", type=int, default=10000, help="maximum indexed files (default: 10000)")
    opts = parser.parse_args(namespace=Options())
    if opts.limit < 1:
        parser.error("--limit must be positive")
    try:
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise RuntimeError("stdin and stderr must share a terminal")
        catalog = scan(opts.directory.resolve(), hidden=opts.hidden, limit=opts.limit)
        if catalog.truncated:
            print(f"Index limited to {opts.limit} files. Increase --limit or choose a subdirectory.", file=sys.stderr)
        if catalog.inaccessible:
            print(f"Skipped {catalog.inaccessible} inaccessible directories.", file=sys.stderr)
        if not catalog.names:
            print("No regular files found.", file=sys.stderr)
            return 1
        app = App(initial=Model(catalog), view=view, update=update)
        # This standalone CLI owns stdout for the duration of its synchronous session.
        with redirect_stdout(sys.stderr):
            result = app.run(FullScreen(mouse=True) if opts.full else Inline(max_height=16, keep=False))
        if not result.accepted or not result.selected:
            return 1
        sys.stdout.buffer.write(encode(result, nul=opts.print0))
        sys.stdout.buffer.flush()
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"file-picker: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
