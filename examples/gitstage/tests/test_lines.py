"""Exercise line selection through Pilot and inspect Git's actual index bytes."""

import asyncio
from pathlib import Path

from tubame.core import KeyCode

from gitstage.repository import cli
from tests.conftest import run
from tests.support import open_screen


def test_pick_added_line_then_reverse_it(repo: Path) -> None:
    path = repo / "hello.txt"
    edited = b"original\nfirst\nsecond\tline\nthird\n"
    path.write_bytes(edited)
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, "j")
    screen.expect_text("Line 2/3")
    screen.expect_focus("lines", "3")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"original\nsecond\tline\n"
    asyncio.run(screen.run_job(key="diff"))
    screen.press("s")
    asyncio.run(screen.run_job(key="diff"))
    screen.press(KeyCode.ENTER, KeyCode.ENTER, " ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"original\n"
    assert path.read_bytes() == edited


def test_backward_range_includes_only_the_replacement(repo: Path) -> None:
    (repo / "hello.txt").write_bytes(b"new\nextra\n")
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, "j", "v", "k")
    screen.expect_text("Range 1/3")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"new\n"


def test_unstage_a_deletion_without_removing_an_addition(repo: Path) -> None:
    run(repo, "add", "hello.txt")
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, " ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"original\nrevised\n"
    assert (repo / "hello.txt").read_bytes() == b"revised\n"


def test_partial_final_hunk_keeps_missing_newline(repo: Path) -> None:
    path = repo / "hello.txt"
    path.write_bytes(b"original\nextra\nfinal")
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, "j", " ")
    asyncio.run(screen.run_job(key="mutate"))
    assert cli.git(repo, "show", ":hello.txt") == b"original\nfinal"


def test_line_focus_scrolls_and_escape_returns_to_file(repo: Path) -> None:
    (repo / "hello.txt").write_text("original\n" + "".join(f"line {i}\n" for i in range(40)))
    screen = open_screen(repo, rows=12)
    screen.press(KeyCode.ENTER, KeyCode.ENTER)
    for _ in range(25):
        screen.press("j")
    screen.expect_text("› +line 25")
    screen.press(KeyCode.ESCAPE)
    screen.expect_text("Hunk 1/1")
    screen.press(KeyCode.ESCAPE)
    screen.expect_focus("status", "unstaged:hello.txt")
    assert not screen.jobs


def test_click_a_changed_line(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER)
    y = next(i for i, line in enumerate(screen.lines) if "+revised" in line)
    screen.click(screen.lines[y].index("+revised"), y)
    screen.expect_text("Line 2/2")
    screen.expect_focus("lines", "2")
    assert not screen.jobs


def test_cannot_append_after_an_unterminated_line(repo: Path) -> None:
    path = repo / "hello.txt"
    path.write_bytes(b"original")
    run(repo, "commit", "-am", "remove newline")
    path.write_bytes(b"replacement\n")
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, "j", " ")
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("Select the entire replacement")
    assert cli.git(repo, "show", ":hello.txt") == b"original"
    assert path.read_bytes() == b"replacement\n"


def test_stale_selection_never_stages_a_new_edit(repo: Path) -> None:
    screen = open_screen(repo)
    screen.press(KeyCode.ENTER, KeyCode.ENTER, "v", "j")
    (repo / "hello.txt").write_text("another edit\n")
    screen.press(" ")
    asyncio.run(screen.run_job(key="mutate"))
    screen.expect_text("out of date")
    assert cli.git(repo, "show", ":hello.txt") == b"original\n"
