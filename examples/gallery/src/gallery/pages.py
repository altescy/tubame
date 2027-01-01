"""Live exhibits. Each function below is also the source shown by the gallery."""

from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Never

from tubame.builtin.content import JSON, BarChart, Link, Markdown, Pretty, Sparkline, Spinner
from tubame.builtin.layout import Grid, HStack, Overlay, VStack
from tubame.builtin.widgets import (
    Badge,
    Button,
    ButtonVariant,
    Checkbox,
    Choice,
    Column,
    ListView,
    Panel,
    ProgressBar,
    RadioGroup,
    Select,
    Switch,
    Table,
    Tabs,
    TextArea,
    TextField,
    Tree,
    TreeNode,
)
from tubame.core import (
    Child,
    ControlState,
    EditableText,
    FlexibleText,
    Group,
    LogView,
    Palette,
    Plan,
    Pressable,
    PressableRows,
    Proposal,
    ScrollView,
    Span,
    Style,
    Text,
    View,
)
from tubame.core.layout import Stack


class Demo(Enum):
    CHECKLIST = auto()
    NOTE = auto()
    PICKERS = auto()
    TRIP = auto()


@dataclass(frozen=True)
class Draft:
    city: str
    mode: str
    alerts: bool


class Preference(Enum):
    APPLY = auto()
    RESET = auto()


@dataclass(frozen=True)
class Sample:
    enabled: bool = True
    name: str = "Tokyo"
    notes: str = "Meet at the east exit.\nBring the rail pass."
    choice: str = "Rail"
    event: str = ""
    draft: Draft | None = None
    places: frozenset[str] = frozenset({"Osaka"})
    expanded: bool = True
    tick: int = 0
    day: int = 0

    @property
    def settings(self) -> Draft:
        return Draft(self.name, self.choice, self.enabled)


@dataclass(frozen=True)
class Name:
    value: str


@dataclass(frozen=True)
class Notes:
    value: str


@dataclass(frozen=True)
class Expand:
    value: bool


@dataclass(frozen=True)
class Pick:
    value: str


@dataclass(frozen=True)
class TogglePlace:
    name: str


@dataclass(frozen=True)
class Day:
    index: int


type SampleEvent = Draft | Day | TogglePlace | str | bool | Name | Notes | Expand | Pick
type Event = SampleEvent | Preference | Demo


def layouts(m: Sample) -> View[Event]:
    """One day drives two panels."""
    stops = (m.name or "Start", "Hakone", "Kyoto", "Nara", "Osaka")
    day = m.day
    progress = VStack(
        Text(f" Day {day + 1} of {len(stops)}").bold(),
        Overlay(ProgressBar((day + 1) / len(stops)), Text(f" {20 * (day + 1)}% ").reverse()),
        Text(" Last stop" if day == 4 else f" {4 - day} more {'stop' if day == 3 else 'stops'}").foreground(
            Palette.success
        ),
    )
    route = VStack(
        Text(" Today   ", Span(stops[day], Style(foreground=Palette.primary, bold=True))),
        Text(" Next    ", stops[day + 1] if day < 4 else "Return home"),
        Text(" Travel  ", m.choice),
    )
    days = Grid(
        *(
            Button(
                str(i),
                f"{i + 1} {stop}",
                on_press=Day(i),
                variant=ButtonVariant.primary if i == day else ButtonVariant.secondary,
            )
            for i, stop in enumerate(stops)
        ),
        min_width=14,
        gap=1,
    )
    return VStack(
        Grid(Panel(route.expand(), title="Itinerary"), Panel(progress, title="Progress"), min_width=18, gap=1),
        HStack(
            Button(
                "next", "Next day" if day < 4 else "Restart", variant=ButtonVariant.primary, on_press=Day((day + 1) % 5)
            ),
            Button("previous", "Previous", on_press=Day((day - 1) % 5)).disabled(day == 0),
            gap=1,
        ),
        Panel(days, title="Jump to a stop", focused=Style(foreground=Palette.primary)),
        gap=1,
    )


def buttons(m: Sample) -> View[Event]:
    """Emphasis signals an action's role."""

    def action(variant: ButtonVariant, label: str, why: str) -> View[str]:
        return HStack(
            Button(variant.name, label, variant=variant, on_press=f"{variant.name.title()}: {why}").frame(width=15),
            Text(variant.name.title()).bold().frame(width=11),
            Text(why).foreground(Palette.muted).expand(),
        )

    return VStack(
        action(ButtonVariant.primary, "Book trip", "Main action"),
        action(ButtonVariant.secondary, "Save draft", "Alternative"),
        action(ButtonVariant.ghost, "Details", "Low emphasis"),
        action(ButtonVariant.danger, "Cancel trip", "Destructive"),
        HStack(
            Button("locked", "Sold out", on_press="locked").disabled().frame(width=15),
            Text("Disabled").bold().frame(width=11),
            Text("Tab skips it").foreground(Palette.muted).expand(),
        ),
        Panel(
            Pressable(
                "custom",
                lambda state: Badge(
                    state.theme.marker(state.focused) + "Book " + (m.name or "a trip"),
                    color=Palette.success if state.focused else Palette.secondary,
                ),
                on_press=f"Custom action: {m.name or 'trip'}",
            ).expand(),
            title="Pressable + Badge",
            focused=Style(foreground=Palette.primary),
        ),
        gap=1,
    )


def inputs(m: Sample) -> View[Event]:
    """Two fields share one city."""
    return VStack(
        Panel(
            VStack(
                TextField("city", m.name, label="City: ", on_change=Name),
                EditableText("mirror", m.name, label="Same city: ", on_change=Name),
                gap=1,
            ).expand(),
            title="First stop  /  Linked fields",
            focused=Style(foreground=Palette.primary),
        ),
        Panel(
            TextArea("notes", m.notes, height=3, on_change=Notes).expand(),
            title="Notes  /  TextArea",
            focused=Style(foreground=Palette.primary),
        ),
        gap=1,
    )


def choices(m: Sample) -> View[Event]:
    """Focus and selection are independent."""
    options = tuple(Choice(x, x, x) for x in ("Sea", "Rail", "Air"))
    return VStack(
        Panel(
            Grid(
                Checkbox("check", "Alerts", m.enabled, on_change=bool),
                Switch("switch", "Alerts", m.enabled, on_change=bool),
                min_width=17,
                gap=1,
            ),
            title="Email alerts",
            focused=Style(foreground=Palette.primary),
        ),
        Panel(
            Grid(
                VStack(
                    Tabs("tabs", options, m.choice, on_change=Pick),
                    Select("select", options, m.choice, on_change=Pick),
                    gap=1,
                ),
                RadioGroup("radio", options, m.choice, on_change=Pick),
                min_width=25,
                gap=1,
            ),
            title="Travel mode",
            focused=Style(foreground=Palette.primary),
        ),
        gap=1,
    )


def collections(m: Sample) -> View[Event]:
    """Three views share the same picks."""
    cities = ("Osaka", "Tokyo", "Kyoto", "Kobe", "Nara")
    nodes = tuple(TreeNode(city, city, city) for city in cities)
    return VStack(
        Grid(
            Panel(
                Tree(
                    "tree",
                    [TreeNode("Japan", "Japan", "Japan", nodes)],
                    expanded=frozenset({"Japan"}) if m.expanded else frozenset(),
                    on_toggle=lambda _, opened: Expand(opened),
                    on_select=TogglePlace,
                    selected_keys=m.places,
                    height=4,
                ).expand(),
                title="By country",
                focused=Style(foreground=Palette.primary),
            ),
            Panel(
                ListView(
                    "list", cities, key=str, content=Text, on_select=TogglePlace, selected_keys=m.places, height=4
                ).expand(),
                title="City list",
                focused=Style(foreground=Palette.primary),
            ),
            min_width=18,
            gap=1,
        ),
        Panel(
            Table(
                "table",
                cities,
                columns=[
                    Column[str]("City", Text),
                    Column[str]("Region", lambda c: Text("Kanto" if c == "Tokyo" else "Kansai")),
                ],
                key=str,
                on_select=TogglePlace,
                selected_keys=m.places,
                height=3,
            ).expand(),
            title="City details",
            focused=Style(foreground=Palette.primary),
        ),
        gap=1,
    )


def content(m: Sample) -> View[Event]:
    """One trip, four ways to read it."""

    def example(title: str, value: View[Never]) -> View[Never]:
        return Panel(HStack(Text(" "), value.expand()), title=title)

    return Grid(
        example("Ticket / Markdown", Markdown(f"# {m.name or 'Start'}\n- **Mode** {m.choice}\n> Keep this ticket.")),
        example("Payload / JSON", JSON({"mode": m.choice, "alerts": m.enabled})),
        example(
            "Record / Python",
            VStack(
                Pretty({"city": m.name, "mode": m.choice}, width=21),
                Link("Python docs", "https://docs.python.org/3/"),
            ),
        ),
        example("Events / LogView", LogView(("Connecting", "Connected", f"Loaded {m.name or 'trip'}"), height=3)),
        min_width=23,
        gap=1,
    )


def feedback(m: Sample) -> View[Event]:
    """A timer animates the download."""
    percent = m.tick % 41 / 40
    return VStack(
        Panel(
            VStack(
                HStack(Spinner(m.tick), Text(f"Downloading timetable   {percent:.0%}"), gap=1),
                ProgressBar(percent),
                HStack(Text("Transfer rate  "), Sparkline((1, 2, 4, 2, 6, 5, m.tick % 8))),
                gap=1,
            ),
            title="Timetable  /  Simulation",
        ),
        Panel(BarChart((("Rail", 7), ("Air", 4), ("Sea", 2))), title="Departures by travel mode"),
        gap=1,
    )


def rows(m: Sample) -> View[Event]:
    """Six rows show a thousand departures."""
    stops = (m.name or "Start", "Hakone", "Kyoto", "Nara", "Osaka")

    def departure(i: int, state: ControlState) -> View[Never]:
        minutes = (420 + i * 15) % 1440
        clock = f"{minutes // 60:02}:{minutes % 60:02}"
        return HStack(
            Text(state.theme.marker(state.focused) + f"{i:04}"),
            Text(clock).bold(),
            Text(stops[i % len(stops)]).frame(height=1).expand(),
            Text(m.choice),
            gap=3,
        ).reverse(state.focused)

    board = PressableRows(
        range(1000),
        key=str,
        content=departure,
        on_press=lambda i: f"Selected {i:04} to {stops[i % len(stops)]}",
    )
    return VStack(
        Panel(
            ScrollView(board, height=6),
            title="Departures  /  1,000",
            focused=Style(foreground=Palette.primary),
            padding=1,
        ),
        Text("  Up/Down moves   Enter selects").foreground(Palette.muted),
        gap=1,
    )


def preferences(m: Sample) -> View[Event]:
    """Drafts stay local until you apply."""
    options = tuple(Choice(x, x, x) for x in ("Sea", "Rail", "Air"))
    current = m.settings
    draft = m.draft or current
    valid = bool(draft.city.strip())
    details = VStack(
        TextField("city", draft.city, label="First stop: ", on_change=lambda city: replace(draft, city=city)),
        Checkbox("alerts", "Email alerts", draft.alerts, on_change=lambda alerts: replace(draft, alerts=alerts)),
        gap=1,
    )
    modes = RadioGroup("mode", options, draft.mode, on_change=lambda mode: replace(draft, mode=mode))
    return VStack(
        Grid(
            Panel(details.expand(), title="Trip", focused=Style(foreground=Palette.primary)),
            Panel(modes.expand(), title="Travel by", focused=Style(foreground=Palette.primary)),
            min_width=23,
            gap=1,
        ),
        HStack(
            Button("save", "Apply changes", variant=ButtonVariant.primary, on_press=Preference.APPLY).disabled(
                not valid or draft == current
            ),
            Button("reset", "Reset edits", on_press=Preference.RESET).disabled(draft == current),
            gap=2,
        ),
        Text("Enter a first stop.").foreground(Palette.error)
        if not valid
        else Text("Unapplied edits" if draft != current else "Current settings").foreground(Palette.secondary).bold(),
        Text("In use: ", current.city or "Start", " / ", current.mode, " / Email ", "on" if current.alerts else "off"),
        gap=1,
    )


def responsive(m: Sample) -> View[Event]:
    """The available width sets the layout."""
    breakpoint = 54

    def arrange(p: Proposal, children: tuple[Child, ...]) -> Plan:
        axis = "x" if p.width is None or p.width >= breakpoint else "y"
        return Stack(axis, gap=1)(p, children)

    def reading(width: int) -> tuple[Span, ...]:
        mode = "Row" if width >= breakpoint else "Column"
        return (Span(f"{width} columns   /   {mode}", Style(foreground=Palette.primary, bold=True)),)

    stops = ((m.name or "Start", "08:00"), ("Nara", "10:15"), ("Osaka", "12:30"))
    return VStack(
        FlexibleText(reading, natural_width=54),
        Group(
            arrange,
            *(
                Panel(
                    Text(Span(city, Style(bold=True)), "  ", Span(time, Style(foreground=Palette.muted))).expand(),
                    title=f"Stop {i}",
                )
                for i, (city, time) in enumerate(stops, 1)
            ),
        ),
        gap=1,
    )


def workflows(m: Sample) -> View[Event]:
    """Each demo opens a separate session."""

    def demo(id: str, title: str, label: str, detail: str, action: Demo) -> View[Demo]:
        return Panel(
            VStack(Text(" " + detail), Button(id, label, on_press=action), gap=1).expand(),
            title=title,
            focused=Style(foreground=Palette.primary),
        )

    return Grid(
        demo(
            "tasks",
            "Checklist",
            "Open checklist",
            "Build controls with Core alone. Press a to add a task.",
            Demo.CHECKLIST,
        ),
        demo("note", "Scratch note", "Write a note", "Confirm a deletion.", Demo.NOTE),
        demo("search", "City search", "Find cities", "Run two searches.", Demo.PICKERS),
        demo("route", "Route planner", "Plan a route", "Validate two fields.", Demo.TRIP),
        min_width=24,
        gap=1,
    )
