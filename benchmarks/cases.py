"""Deterministic headless workloads. Build fixtures once, outside the timed loop."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Never

from tubame.builtin.content import Code, Markdown
from tubame.builtin.layout import Grid, HStack, VStack
from tubame.builtin.widgets import Column, ListView, Panel, ProgressBar, Table, Tree, TreeNode
from tubame.core import (
    App,
    Color,
    ColorDepth,
    Done,
    Frame,
    FullScreen,
    Key,
    LogView,
    Proposal,
    Size,
    Span,
    State,
    Style,
    Text,
    View,
    none,
    stream,
)
from tubame.core._app import Renderer, state_key
from tubame.core._render.cells import wrap
from tubame.core._render.geometry import solve
from tubame.core._runtime import drive
from tubame.core._terminal.input import Decoder
from tubame.core._terminal.screen import Alternate, Screen
from tubame.core._view.core import project

from .panes import panes

type Operation = Callable[[], object]

UPDATES = ("cold", "same", "edit", "scroll", "resize", "dense", "rebuild", "subtree")

CASES = {
    **{
        f"{path}.{scenario}": f"Two {'panel' if scenario == 'subtree' else 'table'} draws ({scenario}, {path})"
        for path in ("fresh", "session")
        for scenario in UPDATES
    },
    "wrap.ascii": "Wrap ASCII text occupying one viewport",
    "wrap.unicode": "Wrap mixed CJK, combining marks and ASCII",
    "wrap.japanese": "Wrap Japanese status messages with numbered ASCII paths",
    "layout.grid": "Solve a pre-projected responsive grid",
    "render.grid": "Project, measure and paint the same grid",
    "render.styled": "Paint styled Unicode text and links into a full frame",
    "content.python": "Highlight and render Python source with line numbers",
    "content.markdown": "Parse and render Markdown with fenced code",
    "diff.equal": "Compare independent equal frames and emit no output",
    "diff.sparse": "Compare and encode one changed cell in the middle row",
    "diff.dense": "Compare and encode changes on every row",
    "inline.cycle": "Reserve, grow, shrink, regrow and clear an inline screen",
    "build.bindings": "Build two interactive panes with 40 chained key bindings",
    "build.list": "Construct a keyed ListView from existing records",
    "render.list": "Render the last focused list item",
    "render.table": "Render a three-column table at its last row",
    "render.tree": "Render an expanded tree at its last leaf",
    "build.log": "Construct a log view from existing records",
    "render.log": "Wrap and paint the tail of a log",
    "input.hit": "Hit-test a visible list row with the last item focused",
    "input.decode": "Decode one UTF-8 character, arrow and SGR press per item",
    "input.tab": "Route Tab from the last list item to the first",
    "events.dispatch": "Run a finite subscription through the driver with a no-op draw",
    "events.render": "Run the same subscription with full frame snapshots",
}


@dataclass(frozen=True, slots=True)
class Config:
    width: int = 80
    height: int = 24
    items: int = 100

    def __post_init__(self) -> None:
        if self.width < 8 or self.height < 3 or self.items < 1:
            raise ValueError("expected width >= 8, height >= 3 and items >= 1")

    @property
    def size(self) -> Size:
        return Size(self.width, self.height)


def _state(view: View[int]) -> State[int, int]:
    return App[int, int](initial=0, view=lambda _: view, update=lambda _, n: Done(n)).start()


def _grid(size: Size) -> View[Never]:
    count = max(1, size.width // 20) * max(1, size.height // 4)
    return Grid(
        *(Panel(VStack(Text(f"Job {i}").bold(), ProgressBar((i % 11) / 10))) for i in range(count)), min_width=20
    )


def _frames(size: Size, change: str) -> tuple[Frame, Frame]:
    def frame(changed: bool) -> Frame:
        def row(y: int) -> View[Never]:
            modified = changed and (change == "dense" or change == "sparse" and y == size.height // 2)
            return Text(
                Span(f"{y % 1000:03d}", Style(bold=True)), ("." * (size.width - 4)) + ("!" if modified else ".")
            )

        return _state(VStack(*(row(y) for y in range(size.height)))).cells(size, fill=True)

    return frame(False), frame(True)


def _output(size: Size, name: str) -> Operation:
    if name == "inline.cycle":
        rows, _ = _frames(Size(size.width - 1, size.height), "equal")

        def cycle() -> bytes:
            writes: list[str] = []
            screen = Screen(writes.append, 1, full=False, keep=False, depth=ColorDepth.TRUECOLOR)
            screen.enter()
            for frame in (rows[:1], rows, rows[:2], rows):
                screen.draw(frame, grow_limit=size.height)
            screen.leave()
            return "".join(writes).encode()

        return cycle
    before, after = _frames(size, name.removeprefix("diff."))
    renderer = Alternate()
    return lambda: renderer.render(before, after, ColorDepth.TRUECOLOR).encode()


def _events(config: Config, render: bool) -> Operation:
    size = config.size

    async def source() -> AsyncIterator[int]:
        for i in range(1, config.items + 1):
            yield i

    app = App[int, int](
        initial=0,
        view=lambda n: Text(f"Progress: {n}"),
        update=lambda _, n: Done(n) if n == config.items else (n, none()),
        subscriptions=lambda _: (stream("progress", source),),
    )

    def draw(state: State[int, int]) -> None:
        if render:
            state.cells(size, fill=True)

    return lambda: asyncio.run(drive(app, app.start(), draw, lambda _: nullcontext()))


def _collection(name: str, config: Config) -> Operation:
    size = config.size
    items = tuple(range(config.items))

    def label(i: int) -> str:
        return f"Job {i:06d}"

    def content(i: int) -> View[Never]:
        return Text(label(i))

    def build() -> View[int]:
        return ListView("rows", items, key=str, content=content, on_select=int, height=size.height)

    if name == "build.list":
        return build
    if name in ("build.log", "render.log"):
        logs = tuple(f"{label(i)}: processing 日本語 and ASCII" for i in items)
        if name == "build.log":
            return lambda: LogView(logs, height=size.height)
        state = _state(LogView(logs, height=size.height))
    else:
        if name == "render.table":
            columns = (
                Column[int]("ID", lambda i: Text(str(i))),
                Column[int]("Name", content),
                Column[int]("Status", lambda _: Text("OK")),
            )
            view = Table("rows", items, key=str, columns=columns, on_select=int, height=size.height - 1)
        elif name == "render.tree":
            root = TreeNode("root", "Tasks", -1, tuple(TreeNode(str(i), label(i), i) for i in items))
            view = Tree(
                "rows",
                (root,),
                expanded=frozenset({"root"}),
                on_toggle=lambda _key, _opened: -1,
                on_select=int,
                height=size.height,
            )
        else:
            view = build()
        state = _state(view).focused("rows", str(items[-1]))
    if name == "input.hit":
        return lambda: state.hit_test(size, 0, 0)
    if name == "input.tab":
        key = Key("\t")
        return lambda: state_key(state, key)
    return lambda: state.cells(size, fill=True)


def _updates(config: Config, scenario: str, cached: bool) -> Operation:
    """Measure an A/B/A cycle as a pair, ending at the original state."""
    items = tuple(range(config.items))
    last = items[-1]
    mode = FullScreen()
    renderer = Renderer()

    def build(changed: bool) -> State[int, int]:
        if scenario == "subtree":
            # Independent projections must match by value, even on a cache hit.
            panel = VStack(
                *(
                    HStack(Text(f"{i:03}"), Text(f"変更 {i}: hello world").expand(), gap=1)
                    for i in range(min(config.items, config.height - 1))
                )
            )
            return _state(VStack(Text("Busy" if changed else "Ready"), panel))

        def name(i: int) -> View[Never]:
            if changed and (scenario == "dense" or scenario in ("edit", "rebuild") and i == max(0, last - 1)):
                return Text(f"New {i:06d}")
            return Text(f"Job {i:06d}")

        columns = (
            Column[int]("ID", lambda i: Text(str(i))),
            Column[int]("Name", name),
            Column[int]("Status", lambda _: Text("OK")),
        )
        view = Table("rows", items, key=str, columns=columns, on_select=int, height=config.height - 1)
        focus = max(0, last - 1) if changed and scenario == "scroll" else last
        return _state(view).focused("rows", str(focus))

    a = build(False)
    b = build(True)
    size = config.size
    other = Size(max(1, size.width - 8), size.height) if scenario == "resize" else size

    def draw(state: State[int, int], extent: Size) -> Frame:
        if not cached:
            return state.cells(extent, fill=True)
        session = Renderer() if scenario == "cold" else renderer
        return session.render(state, mode, extent.width, extent.height)[1]

    def pair() -> Frame:
        draw(build(True) if scenario == "rebuild" else b, other)
        return draw(build(False) if scenario == "rebuild" else a, size)

    return pair


def prepare(name: str, config: Config) -> Operation:
    """Return one repeatable operation. Each call starts from equivalent state."""
    if name not in CASES:
        raise ValueError(f"unknown workload: {name}")
    size = config.size
    if name == "build.bindings":
        return lambda: panes(config.items, 0)
    if name.startswith(("fresh.", "session.")):
        path, scenario = name.split(".")
        return _updates(config, scenario, path == "session")
    if name == "wrap.japanese":
        # Distinct file names interleave narrow ASCII and wide Japanese characters.
        paths = "".join(
            f"src/設定{i:04}.py: ファイルを更新しました。 " for i in range(max(1, size.width * size.height // 42))
        )
        spans = (Span(paths),)
        proposal = Proposal(size.width)
        return lambda: wrap(spans, proposal)
    if name.startswith("wrap."):
        chunk = "abcd" if name == "wrap.ascii" else "日e\u0301x"
        spans = (Span(chunk * (size.width * size.height // 4)),)
        proposal = Proposal(size.width)
        return lambda: wrap(spans, proposal)
    if name.endswith(".grid"):
        grid = _grid(size)
        if name == "layout.grid":
            root = project(grid, None).root
            bounds = Proposal(size.width, size.height)
            return lambda: solve(root, bounds)
        state = _state(grid)
        return lambda: state.cells(size, fill=True)
    if name == "render.styled":
        mark = Span("日本", Style(foreground=Color.red, bold=True), "https://example.org")
        row = Text(*((mark, "text") * (size.width // 8)))
        styled = _state(VStack(*(row for _ in range(size.height))))
        return lambda: styled.cells(size, fill=True)
    if name.startswith("content."):
        snippet = "def square(x):\n    return x * x\n"
        if name == "content.python":
            source = snippet * config.items
            return lambda: _state(Code(source, language="python", line_numbers=True)).cells(size)
        document = ("# Example\n- **Square**\n```python\n" + snippet + "```\n") * config.items
        return lambda: _state(Markdown(document)).cells(size)
    if name.startswith(("diff.", "inline.")):
        return _output(size, name)
    if name.startswith("events."):
        return _events(config, name == "events.render")
    if name == "input.decode":
        payload = "日\x1b[A\x1b[<0;3;2M".encode() * config.items
        return lambda: Decoder().feed(payload)
    return _collection(name, config)
