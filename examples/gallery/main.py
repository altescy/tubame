"""A live component guide with the source of each exhibit."""

import argparse
import inspect
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from textwrap import fill
from typing import Never

from tubame import (
    App,
    Badge,
    Button,
    ButtonVariant,
    Child,
    Code,
    Dialog,
    Done,
    FlexibleText,
    FullScreen,
    Grid,
    Group,
    HStack,
    Inline,
    Key,
    KeyCode,
    ListView,
    Palette,
    Panel,
    Plan,
    Proposal,
    Rule,
    ScrollView,
    Size,
    Slot,
    Spacer,
    Span,
    Style,
    Subscription,
    Symbols,
    Text,
    Theme,
    Transition,
    View,
    VStack,
    ZStack,
    every,
    none,
    request_focus,
    request_scroll,
)

from ..ui import shortcuts
from . import checklist, dual_picker, note, trip
from .guide import GUIDES, PAGES, Guide
from .pages import (
    Day,
    Demo,
    Draft,
    Event,
    Expand,
    Name,
    Notes,
    Pick,
    Preference,
    Sample,
    TogglePlace,
    feedback,
)


class Action(Enum):
    BROWSE = auto()
    ENTER_DEMO = auto()
    DISPLAY = auto()
    BACK = auto()
    DENSITY = auto()
    THEME = auto()
    SYMBOLS = auto()
    CODE = auto()
    QUIT = auto()
    TICK = auto()
    UP = auto()
    DOWN = auto()


@dataclass(frozen=True)
class Page:
    index: int


@dataclass(frozen=True)
class Model:
    sources: tuple[str, ...]
    sample: Sample = field(default_factory=Sample)
    page: int = 0
    theme: int = 0
    ascii: bool = False
    compact: bool = False
    code: bool = False
    browsing: bool = False
    display: bool = False
    launch: Demo | None = None


type Msg = Action | Page | Event
THEMES = (Theme(), Theme.dark(), Theme.light())
NAMES = ("Terminal", "Dark", "Light")


def update(m: Model, msg: Msg) -> Transition[Model, Msg]:
    s = m.sample
    match msg:
        case Action.QUIT:
            return Done(m)
        case Demo():
            return Done(replace(m, launch=msg))
        case Action.BROWSE:
            return replace(m, browsing=True), request_focus("browse", "pages", str(m.page))
        case Action.ENTER_DEMO:
            page = PAGES[m.page]
            target = GUIDES[page].entry
            return m, request_focus("live", page.__name__, *target) if target and not m.code else none()
        case Action.DISPLAY:
            return replace(m, display=True), none()
        case Action.BACK:
            return replace(m, browsing=False, display=False), none()
        case Page(i):
            focus = request_focus("page") if m.browsing else none()
            return replace(m, page=i, browsing=False, sample=replace(s, event="")), focus
        case Draft():
            s = replace(
                s,
                draft=msg if msg != s.settings else None,
                event="Apply or reset your edits." if msg != s.settings else "No pending changes.",
            )
        case Preference.RESET:
            s = replace(s, draft=None, event="Edits discarded. Trip intact.")
        case Preference.APPLY:
            if not s.draft or not s.draft.city.strip():
                return m, none()
            draft = s.draft
            s = replace(
                s,
                name=draft.city.strip(),
                choice=draft.mode,
                enabled=draft.alerts,
                draft=None,
                event=f"Trip updated: {draft.city.strip()} by {draft.mode}.",
            )
        case Day(i):
            s = replace(s, day=i, event=f"Showing day {i + 1} of 5")
        case Action.THEME:
            theme = (m.theme + 1) % len(THEMES)
            return replace(m, theme=theme, sample=replace(s, event=f"Theme: {NAMES[theme]}")), none()
        case Action.CODE:
            return replace(m, code=not m.code, sample=replace(s, event="")), none()
        case Action.UP | Action.DOWN:
            return m, request_scroll(
                "source" if m.code else "live", PAGES[m.page].__name__, by=-5 if msg is Action.UP else 5
            )
        case Action.SYMBOLS:
            return replace(
                m, ascii=not m.ascii, sample=replace(s, event="Unicode symbols" if m.ascii else "ASCII symbols")
            ), none()
        case Action.DENSITY:
            return replace(
                m, compact=not m.compact, sample=replace(s, event="Regular spacing" if m.compact else "Compact spacing")
            ), none()
        case Action.TICK:
            s = replace(s, tick=s.tick + 1)
        case Name(value):
            s = replace(s, name=value, event="Both city fields updated.")
        case Notes(value):
            s = replace(s, notes=value, event=f"Notes: {len(value)} characters")
        case Expand(value):
            s = replace(s, expanded=value, event="Japan expanded" if value else "Japan collapsed")
        case TogglePlace(city):
            s = replace(
                s, places=s.places ^ {city}, event=f"{city} removed" if city in s.places else f"{city} selected"
            )
        case Pick(value):
            s = replace(s, choice=value, event=f"Travel mode: {value}")
        case bool():
            s = replace(s, enabled=msg, event="Email alerts on" if msg else "Email alerts off")
        case str():
            s = replace(s, event=msg)
    if isinstance(msg, Preference):
        return replace(m, sample=s), request_focus("live", "preferences", "city")
    if m.sample.draft and s.settings != m.sample.settings:
        # Keep edits made in Preferences while following untouched fields on other pages.
        before = m.sample.settings
        draft = m.sample.draft
        merged = Draft(
            s.name if draft.city == before.city else draft.city,
            s.choice if draft.mode == before.mode else draft.mode,
            s.enabled if draft.alerts == before.alerts else draft.alerts,
        )
        s = replace(s, draft=None if merged == s.settings else merged)
    return replace(m, sample=s), none()


def subscriptions(m: Model) -> tuple[Subscription[Msg], ...]:
    return (
        (every("frame", 0.15, Action.TICK),)
        if PAGES[m.page] is feedback and not m.code and not m.browsing and not m.display
        else ()
    )


def appearance(m: Model) -> Theme:
    return replace(
        THEMES[m.theme], symbols=Symbols.ascii() if m.ascii else Symbols(), control_gap=0 if m.compact else 1
    )


def exhibit(p: Proposal, children: tuple[Child, ...]) -> Plan:
    """Give the same live viewport a side note or a short introduction above it."""
    width = p.width if p.width is not None else 96
    # Start small so the root stack can fit its footer before growing the viewport.
    height = p.height if p.height is not None else 8
    if len(children) == 1:
        return Plan(Size(width, height), (Slot(0, 0, Proposal(width, height)),))
    side = width >= 80 and height >= 14
    margin = int(width >= 40)
    top = int(height >= 15)
    left = 30 if side else margin
    intro = 0 if side or height < 6 else 3
    return Plan(
        Size(width, height),
        (
            Slot(margin, top, Proposal(26 if side else 0, height - top)),
            Slot(margin, top, Proposal(max(0, width - 2 * margin), intro)),
            Slot(left, top + intro, Proposal(max(0, width - left - margin), height - top - intro)),
        ),
    )


def guide_notes(guide: Guide) -> View[Never]:
    """Wrap the prose at word boundaries; keep component names intact."""
    return VStack(
        Text(guide.question).bold().foreground(Palette.primary),
        Text(fill(guide.explanation, 26)),
        VStack(
            Text("Try this").bold().foreground(Palette.secondary),
            Text(fill(guide.experiment, 26)),
        ),
        VStack(
            Text("Built with").bold().foreground(Palette.secondary),
            Text(fill("  ".join(guide.components), 26)).foreground(Palette.muted),
        ),
        gap=1,
    )


def showcase(m: Model) -> View[Msg]:
    page = PAGES[m.page]
    guide = GUIDES[page]
    if m.code:
        source = m.sources[m.page]
        lines = [
            i for i, line in enumerate(source.splitlines(), 1) if any(name + "(" in line for name in guide.components)
        ]
        code = Code(source, language="python", line_numbers=True, highlight_lines=lines)
        body = ScrollView(code, height=24, follow_focus=False).scope(page.__name__).scope("source")
        return Group(exhibit, Panel(body.expand(), title=f"Python  /  {page.__name__}()"))
    compact = VStack(
        Text(page.__doc__ or guide.question).bold().foreground(Palette.primary),
        Text(Span("Try  ", Style(foreground=Palette.secondary, bold=True)), guide.experiment),
        Text(""),
    )
    body = ScrollView(page(m.sample), height=32).scope(page.__name__).scope("live")
    return Group(exhibit, guide_notes(guide), compact, body)


def view(m: Model) -> View[Msg]:
    page = PAGES[m.page]
    guide = GUIDES[page]
    previous = Page((m.page - 1) % len(PAGES))
    following = Page((m.page + 1) % len(PAGES))
    navigation = (
        HStack(
            Button("page", "Pages", on_press=Action.BROWSE),
            Button("prev", "< Prev", on_press=previous),
            Button("next", "Next >", on_press=following),
            gap=1,
        )
        .bind(KeyCode.LEFT, previous, priority=True)
        .bind(KeyCode.RIGHT, following, priority=True)
        .bind("<", previous)
        .bind(">", following)
    )
    toolbar = Grid(
        navigation,
        HStack(
            Button("code", "Live demo" if m.code else "View code", on_press=Action.CODE),
            Button("display", "Display", on_press=Action.DISPLAY),
            gap=1,
        ),
        min_width=32,
    )

    interactive = not m.code and bool(guide.entry)
    bar = toolbar.bind(KeyCode.DOWN, Action.ENTER_DEMO, priority=True) if interactive else toolbar
    notice = m.sample.event
    hints = [("PgUp/Dn", "scroll"), ("Tab", "focus"), ("Enter", "select"), ("Ctrl-N/P", "pages")]
    if interactive:
        hints.insert(0, ("Down", "to demo"))
    shell = (
        VStack(
            HStack(
                Badge("TUBAME"),
                Text("Gallery /").foreground(Palette.muted),
                Text(page.__name__.title()).bold(),
                Spacer(),
                Text(f"{m.page + 1:02} / {len(PAGES):02}").foreground(Palette.muted),
                gap=1,
            ),
            bar,
            Rule(),
            showcase(m).expand(vertical=True),
            Rule(),
            Text(
                Span(
                    " Result  " if notice else " Source  " if m.code else " Code  ",
                    Style(foreground=Palette.primary, bold=True),
                ),
                notice or guide.insight,
            ).frame(height=1),
            shortcuts(*hints, ("Esc", "quit")),
        )
        .bind(Key("r", ctrl=True), Action.BROWSE, priority=True)
        .bind(Key("n", ctrl=True), following, priority=True)
        .bind(Key("p", ctrl=True), previous, priority=True)
        .bind(Key("k", ctrl=True), Action.DENSITY, priority=True)
        .bind(Key("t", ctrl=True), Action.THEME, priority=True)
        .bind(Key("g", ctrl=True), Action.CODE, priority=True)
        .bind(KeyCode.PAGE_UP, Action.UP)
        .bind(KeyCode.PAGE_DOWN, Action.DOWN)
        .bind(KeyCode.ESCAPE, Action.QUIT)
    )
    if m.display:
        controls = VStack(
            Button("theme", f"Theme: {NAMES[m.theme]}  (Ctrl-T)", on_press=Action.THEME),
            Button("marks", "Symbols: " + ("ASCII" if m.ascii else "Unicode"), on_press=Action.SYMBOLS),
            Button(
                "spacing", "Spacing: " + ("Compact" if m.compact else "Regular") + "  (Ctrl-K)", on_press=Action.DENSITY
            ),
            Button("close", "Done", variant=ButtonVariant.primary, on_press=Action.BACK),
            gap=1,
        )
        controls_with_keys = controls.bind(Key("t", ctrl=True), Action.THEME).bind(Key("k", ctrl=True), Action.DENSITY)
        return ZStack(
            shell, Dialog("display", controls_with_keys, title="Display settings", padding=1, on_dismiss=Action.BACK)
        )
    if not m.browsing:
        return shell

    def chapter(i: int) -> View[Never]:
        page = PAGES[i]
        guide = GUIDES[page]
        name = f"{i + 1:02}  {page.__name__.title():<12}" + (" *  " if i == m.page else "    ")

        def line(width: int) -> tuple[Span, ...]:
            detail = guide.question if len(name) + len(guide.question) <= width else guide.components[0]
            return (Span(name), Span(detail, Style(foreground=Palette.secondary)))

        return FlexibleText(line, natural_width=46)

    pages = ListView(
        "pages",
        range(len(PAGES)),
        key=str,
        content=chapter,
        on_select=Page,
        height=len(PAGES),
    )

    picker = VStack(
        pages,
        Rule(),
        shortcuts(("Up/Dn", "move"), ("Enter", "open"), ("Esc", "back")),
    ).frame(max_width=50)
    return ZStack(shell, Dialog("browse", picker, title="Browse examples", on_dismiss=Action.BACK))


def application() -> App[Model, Msg]:
    return App[Model, Msg](
        initial=Model(tuple(inspect.getsource(p) for p in PAGES)),
        view=view,
        update=update,
        theme=appearance,
        subscriptions=subscriptions,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inline", action="store_true")
    mode = Inline(keep=False) if parser.parse_args().inline else FullScreen(mouse=True)
    app = application()
    if isinstance(mode, FullScreen):
        app = replace(app, initial=replace(app.initial, theme=1))
    gallery_mode = Inline(height=21, keep=False) if isinstance(mode, Inline) else mode
    while True:
        result = app.run(gallery_mode)
        theme = appearance(result)
        match result.launch:
            case None:
                return
            case Demo.CHECKLIST:
                tasks = replace(checklist.app, theme=theme).run(mode)
                event = f"Checklist closed: {len(tasks.checked)} of {len(tasks.tasks)} checked."
            case Demo.NOTE:
                scratch = replace(note.app, theme=theme).run(mode)
                event = f"Note closed: {len(scratch.text)} characters. Nothing saved."
            case Demo.TRIP:
                route = replace(trip.app, theme=theme).run(mode)
                event = (
                    f"Route accepted: {route.origin} to {route.destination}" if route.accepted else "Route cancelled."
                )
            case Demo.PICKERS:
                panes = replace(dual_picker.app, theme=theme).run(mode)
                cities = [p.picker.choice for p in panes if p.picker and p.picker.choice]
                event = "Selected: " + ", ".join(cities) if cities else "No cities selected."
        result = replace(result, launch=None, sample=replace(result.sample, event=event))
        app = replace(app, initial=result)
