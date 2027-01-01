"""Choose the visible dialog."""

from tubame.builtin.layout import VStack, ZStack
from tubame.builtin.widgets import Alert, Button, ButtonVariant, Dialog
from tubame.core import KeyCode, Scope, ScrollView, Text, View

from gitstage.dialogs import merge, rebase, tree
from gitstage.dialogs.finder import finder
from gitstage.dialogs.forms import composer, name_sheet
from gitstage.messages import Action, Browse, Edge, Msg
from gitstage.model import Confirm, Model, Search, Sheet


def confirmation(confirm: Confirm) -> View[Msg]:
    """One destructive operation behind an explicit choice."""
    return Alert(
        "confirm",
        confirm.question,
        title="Confirm",
        confirm_label=confirm.label,
        confirm_variant=ButtonVariant.danger,
        on_confirm=Action.PROCEED,
        on_cancel=Action.REFUSE,
    )


BROWSER = Scope[tree.Input, Browse]("browser", Browse)


HELP = """1-4   Files, Branches, Commits, Stash
h l   Cycle panels; Tab diff; PgUp/Dn page
s     Swap staged and unstaged previews
j k   Move; scroll when change focused
/     Find in panel; arrows, Enter jump
enter Review hunks, files or conflicts
[ ]   Select hunk; Enter picks lines
v     Extend line selection; Space applies
space Stage, checkout, reset or pop
t e   File tree, external editor (Files)
a c   Toggle all, commit (Files)
n     New branch (also at commit) or stash
d     Delete branch, drop stash
i e   Rebase range, reword HEAD (Commits)
C A   Continue or abort paused rebase
f p P Fetch, pull, push
z r ? Zoom, reload, help   q quit"""


def help_dialog() -> View[Msg]:
    """The key reference scrolls independently of the diff behind it."""
    body = VStack(
        ScrollView(Text(HELP), height=8).scope("keys"),
        Button("close", "Close · PgUp/PgDn to scroll", on_press=Action.CLOSE),
    ).frame(min_width=42, max_width=46)
    return Dialog(
        "help",
        body.bind(KeyCode.PAGE_DOWN, Edge("page_down"), priority=True).bind(
            KeyCode.PAGE_UP, Edge("page_up"), priority=True
        ),
        title="Keybindings",
        on_dismiss=Action.CLOSE,
        padding=1,
    )


def overlay(m: Model, main: View[Msg]) -> View[Msg]:
    if isinstance(m.modal, Search):
        return ZStack(main, finder(m, m.modal))
    if m.sheet is Sheet.COMMIT:
        return ZStack(main, composer(m))
    if m.confirm is not None:
        return ZStack(main, confirmation(m.confirm))
    if isinstance(m.modal, tree.Browser):
        return ZStack(main, BROWSER(tree.dialog(m.modal, m.snapshot)))
    if m.sheet in (Sheet.BRANCH, Sheet.STASH, Sheet.REWORD):
        return ZStack(main, name_sheet(m))
    if m.plan:
        return ZStack(main, rebase.dialog(m.plan))
    if m.resolution and m.diff and m.diff.conflict:
        return ZStack(main, merge.dialog(m.resolution, m.diff.conflict, m.diff.lines, m.diff.name))
    if m.sheet is Sheet.HELP:
        return ZStack(main, help_dialog())
    return main
