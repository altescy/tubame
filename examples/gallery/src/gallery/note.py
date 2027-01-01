"""Edit a scratch note, review it and confirm clearing it."""

import argparse
from dataclasses import dataclass, replace
from enum import Enum, auto

from tubame.builtin.layout import VStack, ZStack
from tubame.builtin.widgets import Alert, Button, ButtonVariant, Dialog, Panel, TextArea
from tubame.core import (
    App,
    Done,
    FullScreen,
    Inline,
    Key,
    KeyCode,
    Palette,
    Text,
    Transition,
    View,
    none,
    request_focus,
)


class Page(Enum):
    EDIT = auto()
    REVIEW = auto()
    CONFIRM = auto()


@dataclass(frozen=True)
class Note:
    text: str = ""
    page: Page = Page.EDIT


@dataclass(frozen=True)
class Edit:
    text: str


class Action(Enum):
    WRITE = auto()
    CLEAR = auto()
    QUIT = auto()


type Msg = Edit | Action | Page


def update(note: Note, msg: Msg) -> Transition[Note, Msg]:
    match msg:
        case Edit(value):
            return replace(note, text=value), none()
        case Page():
            return replace(note, page=msg), none()
        case Action.WRITE:
            return replace(note, page=Page.EDIT), request_focus("body").scope("note")
        case Action.CLEAR:
            return Note(), request_focus("body").scope("note")
        case Action.QUIT:
            return Done(note)


def view(note: Note) -> View[Msg]:
    empty = not note.text.strip()
    editor = (
        VStack(
            Panel(TextArea("body", note.text, on_change=Edit, height=4).frame(width=22), title="Scratch note"),
            Button("review", "Review" if not empty else "Review (empty)", on_press=Page.REVIEW).disabled(empty),
            Button("quit", "Quit", on_press=Action.QUIT),
            Text("Tab: move   Ctrl-E: edit   Esc: quit").foreground(Palette.muted),
        )
        .scope("note")
        .bind(Key("e", ctrl=True), Action.WRITE)
        .bind(KeyCode.ESCAPE, Action.QUIT)
    )
    if note.page is Page.EDIT:
        return editor
    review = Dialog(
        "review",
        VStack(
            Text(f"{len(note.text)} characters"),
            Button("write", "Edit", on_press=Action.WRITE),
            Button("clear", "Clear", on_press=Page.CONFIRM),
        ),
        title="Review note",
        on_dismiss=Page.EDIT,
    )
    if note.page is Page.REVIEW:
        return ZStack(editor, review)
    confirm = Alert(
        "confirm",
        "Clear this note?",
        title="Confirm",
        confirm_variant=ButtonVariant.danger,
        confirm_label="Clear",
        on_confirm=Action.CLEAR,
        on_cancel=Page.REVIEW,
    )
    return ZStack(editor, review, confirm)


app = App(initial=Note(), view=view, update=update, initial_focus=("note", "body"))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    app.run(FullScreen(mouse=True) if parser.parse_args().full else Inline(keep=False))
