from tests.support.views import snapshot
from tubame.builtin.content import Markdown
from tubame.core import App, Done, Size, Text


def test_blocks_and_inline_styles() -> None:
    source = (
        "# Heading ###\n- **one** and *two*\n> `tip`\n1. [go](https://example.com)\n\n~~~py\n# literal\npass\n~~~~\n"
    )
    app = App[int, int](initial=0, view=lambda _: Markdown(source), update=lambda n, _: Done(n))
    state = app.start()
    size = Size(70, 12)
    assert [line.rstrip() for line in state.lines(size)] == [
        "Heading",
        "• one and two",
        "│ tip",
        "1. go",
        "",
        "# literal",
        "pass",
    ]
    cells = state.cells(size)
    assert cells[0][0].style.bold and cells[1][2].style.bold
    assert cells[1][-1].link is None and cells[1][10].style.italic
    assert cells[3][3].link == "https://example.com"
    assert cells[5][0].style.dim and cells[6][0].style.bold


def test_invalid_link_and_custom_parser() -> None:
    raw = "[x](data:abc)"
    app = App[int, int](initial=0, view=lambda _: Markdown(raw), update=lambda n, _: Done(n))
    assert app.start().lines(Size(44, 1)) == (raw,)
    assert snapshot(Markdown(raw, parser=Text)).cells(Size(44, 1)) == snapshot(Text(raw)).cells(Size(44, 1))


def test_task_list_rule_and_fence_renderer() -> None:
    def fence(source: str, language: str):
        return Text(f"{language}: {source}")

    app = App[int, int](
        initial=0,
        view=lambda _: Markdown("- [ ] a\n- [X] **b**\n---\n```py\npass\n```", code_block=fence),
        update=lambda m, _: Done(m),
    )
    state = app.start()
    assert [line.rstrip() for line in state.lines(Size(10, 4))] == ["[ ] a", "[x] b", "─" * 10, "py: pass"]
    assert state.cells(Size(10, 4))[1][4].style.bold


def test_repeated_fences_distinguish_languages_and_call_each_adapter() -> None:
    source = "pass\n```py\npass\n```\n```\npass\n```\n```py\npass\n```"
    app = App[int, int](initial=0, view=lambda _: Markdown(source), update=lambda n, _: Done(n))
    frame = app.start().cells(Size(4, 4))
    assert [bool(row[0].style.bold) for row in frame] == [False, True, False, True]
    calls: list[tuple[str, str]] = []

    def fence(body: str, language: str):
        calls.append((body, language))
        return Text(body)

    Markdown(source, code_block=fence)
    assert calls == [("pass", "py"), ("pass", ""), ("pass", "py")]


def test_heading_closing_hashes_require_a_separator_and_only_trailing_space() -> None:
    gap = " " * 16000
    source = f"# a{gap}z\n# Title \t ###  \t\n# C###  \n# T  \n# T # z"
    app = App[int, int](initial=0, view=lambda _: Markdown(source), update=lambda n, _: Done(n))
    assert app.start().lines(Size(16004, 5)) == tuple(
        t.ljust(16002) for t in ("a" + gap + "z", "Title", "C###  ", "T  ", "T # z")
    )
