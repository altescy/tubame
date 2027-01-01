"""Deterministic asynchronous child used by the headless and emulator tests."""

import asyncio
import sys
from dataclasses import dataclass, replace
from typing import assert_never

from tubame.builtin.effects import attempt
from tubame.builtin.layout import ForEach, VStack
from tubame.builtin.widgets import Button, TextField
from tubame.core import App, Command, Done, FullScreen, Inline, Text, Transition, View, none


@dataclass(frozen=True)
class Picker:
    query: str = ""
    revision: int = 0
    found: tuple[str, ...] = ()
    status: str = "Ready"
    choice: str = ""


@dataclass(frozen=True)
class Edited:
    text: str


@dataclass(frozen=True)
class Result:
    revision: int
    items: tuple[str, ...]
    status: str


@dataclass(frozen=True)
class Select:
    name: str


type ChildMsg = Edited | Result | Select


async def search(q: str) -> tuple[str, ...]:
    await asyncio.sleep(0)
    if q == "!":
        raise OSError("offline")
    return tuple(n for n in ("Elm", "Elixir", "Python") if q.casefold() in n.casefold())


def picker(m: Picker) -> View[ChildMsg]:
    return VStack(
        TextField("q", m.query, label="Find: ", on_change=Edited),
        Text(m.status),
        ForEach(m.found, key=str, content=lambda name: Button("row", name, on_press=Select(name))),
        Text(f"Selected: {m.choice}"),
    )


def child_update(m: Picker, msg: ChildMsg) -> tuple[Picker, Command[ChildMsg]]:
    match msg:
        case Edited(q):
            n = m.revision + 1
            return replace(m, query=q, revision=n, found=(), status="Pending"), attempt(
                lambda: search(q),
                catch=OSError,
                success=lambda items: Result(n, items, "Loaded"),
                failure=lambda exc: Result(n, (), str(exc)),
            )
        case Result(n, items, status):
            return (replace(m, found=items, status=status) if n == m.revision else m), none()
        case Select(name):
            return replace(m, choice=name), none()
        case _:
            assert_never(msg)


@dataclass(frozen=True)
class InPicker:
    msg: ChildMsg


@dataclass(frozen=True)
class Accept:
    pass


type Msg = InPicker | Accept


def view(m: Picker) -> View[Msg]:
    return VStack(picker(m).scope("picker").map(InPicker), Button("accept", "Accept", on_press=Accept()))


def update(m: Picker, msg: Msg) -> Transition[Picker, Msg]:
    match msg:
        case InPicker(child):
            state, command = child_update(m, child)
            return state, command.map(InPicker)
        case Accept():
            return Done(m)
        case _:
            assert_never(msg)


app = App(initial=Picker(), view=view, update=update)

if __name__ == "__main__":
    mode = FullScreen() if sys.argv[1] == "full" else Inline(max_height=5, keep=sys.argv[1] == "keep")
    print("Picked:", app.run(mode).choice)
