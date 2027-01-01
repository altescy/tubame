"""A scoped browser for the paths in one repository snapshot."""

from dataclasses import dataclass, replace

from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Dialog, Tree, TreeNode
from tubame.core import Text, View

from gitstage.repository import cli, records


@dataclass(frozen=True)
class Browser:
    expanded: frozenset[str] = frozenset()
    directory: bytes | None = None


@dataclass(frozen=True)
class Toggle:
    key: str
    opened: bool


@dataclass(frozen=True)
class Choose:
    target: bytes | records.Entry


type Input = Toggle | Choose | None


def toggle(browser: Browser, event: Toggle) -> Browser:
    keys = browser.expanded
    return replace(browser, expanded=keys | {event.key} if event.opened else keys - {event.key})


def nodes(snapshot: records.Snapshot) -> tuple[TreeNode[bytes | records.Entry], ...]:
    """Build deepest folders first. Keys use raw paths, even for escaped labels."""
    folders: dict[bytes, list[TreeNode[bytes | records.Entry]]] = {b"": []}
    for entry in snapshot.flat():
        parent, _, name = entry.raw.rpartition(b"/")
        folder = parent
        while folder not in folders:
            folders[folder] = []
            folder = folder.rpartition(b"/")[0]
        label = f"{cli.display(name)}  [{entry.section}]"
        folders[parent].append(TreeNode(entry.section + ":" + entry.raw.hex(), label, entry))
    for children in folders.values():
        children.reverse()
    for folder in sorted(folders, reverse=True):
        if folder:
            parent, _, name = folder.rpartition(b"/")
            folders[parent].append(
                TreeNode(folder.hex(), cli.display(name) + "/", folder, tuple(reversed(folders[folder])))
            )
    return tuple(reversed(folders[b""]))


def dialog(browser: Browser, snapshot: records.Snapshot) -> View[Input]:
    tree: View[Input] = Tree(
        "paths",
        nodes(snapshot),
        expanded=browser.expanded,
        on_toggle=Toggle,
        on_select=Choose,
        height=9,
    )
    body = VStack(tree, Text("Space expand · Enter jump or stage folder · Esc close")).frame(max_width=78)
    return Dialog("tree", body, title="Changed paths", on_dismiss=None, padding=1)
