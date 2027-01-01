"""Compare log windows with ordinary text stacks through complete sessions."""

from typing import Never

import pytest

from tubame.builtin.layout import HStack, VStack
from tubame.core import (
    App,
    Color,
    FullScreen,
    Inline,
    KeyCode,
    LogView,
    Mouse,
    MouseButton,
    RichText,
    ScrollView,
    Span,
    Style,
    Text,
    Transition,
    View,
    none,
    request_scroll,
)
from tubame.core._app import Renderer
from tubame.testing import Pilot


@pytest.mark.parametrize("mode", [FullScreen(mouse=True), Inline(max_height=4)])
@pytest.mark.parametrize("offset", [None, 3, 1000])
def test_log_matches_full_stack_during_scroll_append_and_resize(mode: Inline | FullScreen, offset: int | None) -> None:
    entries = (
        "widest hidden entry " * 2,
        RichText("1", Span("️⃣", Style(bold=True)), "a\nb"),
        "",
        "a" * 17,
        "中🙂",
        "a\r\nb\n",
        "e\u0301",
        Span("link", Style(foreground=Color.red), "https://example.org"),
        "one",
        "two",
        "three",
        "four",
        "five",
    ) * 2

    def update(n: int, msg: str) -> Transition[int, str]:
        if msg == "append":
            return n + 2, none()
        if msg == "trim":
            return 4, none()
        if msg == "jump":
            return n, request_scroll("log", by=7)
        return n, request_scroll("log", by="start" if msg == "start" else "end")

    def make(optimized: bool) -> Pilot[int, str]:
        def view(n: int) -> View[Never]:
            logs = entries[:n]
            if optimized:
                return LogView(iter(logs), height=6, offset=offset).scope("log").bold()
            body = VStack(*(Text(entry) for entry in logs))
            return ScrollView(body, height=6, offset=offset, follow_focus=False).scope("log").bold()

        return Pilot(App[int, str](initial=18, view=view, update=update), mode=mode, columns=14, rows=5)

    fast, reference = make(True), make(False)
    renderer = Renderer()
    for action in (
        "initial",
        "up",
        "append",
        "narrow",
        "page_up",
        "jump",
        "wide",
        "down",
        "start",
        "page_down",
        "end",
        "append",
        "narrow",
        "up",
        "trim",
        "wide",
    ):
        for screen in (fast, reference):
            if action == "narrow":
                screen.resize(4, 3)
            elif action == "wide":
                screen.resize(51, 10)
            elif action in ("up", "down"):
                if isinstance(mode, FullScreen):
                    screen.mouse(Mouse(0, 0, MouseButton.WHEEL_UP if action == "up" else MouseButton.WHEEL_DOWN))
            elif action in ("page_up", "page_down"):
                screen.press(KeyCode.PAGE_UP if action == "page_up" else KeyCode.PAGE_DOWN)
            elif action != "initial":
                screen.send(action)
        assert fast.size == reference.size
        size = fast.size
        assert fast.state.cells(size) == reference.state.cells(size), action
        full = isinstance(mode, FullScreen)
        actual = renderer.render(fast.state, mode, size.width + int(not full), size.height)[1]
        assert actual == reference.state.cells(size, fill=full), action


def test_hidden_width_controls_adjacent_content_and_wheel_region() -> None:
    logs = ("widest", *map(str, range(100)))
    view = HStack(LogView(logs, height=2), Text("!"))
    screen = Pilot(App[int, int](initial=0, view=lambda _: view, update=lambda n, _: (n, none())), columns=20, rows=2)
    assert screen.lines[0] == "98    !"
    screen.mouse(Mouse(5, 0, MouseButton.WHEEL_UP))
    assert screen.lines[0] == "95    !"
    screen.mouse(Mouse(6, 0, MouseButton.WHEEL_UP))
    assert screen.lines[0] == "95    !"
