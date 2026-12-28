"""A keyboard-driven checklist with expandable notes and stable focus."""

from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Never, assert_never

from tubame import (
    App,
    Done,
    FocusGroup,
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


def view(model: Model) -> View[Msg]:
    def display(task: Task, active: bool) -> View[Never]:
        mark = "x" if task.id in model.checked else " "
        label = Text(f"{'>' if active else ' '} [{mark}] {task.title}")
        if task.id in model.expanded:
            return VStack(label, Text("      " + task.note).dim()).expand()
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
    return (
        VStack(
            Text(f"Release checklist: {len(model.checked)}/{len(model.tasks)}").bold(),
            FocusGroup("tasks", ScrollView(rows, height=5)),
            Text("Up/Down: move   Space: check   Left/Right: notes   r: reverse   q: finish").dim(),
        )
        .bind(Key("r"), Action.REVERSE)
        .bind(Key("q"), Action.FINISH)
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
    result = app.run(Inline(keep=False))
    print(f"Completed {len(result.checked)} of {len(result.tasks)} tasks.")
