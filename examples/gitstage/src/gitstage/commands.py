"""Tubame commands: replaceable previews and serialized Git writes."""

import asyncio
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import assert_never

from tubame.builtin.effects import attempt
from tubame.core import Command, none

from gitstage.messages import Failed, Loaded, Msg, Opened, PreviewFailed, Result, Shown
from gitstage.model import Model, file_ident
from gitstage.repository import previews, queries
from gitstage.repository.records import Diff, Kind


def mutate(
    m: Model,
    change: Callable[[Path], str | None],
    follow: tuple[tuple[Kind, str], ...],
    summary: str,
) -> Result:
    """Keep the write and reload together, but distinguish their failures."""
    folder = m.folder

    def run() -> Loaded | Failed:
        note = change(folder) or summary
        try:
            snapshot = queries.read(folder)
        except OSError as error:
            return Failed(f"{note}; reload failed: {error}")
        return Loaded(snapshot, follow, note)

    return replace(m, busy=True, modal=None, status=""), attempt(
        lambda: asyncio.to_thread(run),
        key="mutate",
        catch=OSError,
        success=lambda result: result,
        failure=lambda error: Failed(str(error), retry=m.sheet),
    )


def show(m: Model) -> Command[Msg]:
    """Fetch the selected change; a newer selection replaces this job."""
    pick = m.pick
    if pick is None:
        return none()
    kind, ident = pick
    folder = m.folder

    def read_change() -> Diff:
        match kind:
            case "unstaged" | "staged" | "untracked":
                entry = m.snapshot.find(kind, ident)
                if entry is None:
                    raise OSError(f"{ident} is no longer in the index; reload")
                return previews.preview(folder, m.snapshot, entry)
            case "branch":
                branch = m.snapshot.branch_of(ident)
                if branch is None:
                    raise OSError(f"branch {ident} is gone; reload")
                return previews.patch(folder, "branch", ident, branch.sha)
            case "commit":
                return previews.patch(folder, "commit", ident, ident)
            case "stash":
                stash = m.snapshot.stash(int(ident)) if ident.isdigit() else None
                if stash is None:
                    raise OSError(f"stash@{{{ident}}} is gone; reload")
                return previews.stash_patch(folder, stash)
            case "file":
                sha = m.opened
                if sha is None or m.files is None:
                    raise OSError(f"{ident} is not in an opened commit; reload")
                file = next((item for item in m.files if file_ident(sha, item.path) == ident), None)
                if file is None:
                    raise OSError(f"{ident} is not in the opened commit; reload")
                return previews.file_patch(folder, ident, sha, file)
            case _:
                assert_never(kind)

    return attempt(
        lambda: asyncio.to_thread(read_change),
        key="diff",
        catch=OSError,
        success=lambda found: Shown(kind, ident, found),
        failure=lambda error: PreviewFailed(str(error), pick=pick),
    )


def listing_job(m: Model, sha: str) -> Command[Msg]:
    """Fetch one commit's files; a newer drill replaces this job."""
    folder = m.folder
    return attempt(
        lambda: asyncio.to_thread(previews.commit_files, folder, sha),
        key="files",
        catch=OSError,
        success=lambda found: Opened(sha, found),
        failure=lambda error: PreviewFailed(str(error), sha=sha),
    )


def refresh(m: Model, summary: str) -> Result:
    if m.busy:
        return m, none()
    folder = m.folder
    return replace(m, busy=True, status=""), attempt(
        lambda: asyncio.to_thread(queries.read, folder),
        key="refresh",
        catch=OSError,
        success=lambda fresh: Loaded(fresh, (), summary),
        failure=lambda error: Failed(str(error)),
    )
