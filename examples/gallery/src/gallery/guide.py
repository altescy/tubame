"""Editorial notes for the live examples. The exhibit functions stay independently reusable."""

from collections.abc import Callable
from dataclasses import dataclass

from tubame.core import View

from . import pages
from .pages import Event, Sample


@dataclass(frozen=True)
class Guide:
    question: str
    explanation: str
    experiment: str
    insight: str
    components: tuple[str, ...]
    entry: tuple[str, ...] = ()


GUIDES: dict[Callable[[Sample], View[Event]], Guide] = {
    pages.layouts: Guide(
        "How do views fit together?",
        "The itinerary and progress bar read the same day. Grid puts them side by side when space allows.",
        "Advance a day, then resize.",
        "Overlay puts text on the bar.",
        ("Grid", "Overlay", "ProgressBar"),
        ("next",),
    ),
    pages.buttons: Guide(
        "Which action stands out?",
        "Compare four action styles. The badge uses the same keys as a button.",
        "Tab to the badge. Press Enter.",
        "Pressable activates the badge.",
        ("Button", "ButtonVariant", "Pressable"),
        ("primary",),
    ),
    pages.inputs: Guide(
        "Where does the text live?",
        "Both fields display the same city. Typing in one updates the other and the itinerary.",
        "Type in either city field.",
        "Both fields emit Name.",
        ("TextField", "EditableText", "TextArea"),
        ("city",),
    ),
    pages.choices: Guide(
        "When is a tab selected?",
        "Arrow keys move focus. Enter sets the travel mode in the tabs, picker and radio group.",
        "Press Right twice, then Enter.",
        "Pick sets the travel mode.",
        ("Tabs", "Select", "RadioGroup", "Switch"),
        ("tabs", "Sea"),
    ),
    pages.collections: Guide(
        "What links three views?",
        "Each city has a key. The tree, list and table use the same set of keys to mark your stops.",
        "Toggle Tokyo in the list.",
        "City keys link all three views.",
        ("Tree", "ListView", "Table"),
        ("list", "Tokyo"),
    ),
    pages.content: Guide(
        "Who reads this data?",
        "Show a ticket to a rider. Inspect the same trip as data and events.",
        "Change the trip in Preferences.",
        "JSON formats a dictionary.",
        ("Markdown", "JSON", "Pretty", "LogView"),
    ),
    pages.feedback: Guide(
        "What is changing?",
        "A timer drives the spinner, progress and rate. The chart below compares fixed totals.",
        "Pause with View code.",
        "Spinner uses the timer tick.",
        ("Spinner", "ProgressBar", "Sparkline", "BarChart"),
    ),
    pages.rows: Guide(
        "How do 1,000 rows fit?",
        "The list builds rows on demand. Its window follows focus as you move.",
        "Move past 0005, then press Enter.",
        "ScrollView limits visible rows.",
        ("PressableRows", "ScrollView"),
        ("0",),
    ),
    pages.preferences: Guide(
        "When is an edit final?",
        "The form keeps a draft. Apply shares it with other pages. Reset leaves the trip intact.",
        "Edit the city, then reset.",
        "Apply commits the draft.",
        ("TextField", "Checkbox", "RadioGroup"),
        ("city",),
    ),
    pages.responsive: Guide(
        "Who decides what fits?",
        "A layout reads its available width and places the same three stops in a row or a column.",
        "Resize across 54 demo columns.",
        "Stack changes its axis at 54.",
        ("Group", "Proposal", "Stack"),
    ),
    pages.workflows: Guide(
        "How do you build an app?",
        "Open a small app to try validation, dialogs or background search. Return here when done.",
        "Checklist: a adds a task.",
        "Ctrl+G: Core-only editor",
        ("EditableText", "Pressable", "Group"),
        ("tasks",),
    ),
}

PAGES = tuple(GUIDES)
