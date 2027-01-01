"""Translate the selected row and confirmed actions into repository commands."""

from dataclasses import replace
from typing import assert_never

from tubame.core import none, request_scroll

from gitstage import staging
from gitstage.commands import mutate
from gitstage.dialogs import merge, rebase, tree
from gitstage.dialogs.merge import Resolve
from gitstage.messages import Result
from gitstage.model import Confirm, Model, Pending
from gitstage.navigation import select_entry
from gitstage.repository import cli, operations, records, working_tree
from gitstage.repository.conflicts import Choice


def activate(m: Model) -> Result:
    """Space runs the current tab's primary action."""
    pick = m.pick
    if pick is None or m.busy:
        return m, none()
    match m.tab:
        case "files":
            return staging.toggle(m)
        case "branches":
            branch = m.snapshot.branch_of(pick[1]) if pick[0] == "branch" else None
            if branch is None:
                return m, none()
            if branch.current:
                return replace(m, status=f"Already on {branch.name}"), none()
            return mutate(
                m,
                lambda folder: operations.checkout(folder, branch),
                (("branch", branch.name),),
                f"Checked out {branch.name}",
            )
        case "commits":
            if pick[0] == "commit":
                return replace(m, confirm=Confirm(f"Soft reset to {pick[1]}?", Pending.RESET, "Reset")), none()
            return m, none()
        case "stash":
            stash = m.snapshot.stash(int(pick[1])) if pick[0] == "stash" and pick[1].isdigit() else None
            if stash is None:
                return m, none()
            return mutate(m, lambda folder: operations.pop_stash(folder, stash), (), f"Popped stash@{{{stash.index}}}")
        case _:
            assert_never(m.tab)


def discard(m: Model) -> Result:
    """Ask before deleting a branch or dropping a stash."""
    pick = m.pick
    if pick is None or m.busy or m.sheet is not None or m.confirm is not None:
        return m, none()
    confirm: Confirm
    match m.tab, pick:
        case ("branches", ("branch", name)):
            confirm = Confirm(f"Delete branch {name}?", Pending.DELETE_BRANCH, "Delete")
        case ("stash", ("stash", index)):
            confirm = Confirm(f"Drop stash@{{{index}}}?", Pending.DROP_STASH, "Drop")
        case _:
            return m, none()
    return replace(m, confirm=confirm), none()


def edit_conflict(m: Model, msg: merge.Input) -> Result:
    """Keep the editor local; only explicit confirmation can start a Git job."""
    if m.busy or m.diff is None or m.diff.conflict is None:
        return m, none()
    conflict = m.diff.conflict
    editor = m.resolution
    if msg is Resolve.OPEN:
        if not conflict.blocks:
            return replace(m, status="Edit this conflict externally, then press r"), none()
        editor = merge.Editor((None,) * len(conflict.blocks))
    elif editor is None:
        return m, none()
    elif isinstance(msg, Choice):
        editor = editor.choose(msg)
    elif msg is Resolve.BACK:
        editor = replace(editor, preview=None) if editor.preview is not None else None
    elif msg is Resolve.REVIEW:
        if editor.preview is not None:
            question = f"Replace {m.diff.name} with this result and stage it?"
            return replace(m, confirm=Confirm(question, Pending.SAVE_RESOLUTION, "Save and stage")), none()
        editor = editor.review(conflict, m.diff.lines)
    elif msg in (Resolve.UP, Resolve.DOWN):
        return m, request_scroll("resolve", editor.scope, by=1 if msg is Resolve.DOWN else -1)
    else:
        editor = editor.move(1 if msg is Resolve.NEXT else -1)
    return replace(m, modal=editor, status=""), none()


def browse(m: Model, event: tree.Input) -> Result:
    browser = m.modal
    if not isinstance(browser, tree.Browser) or m.busy:
        return m, none()
    if event is None:
        return replace(m, modal=None), none()
    if isinstance(event, tree.Toggle):
        return replace(m, modal=tree.toggle(browser, event)), none()
    target = event.target
    if isinstance(target, records.Entry):
        return select_entry(replace(m, modal=None), (target.section, target.path))
    paths = working_tree.directory_changes(m.snapshot, target)
    if not paths or m.snapshot.conflicts:
        reason = "Resolve conflicts first" if m.snapshot.conflicts else "Already staged"
        return replace(m, modal=None, status=reason), none()
    question = f"Stage {len(paths)} working changes under {cli.display(target)}/?"
    return replace(
        m, modal=replace(browser, directory=target), confirm=Confirm(question, Pending.DIRECTORY, "Stage")
    ), none()


def proceed(m: Model) -> Result:
    """Run the confirmed operation on the current selection."""
    pick = m.pick
    confirm = m.confirm
    if (
        confirm is not None
        and not m.busy
        and confirm.pending in (Pending.REBASE, Pending.REWORD, Pending.CONTINUE, Pending.ABORT)
    ):
        return rebase.proceed(replace(m, confirm=None), confirm.pending)
    if pick is None or confirm is None:
        return replace(m, confirm=None) if confirm is not None else m, none()
    if m.busy:
        return m, none()
    kind, ident = pick
    base = replace(m, confirm=None, status="")
    if confirm.pending is Pending.DIRECTORY and isinstance(m.modal, tree.Browser):
        directory = m.modal.directory
        if directory is None:
            return base, none()
        entries = working_tree.directory_changes(m.snapshot, directory)
        return mutate(
            base, lambda folder: working_tree.stage_directory(folder, directory, entries), (), "Staged directory"
        )
    if confirm.pending is Pending.SAVE_RESOLUTION and m.resolution is not None:
        entry = staging.entry_of(m)
        conflict = m.diff.conflict if m.diff else None
        if not entry or not conflict or m.resolution.preview is None:
            return base, none()
        choices = tuple(choice for choice in m.resolution.choices if choice is not None)
        return mutate(
            replace(base, modal=None),
            lambda folder: working_tree.resolve_blocks(folder, entry, conflict, choices),
            ((records.STAGED, entry.path),),
            f"Resolved {entry.path}",
        )
    if confirm.pending is Pending.RESOLVE:
        entry = staging.entry_of(m)
        conflict = m.diff.conflict if m.diff else None
        if not entry or not entry.conflicted or not conflict:
            return base, none()
        return mutate(
            base,
            lambda folder: working_tree.mark_resolved(folder, entry, conflict),
            ((records.STAGED, entry.path),),
            f"Resolved {entry.path}",
        )
    if confirm.pending is Pending.DELETE_BRANCH and kind == "branch":
        branch = m.snapshot.branch_of(ident)
        if branch is None:
            return base, none()
        return mutate(base, lambda folder: operations.delete_branch(folder, branch), (), f"Deleted {ident}")
    if confirm.pending is Pending.DROP_STASH and kind == "stash":
        stash = m.snapshot.stash(int(ident)) if ident.isdigit() else None
        if stash is None:
            return base, none()
        return mutate(base, lambda folder: operations.drop_stash(folder, stash), (), f"Dropped stash@{{{ident}}}")
    if confirm.pending is Pending.RESET and kind == "commit":
        return mutate(base, lambda folder: operations.soft_reset(folder, ident), (), f"Reset to {ident}")
    return base, none()


def fetch(m: Model) -> Result:
    """Update every remote's tracking branches."""
    if m.busy:
        return m, none()
    return mutate(m, operations.fetch, (), "Fetched")


def pull(m: Model) -> Result:
    """Fast-forward the current branch to its upstream."""
    if m.busy:
        return m, none()
    if not m.snapshot.upstream:
        return replace(m, status="The branch has no upstream to pull"), none()
    return mutate(m, operations.pull, (), f"Pulled into {m.snapshot.branch}")


def push(m: Model) -> Result:
    """Publish the current branch, creating its upstream when it has none."""
    if m.busy:
        return m, none()
    branch = next((item for item in m.snapshot.branches if item.current), None)
    if branch is None:
        return replace(m, status="No branch to push"), none()
    summary = f"Pushed {branch.name}" if branch.upstream else f"Pushed {branch.name} to a new upstream"
    return mutate(m, lambda folder: operations.push(folder, branch), (), summary)
