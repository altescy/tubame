"""Find an ATX heading in a Markdown file and preview the surrounding lines."""

import argparse
import re
import sys
from dataclasses import dataclass, replace
from enum import Enum, auto
from pathlib import Path
from typing import assert_never

from tubame import (
    App,
    Button,
    Color,
    Done,
    FocusGroup,
    FullScreen,
    Inline,
    KeyCode,
    ListView,
    Markdown,
    Palette,
    Panel,
    Span,
    Style,
    Text,
    TextField,
    Transition,
    View,
    VStack,
    ZStack,
    none,
)


@dataclass(frozen=True, slots=True)
class Heading:
    line: int
    title: str


def headings(lines: tuple[str, ...]) -> tuple[Heading, ...]:
    """Index ATX headings, skipping fenced code blocks."""
    result: list[Heading] = []
    fence = ""
    for number, line in enumerate(lines, 1):
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence) + re.escape(fence[0]) + r"*[ \t]*", line):
                fence = ""
            continue
        if marker := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = marker[1]
        elif match := re.match(r" {0,3}#{1,6}[ \t]+(.+)", line):
            title = re.sub(r"[ \t]+#+[ \t]*$", "", match[1]).strip()
            if title:
                result.append(Heading(number, title))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class Model:
    lines: tuple[str, ...]
    index: tuple[Heading, ...]
    query: str = ""
    preview: Heading | None = None
    start: int = 0
    formatted: bool = False


class Action(Enum):
    FORMAT = auto()
    BACK = auto()
    EXIT = auto()
    UP = auto()
    DOWN = auto()


@dataclass(frozen=True, slots=True)
class Query:
    value: str


type Msg = Query | Heading | Action


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    match msg:
        case Query(query):
            return replace(m, query=query), none()
        case Heading(line):
            return replace(m, preview=msg, start=line - 1), none()
        case Action.FORMAT:
            return replace(m, formatted=not m.formatted), none()
        case Action.BACK:
            return replace(m, preview=None), none()
        case Action.EXIT:
            return Done(m)
        case Action.UP | Action.DOWN:
            start = m.start + (-1 if msg == Action.UP else 1)
            return replace(m, start=max(0, min(start, len(m.lines) - 1))), none()
        case _:
            assert_never(msg)


def view(m: Model) -> View[Msg]:
    matches = [h for h in m.index if m.query.casefold() in h.title.casefold()]
    search = TextField("query", m.query, label="Find: ", on_change=Query)
    rows = ListView(
        "headings",
        matches,
        key=lambda h: str(h.line),
        content=lambda h: Text(f"{h.line:4}  {h.title}").frame(height=1),
        on_select=lambda h: h,
        height=8,
        empty=Text("No matching headings"),
    )
    key = Style(foreground=Palette.primary, bold=True)
    base = VStack(
        Text(f"Outline  /  {len(matches)} of {len(m.index)} headings").bold().foreground(Palette.primary),
        search.bind(KeyCode.ENTER, matches[0]) if matches else search,
        Panel(rows.expand(), title="Headings", focused=Style(foreground=Palette.primary)),
        Text(Span("Tab/↑↓", key), " move  ", Span("Enter", key), " preview  ", Span("Esc", key), " close").foreground(
            Palette.muted
        ),
    ).bind(KeyCode.ESCAPE, Action.EXIT)
    heading = m.preview
    if heading is None:
        return base
    excerpt = m.lines[m.start : m.start + 6]
    content = (
        Markdown("\n".join(excerpt)).frame(height=6)
        if m.formatted
        else VStack(
            *(Text(f"{i + 1:4}  {line.expandtabs(4)}").frame(height=1) for i, line in enumerate(excerpt, m.start))
        )
    )
    preview = (
        VStack(
            Text(heading.title).bold(),
            content,
            Text("Up/Down: move  m: " + ("source" if m.formatted else "render") + "  Esc: back").dim(),
            Button("back", "Back", on_press=Action.BACK),
        )
        .expand()
        .bind(KeyCode.ESCAPE, Action.BACK)
        .bind("m", Action.FORMAT)
        .bind(KeyCode.UP, Action.UP)
        .bind(KeyCode.DOWN, Action.DOWN)
    )
    dialog = Panel(preview, title=f"Preview at line {m.start + 1}").background(Color.default)
    return ZStack(base, FocusGroup("preview", dialog, modal=True))


def application(source: str) -> App[Model, Msg]:
    lines = tuple(source.splitlines())
    return App(initial=Model(lines, headings(lines)), view=view, update=update)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--full", action="store_true", help="enable the alternate screen and mouse")
    args = parser.parse_args()
    try:
        source = Path(args.file).read_text(encoding="utf-8")
        application(source).run(FullScreen(mouse=True) if args.full else Inline(keep=False))
    except KeyboardInterrupt:
        return 130
    except (OSError, UnicodeError, RuntimeError, ValueError, EOFError) as exc:
        print(f"outline: {str(exc)!r}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
