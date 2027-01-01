"""Commit, branch and stash forms and submission rules."""

from dataclasses import replace

from tubame.builtin.layout import HStack, VStack
from tubame.builtin.widgets import Button, ButtonVariant, Dialog, Field, TextArea, TextField
from tubame.core import KeyCode, View, none, request_focus

from gitstage.commands import mutate
from gitstage.messages import Action, Description, Msg, Name, Result, Summary
from gitstage.model import COMMITS, Model, Sheet
from gitstage.repository import operations


def composer(m: Model) -> View[Msg]:
    """A lazygit-style commit sheet: summary first, description after."""
    body = VStack(
        Field(
            "Summary",
            TextField("summary", m.summary, on_change=Summary).bind(KeyCode.ENTER, Action.SUBMIT, priority=True),
        ),
        Field("Description", TextArea("description", m.description, on_change=Description, height=4).expand()),
        HStack(
            Button("confirm", "Commit", on_press=Action.SUBMIT, variant=ButtonVariant.primary).disabled(m.busy),
            Button("cancel", "Cancel", on_press=Action.CLOSE),
            gap=1,
        ),
        gap=1,
    ).frame(min_width=44, max_width=72)
    return Dialog("commit", body, title="Commit message", on_dismiss=Action.CLOSE, padding=1)


def name_sheet(m: Model) -> View[Msg]:
    """Both name prompts share the same focus path below their dialog."""
    if m.sheet is Sheet.REWORD:
        scope_name, title, submit = "create", "Reword latest commit", "Review"
    elif m.sheet is Sheet.BRANCH:
        scope_name, title, submit = "create", "New branch", "Create"
        if m.tab == COMMITS and m.pick:
            title = f"New branch at {m.pick[1]} (stay on current branch)"
    else:
        scope_name, title, submit = "stash", "New stash", "Stash"
    body = VStack(
        Field(
            "Subject" if m.sheet is Sheet.REWORD else "Name",
            TextField("name", m.name, on_change=Name).bind(KeyCode.ENTER, Action.CREATE, priority=True),
        ),
        HStack(
            Button("create", submit, on_press=Action.CREATE, variant=ButtonVariant.primary).disabled(m.busy),
            Button("cancel", "Cancel", on_press=Action.CLOSE),
            gap=1,
        ),
        gap=1,
    ).frame(min_width=40, max_width=60)
    return Dialog(scope_name, body, title=title, on_dismiss=Action.CLOSE, padding=1)


def message(m: Model) -> str:
    """One commit text: a summary, then an optional description."""
    description = m.description.strip()
    return f"{m.summary.strip()}\n\n{description}" if description else m.summary.strip()


def submit(m: Model) -> Result:
    """Commit the staged side from the sheet's summary and description."""
    if m.busy:
        return m, none()
    if not m.summary.strip():
        return replace(m, status="Write a summary first"), request_focus("commit", "summary")
    if not m.snapshot.staged:
        return replace(m, modal=None, summary="", description="", status="Nothing staged to commit"), none()
    text = message(m)
    return mutate(m, lambda folder: operations.commit(folder, text), (), "Committed")


def create(m: Model) -> Result:
    """Only switch branches when the user started in the Branches panel."""
    text = m.name.strip()
    if m.busy:
        return m, none()
    if not text:
        return replace(m, status="Write a branch name first"), request_focus("create", "name")
    if m.tab == COMMITS:
        if m.pick is None or m.pick[0] != "commit":
            return m, none()
        sha = m.pick[1]
        return mutate(m, lambda folder: operations.branch_at(folder, text, sha), (), f"Created {text} at {sha}")
    summary = f"Created {text}"
    return mutate(
        m,
        lambda folder: operations.create_branch(folder, text),
        (("branch", text),),
        summary,
    )


def stash(m: Model) -> Result:
    """Stash every change, tracked or new, under one name."""
    text = m.name.strip()
    if m.busy:
        return m, none()
    if not text:
        return replace(m, status="Write a stash name first"), request_focus("stash", "name")
    summary = f"Stashed {text}"
    return mutate(
        m,
        lambda folder: operations.push_stash(folder, text),
        (("stash", "0"),),
        summary,
    )
