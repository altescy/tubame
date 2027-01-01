"""Test application-facing design rules without freezing a list of signatures."""

import ast
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Never, assert_type

import pytest

import tubame
from tubame import core
from tubame.builtin.layout import VStack
from tubame.builtin.widgets import Button
from tubame.core import App, Done, FocusGroup, FocusPath, Key, KeyCode, ScrollView, State, View

PUBLIC = {
    "tubame.core",
    "tubame.core.layout",
    "tubame.core.style",
    "tubame.builtin.layout",
    "tubame.builtin.content",
    "tubame.builtin.widgets",
    "tubame.builtin.effects",
    "tubame.builtin.selection",
    "tubame.builtin.shortcuts",
}


def test_facade_exports_and_examples() -> None:
    examples = Path(__file__).resolve().parents[2] / "examples"
    sources = [path for path in examples.glob("*/src/**/*.py") if not path.name.startswith("._")]
    assert sources, "example sources are required"
    for path in sources:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "tubame":
                assert node.module in PUBLIC, path
                assert {alias.name for alias in node.names} <= set(import_module(node.module).__all__), path
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == "tubame":
                        assert alias.name in PUBLIC, path


def test_identity_navigation_and_viewport_are_independent() -> None:
    def pane(name: str, grouped: bool) -> View[str]:
        body = ScrollView(
            VStack(Button("a", "First", on_press="a"), Button("b", "Last", on_press="b")).bold(), height=1
        )
        return FocusGroup(name, body) if grouped else body.scope(name)

    def view(grouped: bool) -> View[str]:
        return VStack(pane("left", grouped), pane("right", grouped))

    app = App[bool, str](initial=False, view=view, update=lambda m, _: Done(m))
    path: FocusPath = ("left", "b")
    for grouped in (False, True):
        state = app.snapshot(grouped, focus=path)
        assert_type(state, State[bool, str])
        assert_type(state.focus, FocusPath | None)
        assert state.focus == path
        move = app.key(state, Key(KeyCode.DOWN))
        assert not isinstance(move, Done)
        assert move[0].focus == (path if grouped else ("right", "a"))
        tab = app.key(state, "\t")
        assert not isinstance(tab, Done)
        assert tab[0].focus == ("right", "a")


def test_empty_composition_and_covariance() -> None:
    from tubame.builtin.layout import Grid, HStack, ZStack
    from tubame.core import Command, Group, batch, none
    from tubame.core.layout import Stack

    assert_type(VStack(), View[Never])
    assert_type(HStack(gap=2), View[Never])
    assert_type(Grid(columns=2), View[Never])
    assert_type(ZStack(), View[Never])
    assert_type(Group(Stack("y")), View[Never])
    assert_type(batch(), Command[Never])
    assert_type(batch().map(str.upper), Command[str])
    children: list[View[int]] = []
    assert_type(VStack(*children), View[int])
    assert_type(VStack(Button("a", "A", on_press=1), Button("b", "B", on_press="b")), View[int | str])
    assert batch() == none()
    for empty in (VStack(), HStack(), Grid(), ZStack(), Group(Stack("y"))):
        assert empty.is_passive
        assert (
            App[int, int](initial=0, view=lambda _, empty=empty: empty, update=lambda n, _: Done(n))
            .start()
            .lines(core.Size(10, 3))
            == ()
        )


def test_public_module_boundary() -> None:
    package = Path(tubame.__file__).parent
    modules = set[str]()
    for file in package.rglob("*.py"):
        path = file.relative_to(package).with_suffix("")
        parts = path.parts[:-1] if path.name == "__init__" else path.parts
        if not any(segment.startswith("_") for segment in parts):
            modules.add(".".join(("tubame", *parts)))
    assert modules == PUBLIC | {"tubame", "tubame.builtin", "tubame.testing"}
    for name in ("tubame", "tubame.builtin"):
        assert all(k.startswith("_") or isinstance(v, ModuleType) for k, v in vars(import_module(name)).items())
    for name in PUBLIC | {"tubame.testing"}:
        module = import_module(name)
        exposed = {k for k, v in vars(module).items() if not k.startswith("_") and not isinstance(v, ModuleType)}
        assert sorted(module.__all__) == sorted(exposed), name
        if name.startswith("tubame.builtin."):
            assert exposed.isdisjoint(core.__all__)
        if name.startswith("tubame.core."):
            for key in exposed.intersection(core.__all__):
                assert getattr(module, key) is getattr(core, key)
    assert not hasattr(core, "Divider")
    assert not hasattr(core.layout, "FrameLayout")


def test_key_arguments_are_interchangeable_without_bypassing_dispatch() -> None:
    from tubame.builtin.widgets import TextField
    from tubame.core import Mouse, MouseButton, Size
    from tubame.testing import Pilot

    body = (
        TextField("field", "", on_change=str)
        .bind(KeyCode.ENTER, 1)
        .bind("x", 2)
        .bind(Key("x", ctrl=True), 3)
        .bind(MouseButton.WHEEL_UP, 4)
    )
    assert_type(body, View[int | str])
    app = App[int | str, int | str](initial=0, view=lambda _: body, update=lambda _, n: Done(n))
    state = app.start()
    for key in ("\r", "\n", KeyCode.ENTER, Key(KeyCode.ENTER)):
        assert app.key(state, key) == Done(1)
        screen = Pilot(app)
        screen.press(key)
        assert screen.done and screen.state.model == 1
    assert app.key(state, "x") == Done("x")
    assert app.key(state, "\x18") == Done(3)
    assert app.mouse(state, Mouse(0, 0, MouseButton.WHEEL_UP), size=Size(10, 1)) == Done(4)
    shortcut = body.bind("x", None, priority=True)
    assert_type(shortcut, View[int | str | None])
    priority = App[int | str | None, int | str | None](initial=0, view=lambda _: shortcut, update=lambda _, n: Done(n))
    assert priority.key(priority.start(), "x") == Done(None)
    with pytest.raises(ValueError, match="one decoded character"):
        body.bind("Enter", 5)


def test_control_identity_and_message_arguments() -> None:
    from inspect import Parameter, signature

    from tubame.builtin import widgets

    actions = {
        "on_press": (core.Pressable, core.PressableRows, widgets.Button),
        "on_change": (
            core.EditableText,
            widgets.TextField,
            widgets.TextArea,
            widgets.Checkbox,
            widgets.Switch,
            widgets.RadioGroup,
            widgets.Select,
            widgets.Tabs,
        ),
        "on_select": (widgets.ListView, widgets.Table, widgets.Tree),
        "on_submit": (widgets.Form,),
        "on_dismiss": (widgets.Dialog,),
        "on_confirm": (widgets.Alert,),
    }
    for action, factories in actions.items():
        for factory in factories:
            params = signature(factory).parameters
            # Bare rows have one path per item. A surrounding group can add a scope.
            assert next(iter(params)) == ("items" if factory is core.PressableRows else "id"), factory
            assert params[action].kind == Parameter.KEYWORD_ONLY, factory
            assert params[action].default is Parameter.empty, factory
    for factory in (core.PressableRows, widgets.ListView, widgets.Table):
        assert signature(factory).parameters["key"].kind == Parameter.KEYWORD_ONLY
    for factory in (core.FocusGroup, core.Scope):
        assert next(iter(signature(factory).parameters)) == "name"


def test_layout_factories_hide_storage_and_share_view_defaults() -> None:
    from tubame.core import Alignment, Child, Layout, Proposal, Size
    from tubame.core.layout import Layers, Tracks, expand, frame, padding

    assert_type(frame(), Layout)
    assert_type(expand(), Layout)
    assert_type(padding(), Layout)
    assert Tracks() == Tracks(columns=None, min_width=20, gap=0, alignment=Alignment.top_leading)
    assert Layers() == Layers(alignment=Alignment.center, base_only=False)
    child = Child(lambda _: Size(1, 1))
    for layout in (frame(), expand(), padding()):
        for children in ((), (child, child)):
            with pytest.raises(ValueError, match="exactly one child"):
                layout(Proposal(), children)


def test_keyword_boundaries_and_shared_key_annotations() -> None:
    from inspect import Parameter, signature
    from typing import get_type_hints

    from tubame.core import FullScreen, Inline, Mouse, ResolvedStyle, Style, Symbols, Theme
    from tubame.testing import Pilot

    for config in (App, FullScreen, Inline, Style, ResolvedStyle, Symbols, Theme):
        assert all(p.kind == Parameter.KEYWORD_ONLY for p in signature(config).parameters.values())
    for event in (Key, Mouse):
        for name in ("ctrl", "alt", "shift"):
            assert signature(event).parameters[name].kind == Parameter.KEYWORD_ONLY
    app = App[int, int]
    for send in (app.key, app.mouse, app.paste, app.send):
        assert signature(send).parameters["size"].kind == Parameter.KEYWORD_ONLY
    assert get_type_hints(app.key)["key"] == get_type_hints(Pilot[int, int].press)["keys"]
    assert get_type_hints(View[int].bind)["key"] == str | KeyCode | Key | core.MouseButton


@pytest.mark.parametrize("depth", [core.ColorDepth.MONO, core.ColorDepth.TRUECOLOR])
@pytest.mark.parametrize("disabled", [False, True])
@pytest.mark.parametrize("focus", [None, ("other",)])
def test_public_action_can_match_a_standard_button(
    depth: core.ColorDepth, disabled: bool, focus: FocusPath | None
) -> None:
    from tubame.core import ControlState, Palette, Pressable, Style, Text, Theme

    theme = Theme.dark()

    def label(state: ControlState) -> View[Never]:
        prefix = "-" if state.disabled else state.theme.symbols.focus if state.focused else " "
        text = "[日本]" if state.monochrome else " 日本 "
        return Text(prefix + text + " " * state.theme.control_gap).style(
            Style(
                foreground=Palette.primary if state.focused else Palette.secondary,
                background=None if state.focused else Palette.surface,
                bold=True,
                reverse=True if state.focused else None,
            )
        )

    standard = Button("open", "日本", on_press=1)
    custom = Pressable("open", label, on_press=1, hit_area="glyphs")

    def snapshot(action: View[int]) -> State[int, int]:
        body = VStack(action.disabled(disabled), Button("other", "Next", on_press=2))
        app = App[int, int](initial=0, view=lambda _: body, update=lambda _, m: Done(m), theme=theme, color_depth=depth)
        return app.snapshot(0, focus=focus)

    a, b = snapshot(standard), snapshot(custom)
    for width in (5, 9):
        size = core.Size(width, 5)
        assert a.cells(size) == b.cells(size)
        for y in range(3):
            for x in range(width):
                assert a.hit_test(size, x, y) == b.hit_test(size, x, y)


def test_glyph_hits_exclude_unpainted_cells_and_keep_literal_spaces() -> None:
    from tubame.core import Pressable, Size, Text

    size = Size(4, 4)
    label = Text("abcdx ")
    body = VStack(Pressable("text", label, on_press=1, hit_area="glyphs"), Pressable("box", label, on_press=2))
    app = App[int, int](initial=0, view=lambda _: body, update=lambda _, n: Done(n))
    state = app.start()
    assert state.hit_test(size, 1, 1) == ("text",)
    assert state.hit_test(size, 2, 1) is None
    assert state.hit_test(size, 2, 3) == ("box",)
    invalid = Pressable("bad", label.padding(), on_press=1, hit_area="glyphs")
    with pytest.raises(ValueError, match="Text"):
        App[int, int](initial=0, view=lambda _: invalid, update=lambda _, n: Done(n)).start().cells(size)


def test_focus_target_query_does_not_evaluate_content() -> None:
    from tubame.core import PressableRows, Text

    def fail(_: int, state: core.ControlState) -> View[Never]:
        raise AssertionError("queried a row builder")

    rows = PressableRows(range(1000), key=str, content=fail, on_press=int)
    assert rows.has_focus_targets
    assert not rows.disabled().has_focus_targets
    bound = Text("Info").bind("q", 0)
    assert not bound.is_passive and not bound.has_focus_targets


def test_public_import_index_covers_each_feature() -> None:
    import re

    guide = (Path(__file__).resolve().parents[2] / "docs/users/api.md").read_text()
    index = guide.split("### Combining standard helpers", 1)[0]

    def names(text: str) -> set[str]:
        return set(re.findall(r"`(\w+)`", text))

    def row(label: str) -> set[str]:
        return names(index.split(f"| {label} | ", 1)[1].split("|", 1)[0])

    core_table, extensions = index.split("### Core\n", 1)[1].split("\n\n`tubame.core.layout`", 1)
    assert names(core_table) == set(core.__all__)
    assert row("Geometry") | names(extensions.split("`tubame.core.style`", 1)[0]) == set(core.layout.__all__)
    assert row("Presentation") == set(core.style.__all__)
    for module in sorted(PUBLIC | {"tubame.testing"}):
        if not module.startswith("tubame.core"):
            assert row(f"`{module}`") == set(import_module(module).__all__), module
