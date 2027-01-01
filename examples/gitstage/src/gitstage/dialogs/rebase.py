"""Interactive history editor. A plan is inert until the user confirms it."""

from dataclasses import replace
from typing import Never

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Dialog
from tubame.core import (
    ControlState,
    KeyCode,
    Palette,
    PressableRows,
    ScrollView,
    Span,
    Style,
    Text,
    View,
    none,
    request_focus,
)

from gitstage.commands import mutate
from gitstage.messages import History, Jump, Msg, Result
from gitstage.model import Confirm, Model, Pending, Sheet
from gitstage.repository import history, operations


def dialog(plan: history.Plan) -> View[Msg]:
    def content(index: int, _: ControlState) -> View[Never]:
        step = plan.steps[index]
        color = Palette.warning if step.fixup else Palette.success
        return (
            Text(
                Span(f" {step.action:<6}", Style(foreground=color, bold=True)),
                Span(f"{step.commit.sha}  {step.commit.subject}"),
            )
            .style(Style(reverse=index == plan.cursor))
            .frame(height=1)
            .expand()
        )

    rows = PressableRows(range(len(plan.steps)), key=lambda i: plan.steps[i].commit.oid, content=content, on_press=Jump)
    body: View[Msg] = VStack(
        Text("Oldest first · fixup folds into the previous commit"),
        ScrollView(rows, height=7).scope("steps"),
        Text(plan.error or "Enter to review and apply").foreground(Palette.warning if plan.error else Palette.success),
        Text("j/k select   J/K move   f fixup   Esc cancel"),
    ).frame(min_width=46, max_width=80)
    keys: dict[str | KeyCode, History] = {
        "j": History.DOWN,
        "k": History.UP,
        KeyCode.DOWN: History.DOWN,
        KeyCode.UP: History.UP,
        "J": History.LATER,
        "K": History.EARLIER,
        "f": History.FIXUP,
        KeyCode.ENTER: History.RUN,
    }
    for key, msg in keys.items():
        body = body.bind(key, msg, priority=True)
    return Dialog("rebase", body, title=f"Interactive rebase · {plan.branch}", on_dismiss=History.CANCEL, padding=1)


def update(m: Model, msg: History | Jump) -> Result:
    if m.busy:
        return m, none()
    if msg in (History.CONTINUE, History.ABORT) and m.snapshot.rebase:
        if msg is History.ABORT:
            question = "Abort rebase? Tracked changes made during the rebase will be lost."
            return replace(m, confirm=Confirm(question, Pending.ABORT, "Abort rebase")), none()
        if m.snapshot.conflicts:
            return replace(m, status="Resolve and stage all conflicts first"), none()
        question = "Continue the rebase with the staged changes?"
        return replace(m, confirm=Confirm(question, Pending.CONTINUE, "Continue")), none()
    plan = m.plan
    if msg in (History.PLAN, History.REWORD):
        if not m.pick or m.pick[0] != "commit":
            return m, none()
        if m.snapshot.changed_count or m.snapshot.rebase:
            return replace(m, status="Finish pending work and clean the working tree first"), none()
        if msg is History.REWORD:
            tip = m.snapshot.commits[0]
            return replace(m, modal=Sheet.REWORD, name=tip.subject, status=""), request_focus("create", "name")
        plan = history.Plan.start(m.snapshot, m.pick[1])
        if len(plan.steps) < 2:
            return replace(m, status="Select an older commit to include at least two commits"), none()
    elif plan is None:
        return m, none()
    elif msg is History.CANCEL:
        return replace(m, modal=None), none()
    elif msg is History.RUN:
        if plan.error:
            return m, none()
        question = f"Rewrite {len(plan.steps)} commits on {plan.branch}? Fixups discard their messages."
        return replace(m, confirm=Confirm(question, Pending.REBASE, "Rebase")), none()
    elif msg is History.FIXUP:
        plan = plan.toggle()
    elif isinstance(msg, Jump):
        plan = replace(plan, cursor=msg.index)
    else:
        delta = -1 if msg in (History.UP, History.EARLIER) else 1
        plan = plan.move(delta, reorder=msg in (History.EARLIER, History.LATER))
    return replace(m, modal=plan, status=""), request_focus("rebase", "steps", plan.steps[plan.cursor].commit.oid)


def confirm_subject(m: Model) -> Result:
    if not m.name.strip() or m.name.strip() == m.snapshot.commits[0].subject:
        return replace(m, status="Enter a different subject"), request_focus("create", "name")
    return replace(m, confirm=Confirm("Rewrite the latest commit subject?", Pending.REWORD, "Reword")), none()


def proceed(m: Model, pending: Pending) -> Result:
    plan = m.plan
    paused = m.snapshot.rebase
    if pending is Pending.REBASE and plan:
        return mutate(replace(m, modal=None), lambda folder: history.apply(folder, plan), (), "Rebased")
    if pending is Pending.REWORD and m.sheet is Sheet.REWORD:
        tip = m.snapshot.commits[0]
        return mutate(m, lambda folder: history.reword(folder, m.snapshot.branch, tip, m.name.strip()), (), "Reworded")
    if pending in (Pending.ABORT, Pending.CONTINUE) and paused:
        abort = pending is Pending.ABORT
        return mutate(m, lambda folder: operations.resume_rebase(folder, paused, abort=abort), (), "Rebase updated")
    return m, none()
