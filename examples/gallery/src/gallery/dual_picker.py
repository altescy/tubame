"""Search two independent city lists. Type to search; Enter chooses the first match."""

import argparse
import asyncio
from dataclasses import dataclass, replace
from enum import Enum, auto

from tubame.builtin.effects import every
from tubame.builtin.layout import Grid, VStack
from tubame.builtin.widgets import Panel, TextField
from tubame.core import (
    App,
    Command,
    Done,
    FullScreen,
    Inline,
    Key,
    KeyCode,
    Palette,
    Scope,
    Subscription,
    Text,
    Transition,
    View,
    cancel,
    none,
    request_focus,
    task,
)


@dataclass(frozen=True)
class Picker:
    query: str = ""
    matches: tuple[str, ...] = ()
    elapsed: int = 0
    busy: bool = False
    choice: str = ""


@dataclass(frozen=True)
class Search:
    query: str


@dataclass(frozen=True)
class Found:
    matches: tuple[str, ...]


class Action(Enum):
    TICK = auto()
    CHOOSE = auto()


type Local = Search | Found | Action


async def find(query: str) -> Found:
    await asyncio.sleep(0.3)  # Simulate remote latency.
    cities = ("Kyoto", "Kobe", "London", "Lyon", "Madrid", "Manila", "Oslo", "Tokyo")
    return Found(tuple(city for city in cities if city.casefold().startswith(query.casefold())))


def edit(picker: Picker, msg: Local) -> tuple[Picker, Command[Local]]:
    match msg:
        case Search(query):
            if not query:
                return Picker(), cancel("load")
            return Picker(query, busy=True), task(lambda: find(query), key="load")
        case Found(matches):
            return replace(picker, matches=matches, busy=False), none()
        case Action.TICK:
            return replace(picker, elapsed=picker.elapsed + 1), none()
        case Action.CHOOSE:
            return (replace(picker, choice=picker.matches[0]) if picker.matches else picker), none()


def picker_view(picker: Picker) -> View[Local]:
    status = "Searching" + "." * (picker.elapsed % 4) if picker.busy else ", ".join(picker.matches)
    return VStack(
        TextField("query", picker.query, on_change=Search).bind(KeyCode.ENTER, Action.CHOOSE),
        Text(
            f"Selected: {picker.choice}"
            if picker.choice
            else status or ("No matches" if picker.query else "Type a prefix")
        ),
    )


@dataclass(frozen=True)
class InPane:
    name: str
    msg: Local


@dataclass(frozen=True)
class Pane:
    name: str
    picker: Picker | None = Picker()

    @property
    def scope(self) -> Scope[Local, InPane]:
        # Retained sources need the stable ID, never this snapshot of the picker.
        name = self.name
        return Scope(name, lambda msg: InPane(name, msg))


class Window(Enum):
    REVERSE = auto()
    TOGGLE = auto()
    QUIT = auto()


type Model = tuple[Pane, ...]
type Msg = InPane | Window


def update(model: Model, msg: Msg) -> Transition[Model, Msg]:
    if msg is Window.QUIT:
        return Done(model)
    if msg is Window.REVERSE:
        return model[::-1], none()
    if msg is Window.TOGGLE:
        pane = next(p for p in model if p.name == "Origin")
        changed = replace(pane, picker=Picker() if pane.picker is None else None)
        pending = pane.scope.cancel_jobs() if changed.picker is None else pane.scope(request_focus("query"))
    else:
        pane = next(p for p in model if p.name == msg.name)
        if pane.picker is None:
            return model, none()
        picker, cmd = edit(pane.picker, msg.msg)
        changed = replace(pane, picker=picker)
        pending = pane.scope(cmd)
    return tuple(changed if p.name == pane.name else p for p in model), pending


def subscriptions(model: Model) -> tuple[Subscription[Msg], ...]:
    return tuple(p.scope(every("tick", 0.1, Action.TICK)) for p in model if p.picker is not None and p.picker.busy)


def view(model: Model) -> View[Msg]:
    panes = tuple(Panel(p.scope(picker_view(p.picker)).expand(), title=p.name) for p in model if p.picker is not None)
    return (
        VStack(
            Grid(*panes, min_width=30, gap=1),
            Text("Tab: move  Enter: pick  Esc: quit").foreground(Palette.primary),
            Text("Ctrl-R: swap  Ctrl-T: toggle Origin").foreground(Palette.muted),
        )
        .bind(Key("r", ctrl=True), Window.REVERSE)
        .bind(Key("t", ctrl=True), Window.TOGGLE)
        .bind(KeyCode.ESCAPE, Window.QUIT)
    )


app = App[Model, Msg](
    initial=(Pane("Origin"), Pane("Destination")), view=view, update=update, subscriptions=subscriptions
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    app.run(FullScreen(mouse=True) if parser.parse_args().full else Inline(keep=False))
