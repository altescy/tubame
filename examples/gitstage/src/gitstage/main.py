"""Stage, review and commit local Git changes; file I/O belongs to this boundary."""

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from tubame.core import App, FullScreen, Theme

from gitstage import watch
from gitstage.messages import Msg
from gitstage.model import Model, initial_pick, path_of, start
from gitstage.navigation import resolve
from gitstage.repository import cli, previews, queries
from gitstage.repository.records import Diff, Snapshot
from gitstage.update import update
from gitstage.view import view


def load(folder: Path) -> tuple[Snapshot, Diff | None]:
    """Read the opening snapshot and the first selection's change."""
    snapshot = queries.read(folder)
    pick = initial_pick(snapshot)
    if pick is None:
        return snapshot, None
    section, path = pick
    entry = snapshot.find(section, path)
    return snapshot, previews.preview(folder, snapshot, entry) if entry is not None else None


def application(folder: Path, snapshot: Snapshot, diff: Diff | None, theme: Theme) -> App[Model, Msg]:
    return build(start(folder, snapshot, diff), theme)


def build(initial: Model, theme: Theme) -> App[Model, Msg]:
    focus = path_of(initial.pick) if initial.pick is not None else None
    return App(
        initial=initial, initial_focus=focus, view=view, update=update, theme=theme, subscriptions=watch.subscriptions
    )


def edit_file(folder: Path, raw: bytes) -> None:
    """Run only after FullScreen has released the terminal. Never interpolate a shell command."""
    path = folder / os.fsdecode(raw)
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        raise OSError("Select a regular working file inside the repository")
    editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi")
    if not editor:
        raise ValueError("Empty editor command")
    result = subprocess.run([*editor, str(path.absolute())], cwd=folder, check=False)
    if result.returncode:
        raise OSError(f"Editor exited with status {result.returncode}")


def session(folder: Path, theme: Theme) -> None:
    snapshot, diff = load(folder)
    initial = start(folder, snapshot, diff)
    while True:
        finished = build(initial, theme).run(FullScreen(mouse=True))
        if finished.edit is None:
            return
        note = ""
        try:
            edit_file(folder, finished.edit)
        except (OSError, ValueError) as error:
            note = cli.display(os.fsencode(str(error)))
        snapshot = queries.read(folder)
        pick = resolve(finished, snapshot, ())
        entry = next((e for e in snapshot.flat() if (e.section, e.path) == pick), None)
        diff = previews.preview(folder, snapshot, entry) if entry else None
        initial = replace(
            finished,
            edit=None,
            polling=False,
            snapshot=snapshot,
            diff=diff,
            cursors=replace(finished.cursors, files=pick),
            status=note,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--theme", choices=("terminal", "dark", "light"), default="dark")
    args = parser.parse_args()
    theme = {"terminal": Theme(), "dark": Theme.dark(), "light": Theme.light()}[args.theme]
    try:
        folder = cli.root(args.directory)
        session(folder, theme)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"gitstage: {str(exc)!r}", file=sys.stderr)
        return 1
    return 0
