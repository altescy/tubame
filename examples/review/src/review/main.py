"""Read local Git changes one hunk at a time."""

import argparse
import sys
from pathlib import Path

from tubame import App, FullScreen, Theme

from . import git, session
from .model import Marks, Model, Msg, file_id, start, update
from .view import view


def application(folder: Path, snapshot: git.Snapshot, marks: Marks, theme: Theme) -> App[Model, Msg]:
    initial = start(folder, snapshot, marks)
    focus = ("files", file_id(initial.current)) if initial.current else None
    return App(initial=initial, initial_focus=focus, view=view, update=update, theme=theme)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--staged", action="store_true", help="Only review changes in the index")
    parser.add_argument("--no-save", action="store_true", help="Ignore and do not write review progress")
    parser.add_argument("--theme", choices=("terminal", "dark", "light"), default="dark")
    args = parser.parse_args()
    theme = {"terminal": Theme(), "dark": Theme.dark(), "light": Theme.light()}[args.theme]
    try:
        folder = git.root(args.directory)
        snapshot = git.scan(folder, staged_only=args.staged)
        path = None if args.no_save else session.location(folder, staged_only=args.staged)
        marks = Marks() if path is None else session.read(path)
        result = application(folder, snapshot, marks, theme).run(FullScreen(mouse=True))
        if path is not None and marks != result.marks:
            session.write(path, result.marks)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"review: {str(exc)!r}", file=sys.stderr)
        return 1
    return 0
