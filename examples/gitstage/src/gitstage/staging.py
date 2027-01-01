"""File, hunk and line transitions. The Git adapter owns all byte-level edits."""

from dataclasses import replace

from tubame.core import none

from gitstage.commands import mutate
from gitstage.lines import Selection
from gitstage.messages import Result
from gitstage.model import FILES, MAIN, Confirm, Model, Pending, Review
from gitstage.repository import records, working_tree
from gitstage.repository.records import Kind


def follow(entry: records.Entry) -> tuple[tuple[Kind, str], ...]:
    """Where one entry reappears after its side of the index changes."""
    if entry.section == records.STAGED:
        return ((records.UNSTAGED, entry.path), (records.UNTRACKED, entry.path))
    return ((records.STAGED, entry.path),)


def entry_of(m: Model) -> records.Entry | None:
    """The index entry the current selection names, when it names one."""
    pick = m.pick
    if pick is None:
        return None
    kind, ident = pick
    if kind not in (records.STAGED, records.UNSTAGED, records.UNTRACKED):
        return None
    return m.snapshot.find(kind, ident)


def review(m: Model, delta: int = 0) -> Result:
    """Focus a single hunk. Its own scroll scope starts at the hunk header."""
    if m.tab != FILES or m.busy:
        return m, none()
    if m.diff is None:
        return replace(m, status="Wait for the change to load"), none()
    if m.diff.patch is None:
        return replace(m, status="No selectable hunks; Space toggles the file"), none()
    last = len(m.diff.patch.hunks) - 1
    index = min(last, max(0, (m.hunk or 0) + delta))
    return replace(m, panel=MAIN, review=Review(index), status=""), none()


def select_lines(m: Model, selection: Selection) -> Result:
    """Apply both mouse picks and keyboard moves through the same transition."""
    if m.busy or m.review is None:
        return m, none()
    return replace(m, review=replace(m.review, selection=selection), status=""), selection.focus()


def begin_lines(m: Model) -> Result:
    if m.hunk is None or m.diff is None or m.diff.patch is None:
        return m, none()
    visible = m.diff.patch.rows[m.hunk]
    changes = tuple(i for i, row in enumerate(visible) if m.diff.lines[row].startswith(("+", "-")))
    if not changes:
        return m, none()
    return select_lines(m, Selection(changes))


def toggle_hunk(m: Model, entry: records.Entry, index: int) -> Result:
    """Stay on this side while changes remain, then follow the file across."""
    if m.diff is None or m.diff.patch is None:
        return m, none()
    patch = m.diff.patch
    selected = m.selection.selected if m.selection else None
    target = "selected lines" if selected else f"hunk {index + 1}"
    verb = "Unstaged" if entry.section == records.STAGED else "Staged"
    return mutate(
        m,
        lambda folder: working_tree.apply_hunk(folder, entry, patch, index, selected),
        ((entry.section, entry.path), *follow(entry)),
        f"{verb} {target} of {entry.path}",
    )


def confirm_resolution(m: Model, entry: records.Entry) -> Result:
    if m.diff is None:
        return replace(m, status="Wait for the conflict preview"), none()
    if m.diff.conflict is None:
        return replace(m, status="Resolve this conflict outside Gitstage, then press r"), none()
    if m.diff.conflict.has_markers:
        return replace(m, status="Edit the conflict markers outside Gitstage, then press r"), none()
    confirm = Confirm(f"Stage {entry.path} as resolved?", Pending.RESOLVE, "Stage")
    return replace(m, confirm=confirm, status=""), none()


def toggle(m: Model) -> Result:
    """Stage one entry, or return a staged one to the working tree."""
    pick = m.pick
    entry = entry_of(m)
    if pick is None or entry is None or m.busy:
        return m, none()
    if entry.conflicted:
        return confirm_resolution(m, entry)
    if m.hunk is not None:
        return toggle_hunk(m, entry, m.hunk)
    staging = entry.section != records.STAGED
    apply = working_tree.stage if staging else working_tree.unstage
    summary = f"{'Staged' if staging else 'Unstaged'} {entry.path}"
    return mutate(m, lambda folder: apply(folder, entry), follow(entry), summary)


def stage_everything(m: Model) -> Result:
    """Stage or return the whole side the selection is on."""
    if m.busy:
        return m, none()
    entry = entry_of(m)
    items = m.snapshot.flat()
    if entry is None:
        if not items:
            return replace(m, status="Nothing to stage"), none()
        entry = items[0]
    staging = entry.section != records.STAGED
    apply = working_tree.stage_all if staging else working_tree.unstage_all
    summary = f"{'Staged' if staging else 'Unstaged'} everything"
    return mutate(m, lambda folder: apply(folder), follow(entry), summary)
