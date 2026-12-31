import subprocess
from pathlib import Path

import pytest
from tubame import Done, KeyCode, Mouse, MouseButton, Size, Theme
from tubame.testing import Pilot

from review import git, session
from review.main import application
from review.model import Marks
from tests.emulator import Emulator, requires_tmux


def run(folder: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    run(tmp_path, "init", "-q")
    path = tmp_path / "one file"
    path.write_text("original\n")
    run(tmp_path, "add", ".")
    path.write_text("modified\n")
    (tmp_path / "two").write_text("second\n")
    return tmp_path


def test_sides_and_resume(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    index = repo / ".git/index"
    before = index.read_bytes()
    first = git.scan(repo)
    staged, working, new = first.hunks
    assert [h.side for h in first.hunks] == ["Staged", "Working", "New"]
    assert staged.path == working.path == "one file"
    assert working.lines == ("-original", "+modified")
    marks = Marks(frozenset((staged.key, working.key)), frozenset((new.key,)))
    path = tmp_path_factory.mktemp("state") / "marks"
    session.write(path, marks)
    assert "modified" not in path.read_text()
    (repo / "one file").write_text("revised\n")
    fresh = git.scan(repo)
    app = application(repo, fresh, session.read(path), Theme())
    assert app.initial.index == 1
    assert app.initial.marks == Marks(frozenset((staged.key,)), marks.flagged)
    assert before == index.read_bytes()


def test_conflicting_decisions_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "progress.marks"
    key = "a" * 64
    path.write_text(f"+{key}\n!{key}\n", encoding="ascii")
    with pytest.raises(ValueError, match="Invalid review file"):
        session.read(path)


def test_files(repo: Path) -> None:
    (repo / "escape").write_bytes(b"\x1b[2J\n")
    (repo / "link").symlink_to("missing")
    (repo / "empty").touch()
    (repo / "data").write_bytes(b"\x00")
    (repo / "large").write_bytes(b"x" * (git.MAX_NEW + 1))
    changes = {h.path: h for h in git.scan(repo).hunks}
    assert changes["large"].blocked
    assert changes["link"].lines == ("+Link to missing",)
    assert "Binary" in changes["data"].lines[0]
    assert "\x1b" not in changes["escape"].lines[0]
    assert changes["empty"].lines == ("Empty file",)


def test_navigation(repo: Path) -> None:
    (repo / "two").write_text("".join(f"line {i}\n" for i in range(500)))
    app = application(repo, git.scan(repo), Marks(), Theme.dark())
    screen = Pilot(app, columns=100, rows=14)
    screen.expect_text("Space check")
    screen.press("f")
    screen.expect_text("f unflag")
    screen.press("n", " ", "u", "/", "t", "w", "o", KeyCode.ENTER, KeyCode.END)
    model = screen.state.model
    assert model.index == 2
    assert len(model.marks.flagged) == 1 and not model.marks.done
    for width in (46, 100):
        screen.resize(width, 14)
        screen.expect_text("line 499")
        assert "q quit" in screen.lines[-1]


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_review(term: Emulator, repo: Path) -> None:
    term.launch("review", str(repo), "--no-save", height=20)
    term.see("0/3 checked")
    term.send("Space")
    term.see("+modified")
    term.send("f", "Tab")
    term.see("+second")
    term.send("Space")
    term.see("Flagged")
    term.send("Space")
    term.see("All reviewed")
    (repo / "one file").write_text("new edit\n")
    term.send("r")
    term.see("+new edit")
    term.see("2/3 checked")
    term.send("/", "t", "w", "o", "Enter")
    term.see("+second")
    term.send("q")
    term.see("PROMPT:0")


def test_staged_only(repo: Path) -> None:
    staged = git.scan(repo, staged_only=True)
    assert staged.staged_only
    assert len(staged.hunks) == 1
    assert staged.hunks[0].lines == ("+original",)
    assert session.location(repo, staged_only=True) != session.location(repo)


def test_independent_hunks(repo: Path) -> None:
    path = repo / "one file"
    original = [f"{i}\n" for i in range(40)]
    path.write_text("".join(original))
    run(repo, "add", ".")
    original[1] = "first\n"
    original[35] = "later\n"
    path.write_text("".join(original))
    a, b = git.tracked(repo, "Working")
    original[35] = "different\n"
    path.write_text("".join(original))
    c, d = git.tracked(repo, "Working")
    assert a.key == c.key and b.key != d.key


def test_clean(tmp_path: Path) -> None:
    run(tmp_path, "init", "-q")
    app = application(tmp_path, git.scan(tmp_path), Marks(), Theme())
    state = app.start()
    assert "Working tree clean" in "\n".join(state.lines(Size(80, 24)))
    assert isinstance(app.key(state, "q"), Done)


@pytest.mark.parametrize("count", [30, 150])
def test_independent_review_panes(tmp_path: Path, count: int) -> None:
    hunks = tuple(
        git.Hunk(str(i), "Working", f"module{i}.py", "Edit", tuple(f"+line {j}" for j in range(150)))
        for i in range(count)
    )
    app = application(tmp_path, git.Snapshot("main", hunks), Marks(), Theme())
    size = Size(100, 15)
    start = app.start()
    left = app.mouse(start, Mouse(2, 6, MouseButton.WHEEL_DOWN), size=size)
    assert not isinstance(left, Done)
    assert "module3.py" in left[0].lines(size)[4]
    right = app.mouse(left[0], Mouse(52, 6, MouseButton.WHEEL_DOWN), size=size)
    assert not isinstance(right, Done)
    state = right[0]
    assert start.focus == state.focus and state.model == start.model
    assert "module3.py" in state.lines(size)[4] and "+line 3" in state.lines(size)[4]
    assert state.hit_test(size, 50, 6) is None
    moved = app.key(state, "j", size=size)
    assert not isinstance(moved, Done) and "+line 4" in moved[0].lines(size)[4]
    click = app.mouse(state, Mouse(2, 12), size=size)
    assert not isinstance(click, Done)
    after = click[0].lines(size)
    assert "module3.py" in after[4] and "+line 0" in after[4]
    assert "module11.py" in after[12] and click[0].model.index == 11
    assert "module11.py" in after[2]


@pytest.mark.terminal
@pytest.mark.tmux
@requires_tmux
def test_pointer_review(term: Emulator, tmp_path: Path) -> None:
    run(tmp_path, "init", "-q")
    for i in range(36):
        (tmp_path / f"item{i:02}.txt").write_text("".join(f"record {j:02}\n" for j in range(40)))
    term.launch("review", str(tmp_path), "--no-save", height=18)
    term.see("+record 00")
    term.tmux("resize-window", "-x", "100", "-y", "18")
    term.see("item10.txt")
    term.send("\x1b[<65;55;7M")
    term.see("+record 15")
    term.send("\x1b[<65;3;7M")
    screen = term.see("item15.txt")
    assert "item03.txt" in screen.splitlines()[4] and "+record 03" in screen.splitlines()[4]
    term.send("\x1b[<0;3;12M", "\x1b[<0;3;12m")
    screen = term.see("11/36  Pending")
    assert "item10.txt" in screen.splitlines()[11] and "+record 00" in screen.splitlines()[4]
    term.send("\x1b[<65;55;7M" * 7)
    term.see("+record 33")
    term.send("\x1b[<64;55;7M" * 2)
    screen = term.see("+record 15")
    assert "+record 15" in screen.splitlines()[4]
    term.send("\x1b[<65;3;7M" * 4 + "\x1b[<0;3;12M\x1b[<0;3;12m")
    screen = term.see("23/36  Pending")
    assert "item22.txt" in screen.splitlines()[11]
    term.send("q")
    term.see("PROMPT:0")
