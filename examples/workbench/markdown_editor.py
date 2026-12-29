"""Edit Markdown with a live preview. File I/O belongs to the CLI boundary."""

import argparse
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import Never

from tubame import (
    App,
    Button,
    ButtonVariant,
    Child,
    Code,
    Color,
    Done,
    FullScreen,
    Grid,
    Group,
    HStack,
    Inline,
    Key,
    KeyCode,
    Markdown,
    Palette,
    Panel,
    Plan,
    Proposal,
    ScrollView,
    Spacer,
    Span,
    Style,
    Text,
    TextArea,
    Theme,
    Transition,
    View,
    none,
    request_focus,
    request_scroll,
)
from tubame.layout import Stack

SAMPLE = """# Release plan
- [x] Review **changes**
- [ ] Publish notes
```python
print("Ready")
```"""


@dataclass(frozen=True)
class Document:
    source: str = SAMPLE
    export: bool = False


@dataclass(frozen=True)
class Edit:
    source: str


class Action(Enum):
    EDIT = auto()
    UP = auto()
    DOWN = auto()
    EXPORT = auto()
    QUIT = auto()


type Msg = Edit | Action


def update(model: Document, msg: Msg) -> Transition[Document, Msg]:
    match msg:
        case Edit(source):
            return Document(source), none()
        case Action.EDIT:
            return model, request_focus("source")
        case Action.UP | Action.DOWN:
            delta = -5 if msg is Action.UP else 5
            return model, request_scroll("preview", by=delta)
        case Action.EXPORT:
            return Done(replace(model, export=True))
        case Action.QUIT:
            return Done(model)


def snippet(source: str, language: str) -> View[Never]:
    return Code(source, language=language, line_numbers=True, highlight_lines=(1,))


def panes(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Keep actions and the output destination visible when stacking the two panes."""
    wide = p.width is None or p.width >= 73
    return Stack("y", gap=1 if wide else 0)(p, children)


def view(model: Document, *, modified: bool = False, accept: str = "Accept") -> View[Msg]:
    focus = Style(foreground=Palette.primary, bold=True)
    editor = Panel(
        TextArea("source", model.source, on_change=Edit, height=7).expand(),
        title="Markdown",
        focused=Style(foreground=Palette.primary),
    )
    preview = ScrollView(Markdown(model.source, code_block=snippet), height=7, follow_focus=False).scope("preview")
    return (
        Group(
            panes,
            HStack(
                Text("Draft  /  Unsaved edits" if modified else "Draft")
                .bold()
                .foreground(Palette.warning if modified else Palette.primary),
                Spacer(),
                Text(f"{len(model.source.split())} words").foreground(Palette.muted),
            ),
            Grid(editor, Panel(preview.expand(), title="Live preview"), min_width=36, gap=1),
            HStack(
                Button("edit", "Edit", on_press=Action.EDIT).style(focused=focus),
                Button("accept", accept, on_press=Action.EXPORT, variant=ButtonVariant.primary)
                .style(focused=focus)
                .disabled(not model.source.strip(), style=Style(dim=True, foreground=Palette.muted)),
                Button("quit", "Close", on_press=Action.QUIT).style(focused=focus),
                gap=2,
            ),
            Text(
                Span("Ctrl-E", focus), " edit  ", Span("PgUp/Dn", focus), " preview  ", Span("Esc", focus), " quit"
            ).foreground(Palette.muted),
        )
        .bind(Key("e", ctrl=True), Action.EDIT)
        .bind(KeyCode.PAGE_UP, Action.UP)
        .bind(KeyCode.PAGE_DOWN, Action.DOWN)
        .bind(KeyCode.ESCAPE, Action.QUIT)
    )


def application(source: str = SAMPLE) -> App[Document, Msg]:
    return App(
        initial=Document(source),
        view=view,
        update=update,
        theme=Theme(primary=Color.cyan, selection=Color.magenta, on_selection=Color.white),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path)
    parser.add_argument("--output", type=Path, help="Write accepted Markdown to a new file")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    source = args.input.read_text(encoding="utf-8") if args.input else SAMPLE
    document = application(source).run(FullScreen(mouse=True) if args.full else Inline(keep=False))
    if document.export:
        if args.output:
            with args.output.open("x", encoding="utf-8") as output:
                output.write(document.source)
        else:
            print(f"Accepted {len(document.source)} code points (no output file requested).")
