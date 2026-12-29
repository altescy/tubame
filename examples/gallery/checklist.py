"""A keyboard-driven checklist with expandable notes and stable focus."""

import argparse
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Never, assert_never

from tubame import (
    App,
    ControlState,
    Done,
    FocusGroup,
    FullScreen,
    Inline,
    Key,
    KeyCode,
    PressableRows,
    ScrollView,
    Text,
    Transition,
    View,
    VStack,
    none,
)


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


@dataclass(frozen=True, slots=True)
class Toggle:
    id: str


@dataclass(frozen=True, slots=True)
class Details:
    id: str
    show: bool


class Action(Enum):
    REVERSE = auto()
    FINISH = auto()


type Msg = Toggle | Details | Action


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Toggle(id):
            return replace(model, checked=model.checked ^ {id}), none()
        case Details(id, show):
            expanded = model.expanded | {id} if show else model.expanded - {id}
            return replace(model, expanded=expanded), none()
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
            return VStack(label, Text(control.theme.marker(False) + "  " + task.note).dim()).expand()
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


def view(model: Model) -> View[Msg]:
    return (
        VStack(
            Text(f"Release checklist: {len(model.checked)}/{len(model.tasks)}").bold(),
            task_rows(model),
            Text("Up/Down: move   Space: check   Left/Right: notes   r: reverse   q: finish").dim(),
        )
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
