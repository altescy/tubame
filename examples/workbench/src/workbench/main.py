"""Find a document, explore its records and write a Markdown report."""

import argparse
import csv
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import Never

from tubame import (
    Alert,
    App,
    Badge,
    Button,
    ButtonVariant,
    Done,
    FocusGroup,
    FullScreen,
    HStack,
    Inline,
    Key,
    KeyCode,
    ListView,
    Palette,
    Panel,
    Rule,
    Scope,
    Spacer,
    Style,
    Text,
    TextField,
    Theme,
    Transition,
    View,
    VStack,
    ZStack,
    none,
)

from . import csv_viewer as table
from . import file_picker as files
from . import markdown_editor as draft
from . import outline
from .ui import heading, shortcuts


@dataclass(frozen=True)
class Browser:
    catalog: files.Catalog
    query: str = ""
    selected: Path | None = None
    error: str = ""


type Msg = str | Path | None


def update(m: Browser, msg: Msg) -> Transition[Browser, Msg]:
    if isinstance(msg, str):
        return replace(m, query=msg, error=""), none()
    return Done(replace(m, selected=msg))


def view(m: Browser) -> View[Msg]:
    term = m.query.casefold()
    found = [name for name in m.catalog.names if term in name.casefold()]
    first = m.catalog.root / found[0] if found else None
    query = TextField("query", m.query, label="Find: ", on_change=str)
    if first is not None:
        query = query.bind(KeyCode.ENTER, first)

    def document(name: str) -> View[Never]:
        csv_file = name.lower().endswith(".csv")
        color = Palette.primary if csv_file else Palette.secondary
        return HStack(
            Text("CSV" if csv_file else "MD ").bold().foreground(color),
            Text(files.label(name)).frame(height=1).expand(),
            Text("Explore rows" if csv_file else "Edit draft").foreground(Palette.muted),
            gap=2,
        )

    total = len(m.catalog.names)
    detail = f"{len(found)} / {total} files"
    empty = "No matches. Ctrl-L clears the filter." if total else "No CSV or Markdown files in this folder."
    listing = ListView(
        "files",
        found,
        key=str,
        content=document,
        on_select=lambda name: m.catalog.root / name,
        height=min(9, len(found)) if found else None,
        empty=Text(empty).foreground(Palette.warning),
    )
    notices: list[View[Never]] = []
    if m.error:
        notices.append(Text(m.error).foreground(Palette.error))
    if m.catalog.truncated:
        notices.append(Text("Scan limit reached. Try a smaller folder.").foreground(Palette.warning))
    if m.catalog.inaccessible:
        notices.append(Text(f"{m.catalog.inaccessible} inaccessible directories").foreground(Palette.warning))
    return (
        VStack(
            heading("WORKBENCH", "Open a document", detail),
            Rule(),
            Text(""),
            Panel(
                VStack(
                    query.style(focused=Style(foreground=Palette.primary, bold=True)),
                    Rule(),
                    listing.expand(),
                ),
                title=files.label(m.catalog.root.name or "/"),
                focused=Style(foreground=Palette.primary),
                padding=1,
            ),
            *notices,
            Text(""),
            HStack(
                Button(
                    "open",
                    "Open first match",
                    variant=ButtonVariant.primary,
                    on_press=first,
                ).disabled(not found),
                Button("clear", "Clear filter", on_press="").disabled(not m.query),
                gap=1,
            ),
            Text(""),
            shortcuts(("Enter", "open"), ("Tab", "files"), ("Ctrl-L", "clear"), ("Esc", "quit")),
        )
        .bind(Key("l", ctrl=True), "", priority=True)
        .bind(KeyCode.ESCAPE, None)
    )


def browser(root: Path) -> App[Browser, Msg]:
    catalog = files.scan(root, hidden=False, limit=10000)
    names = tuple(name for name in catalog.names if Path(name).suffix.lower() in {".md", ".markdown", ".csv"})
    return App(initial=Browser(replace(catalog, names=names)), view=view, update=update)


def report(name: str, m: table.Model) -> str:
    lines = [f"# {files.label(name)}", f"Filter: {m.query or 'all'}"]
    for row in table.visible(m):
        lines.extend(("", f"## Record {row.number}"))
        lines.extend(f"- **{key}**: {value}" for key, value in zip(m.names, row.cells, strict=True))
    return "\n".join(lines) + "\n"


def theme_for(mode: FullScreen | Inline) -> Theme:
    return Theme.dark() if isinstance(mode, FullScreen) else Theme()


def open_document(path: Path, mode: FullScreen | Inline) -> str | None:
    with path.open(encoding="utf-8-sig", newline="") as source:
        if path.suffix.lower() != ".csv":
            return source.read().replace("\r\n", "\n").replace("\r", "\n")
        app = table.application(source)

    def review(m: table.Model) -> View[table.Msg]:
        return table.view(m, report=True)

    result = replace(app, view=review, theme=theme_for(mode)).run(mode)
    return report(path.name, result) if result.export else None


def choose_document(path: Path, mode: FullScreen | Inline) -> str | None:
    """Open a file directly, or resume the filtered browser until a draft is ready."""
    if not path.is_dir():
        return open_document(path, mode)

    app = replace(browser(path), theme=theme_for(mode))
    while True:
        choice = app.run(mode)
        if choice.selected is None:
            return None
        error = ""
        try:
            text = open_document(choice.selected, mode)
        except (OSError, ValueError, csv.Error) as exc:
            error = repr(str(exc))
        else:
            if text is not None:
                return text
        app = replace(app, initial=replace(choice, selected=None, error=error))


@dataclass(frozen=True)
class Writing:
    document: draft.Document
    original: str
    output: Path | None = None
    index: outline.Model | None = None
    confirming: bool = False


@dataclass(frozen=True)
class Browse:
    event: outline.Msg


class Action(Enum):
    SHOW = auto()
    DISCARD = auto()
    KEEP = auto()


INDEX = Scope("index", Browse)

type WritingMsg = draft.Msg | Browse | Action


def writing_view(m: Writing) -> View[WritingMsg]:
    editor = VStack(
        HStack(
            Badge("WORKBENCH"),
            Spacer(),
            Button("outline", "Browse headings  Ctrl-F", on_press=Action.SHOW),
        ),
        draft.view(m.document, modified=m.document.source != m.original, accept="Save copy" if m.output else "Print"),
        Text("New file: " + files.label(m.output.name) if m.output else "Print the draft to standard output.")
        .foreground(Palette.muted)
        .frame(height=1),
    ).bind(Key("f", ctrl=True), Action.SHOW, priority=True)

    if m.confirming:
        return ZStack(
            editor,
            Alert(
                "discard",
                "Discard unsaved edits?",
                title="Close draft",
                on_confirm=Action.DISCARD,
                on_cancel=Action.KEEP,
                confirm_label="Discard",
                confirm_variant=ButtonVariant.danger,
            ),
        )
    if m.index is None:
        return editor
    index = FocusGroup(
        INDEX.name,
        outline.view(m.index).map(INDEX.lift).frame(max_width=72).padding(1).background(Palette.background),
        modal=True,
    )
    return ZStack(editor, index)


def writing_update(m: Writing, msg: WritingMsg) -> Transition[Writing, WritingMsg]:
    match msg:
        case Action.DISCARD:
            return Done(replace(m, confirming=False))
        case Action.KEEP:
            return replace(m, confirming=False), none()
        case draft.Action.QUIT if m.document.source != m.original:
            return replace(m, confirming=True), none()
        case Action.SHOW:
            return replace(m, index=outline.application(m.document.source).initial), none()
        case Browse(event):
            if m.index is None:
                return m, none()
            result = outline.update(m.index, event)
            if isinstance(result, Done):
                return replace(m, index=None), none()
            index, command = result
            return replace(m, index=index), INDEX(command)
        case _:
            edit = draft.update(m.document, msg)
            if isinstance(edit, Done):
                return Done(replace(m, document=edit.model))
            document, work = edit
            return replace(m, document=document), work


def author(source: str, *, output: Path | None = None) -> App[Writing, WritingMsg]:
    return App(
        initial=Writing(draft.Document(source), source, output),
        initial_focus=("source",),
        view=writing_view,
        update=writing_update,
    )


def save(path: Path, source: str) -> None:
    with path.open("x", encoding="utf-8") as output:
        output.write(source)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=Path(__file__).parent)
    parser.add_argument("--output", type=Path, help="Create a new file instead of printing accepted Markdown")
    parser.add_argument("--inline", action="store_true")
    args = parser.parse_args()
    mode = Inline(keep=False) if args.inline else FullScreen(mouse=True)
    path: Path = args.path
    if args.output and Path(args.output).exists():
        parser.error("Output already exists; choose a new path")
    try:
        text = choose_document(path, mode)
        if text is None:
            return
        document = replace(author(text, output=args.output), theme=theme_for(mode)).run(mode).document
        if document.export:
            if args.output:
                save(args.output, document.source)
                print(f"Saved {files.label(str(args.output))}")
            else:
                print(document.source, end="")
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
