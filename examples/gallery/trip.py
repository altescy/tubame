"""Validate a route before accepting it. No booking or network access."""

import argparse
from dataclasses import dataclass, replace
from enum import Enum, auto

from tubame import (
    App,
    Button,
    ButtonVariant,
    Done,
    Field,
    Form,
    FullScreen,
    HStack,
    Inline,
    KeyCode,
    Palette,
    Text,
    TextField,
    Transition,
    View,
    none,
    request_focus,
)


@dataclass(frozen=True)
class Trip:
    origin: str = ""
    destination: str = ""
    attempted: bool = False
    accepted: bool = False


@dataclass(frozen=True)
class Origin:
    value: str


@dataclass(frozen=True)
class Destination:
    value: str


class Action(Enum):
    ACCEPT = auto()
    CANCEL = auto()


type Msg = Origin | Destination | Action


def errors(trip: Trip) -> dict[str, str]:
    """Return field messages in the order the user should address them."""
    start, end = trip.origin.strip(), trip.destination.strip()
    issues: dict[str, str] = {}
    if not start:
        issues["origin"] = "Enter a departure city."
    if not end:
        issues["destination"] = "Enter an arrival city."
    elif start.casefold() == end.casefold():
        issues["destination"] = "Choose a different city."
    return issues


def update(trip: Trip, msg: Msg) -> Transition[Trip, Msg]:
    match msg:
        case Origin(value):
            return replace(trip, origin=value), none()
        case Destination(value):
            return replace(trip, destination=value), none()
        case Action.CANCEL:
            return Done(trip)
        case Action.ACCEPT:
            if issues := errors(trip):
                return replace(trip, attempted=True), request_focus("trip", next(iter(issues)))
            return Done(Trip(trip.origin.strip(), trip.destination.strip(), accepted=True))


def view(trip: Trip) -> View[Msg]:
    issues = errors(trip) if trip.attempted else {}
    return Form(
        "trip",
        Text("Plan a route").bold().foreground(Palette.primary),
        Field(
            "From",
            TextField("origin", trip.origin, on_change=Origin),
            hint="Departure city",
            error=issues.get("origin"),
        ),
        Field(
            "To",
            TextField("destination", trip.destination, on_change=Destination),
            hint="Arrival city",
            error=issues.get("destination"),
        ),
        HStack(
            Button("accept", "Accept", on_press=Action.ACCEPT, variant=ButtonVariant.primary),
            Button("cancel", "Cancel", on_press=Action.CANCEL),
            gap=1,
        ),
        Text("Tab: move   Enter: accept   Esc: cancel").foreground(Palette.muted),
        on_submit=Action.ACCEPT,
    ).bind(KeyCode.ESCAPE, Action.CANCEL)


app = App[Trip, Msg](initial=Trip(), view=view, update=update)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    result = app.run(FullScreen(mouse=True) if parser.parse_args().full else Inline(keep=False))
    if result.accepted:
        print(f"Route: {result.origin} to {result.destination}")
