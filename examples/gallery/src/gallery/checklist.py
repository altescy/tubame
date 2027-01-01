"""A keyboard-driven checklist with expandable notes and stable focus."""

import argparse
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Never, assert_never

from tubame.core import (
    App,
    ControlState,
    Done,
    EditableText,
    FocusGroup,
    FullScreen,
    Group,
    Inline,
    Key,
    KeyCode,
    Pressable,
    PressableRows,
    ScrollView,
    Style,
    Text,
    Transition,
    View,
    none,
    request_focus,
)
from tubame.core.layout import Stack


@dataclass(frozen=True, slots=True)
class Task:
    id: str
    title: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class Model:
    tasks: tuple[Task, ...]
    checked: frozenset[str] = frozenset()
    expanded: frozenset[str] = frozenset()
    draft: str | None = None


@dataclass(frozen=True, slots=True)
class Toggle:
    id: str


@dataclass(frozen=True, slots=True)
class Details:
    id: str
    show: bool


@dataclass(frozen=True, slots=True)
class Draft:
    title: str


class Action(Enum):
    ADD = auto()
    SAVE = auto()
    CANCEL = auto()
    REVERSE = auto()
    FINISH = auto()


type Msg = Toggle | Details | Draft | Action


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Toggle(id):
            return replace(model, checked=model.checked ^ {id}), none()
        case Details(id, show):
            expanded = model.expanded | {id} if show else model.expanded - {id}
            return replace(model, expanded=expanded), none()
        case Action.ADD:
            return replace(model, draft=""), none()
        case Draft(title):
            return replace(model, draft=title), none()
        case Action.CANCEL:
            return replace(model, draft=None), none()
        case Action.SAVE:
            title = (model.draft or "").strip()
            if not title:
                return model, request_focus("add", "title")
            task = Task(f"new-{len(model.tasks)}", title)
            return replace(model, tasks=(*model.tasks, task), draft=None), request_focus("tasks", task.id)
        case Action.REVERSE:
            return replace(model, tasks=model.tasks[::-1]), none()
        case Action.FINISH:
            return Done(model)
        case _:
            assert_never(msg)


def task_rows(model: Model) -> View[Toggle | Details]:
    """Emit local actions while the parent owns task state and global shortcuts."""

    def display(task: Task, control: ControlState) -> View[Never]:
        marks = control.theme.symbols
        mark = marks.checked if task.id in model.checked else marks.unchecked
        label = Text(control.theme.marker(control.focused) + f"{mark} {task.title}")
        if task.id in model.expanded:
            return Group(Stack("y"), label, Text(control.theme.marker(False) + "  " + task.note).dim()).expand()
        return label.expand()

    def shortcuts(task: Task) -> dict[Key, Details]:
        if not task.note:
            return {}
        return {Key(KeyCode.RIGHT): Details(task.id, True), Key(KeyCode.LEFT): Details(task.id, False)}

    rows = PressableRows(
        model.tasks,
        key=lambda task: task.id,
        content=display,
        on_press=lambda task: Toggle(task.id),
        bindings=shortcuts,
    )
    return FocusGroup("tasks", ScrollView(rows, height=5))


def task_editor(draft: str) -> View[Draft | Action]:
    """Pair a plain editor with a button that shows focus even without color."""
    field = EditableText("title", draft, label="Task: ", on_change=Draft)
    save = Pressable(
        "save",
        lambda state: Text("[ Add ]" if state.focused else "  Add  ").bold(),
        on_press=Action.SAVE,
    ).disabled(not draft.strip())
    return (
        Group(Stack("x", gap=1), field.style(focused=Style(bold=True)), save)
        .bind(KeyCode.ENTER, Action.SAVE)
        .bind(KeyCode.ESCAPE, Action.CANCEL)
    )


def view(model: Model) -> View[Msg]:
    title = Text(f"Release checklist: {len(model.checked)}/{len(model.tasks)}").bold()
    if model.draft is not None:
        return FocusGroup(
            "add",
            Group(Stack("y"), title, task_editor(model.draft), Text("Enter: add   Esc: cancel").dim()),
            modal=True,
        )
    return (
        Group(
            Stack("y"),
            title,
            task_rows(model),
            Text("Up/Down: move   Space: check   ←/→: notes   a: add   r: reverse   q: finish").dim(),
        )
        .bind("a", Action.ADD)
        .bind("r", Action.REVERSE)
        .bind("q", Action.FINISH)
        .bind(KeyCode.ESCAPE, Action.FINISH)
    )


app = App(
    initial=Model(
        (
            Task("tests", "Run tests", "Check all supported Python versions on macOS and Linux."),
            Task("docs", "Check links"),
            Task("types", "Run the type checker"),
            Task("build", "Build distributions", "Verify the wheel and source distribution contain the same package."),
            Task("install", "Test a clean installation"),
            Task("notes", "Review release notes"),
        )
    ),
    view=view,
    update=update,
)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="use the alternate screen with mouse input")
    result = app.run(FullScreen(mouse=True) if parser.parse_args().full else Inline(keep=False))
    print(f"Completed {len(result.checked)} of {len(result.tasks)} tasks.")
