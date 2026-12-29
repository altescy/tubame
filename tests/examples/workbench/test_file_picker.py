import os
from dataclasses import replace
from pathlib import Path

import pytest

from examples.workbench.file_picker import PAGE, Action, Filter, Model, Toggle, encode, scan, update, view
from tubame import Done


def test_scanning_matching_and_selection(tmp_path: Path) -> None:
    for i in range(PAGE + 1):
        (tmp_path / f"{i} space.py").touch()
    (tmp_path / ".hidden").touch()
    (tmp_path / "link").symlink_to(tmp_path / "0 space.py")
    small = scan(tmp_path, hidden=False, limit=PAGE)
    assert small.truncated
    assert len(small.names) == PAGE
    full = scan(tmp_path, hidden=False, limit=100)
    assert len(full.names) == PAGE + 1
    state = Model(full)
    for msg in (Action.NEXT, Toggle("8 space.py"), Filter("0 PY"), Action.MARK, Filter("none")):
        step = update(state, msg)
        assert not isinstance(step, Done)
        state = step[0]
    assert state.page == 0
    assert state.selected == {"8 space.py", "0 space.py"}
    assert update(state, Action.CANCEL) == Done(state)
    assert update(state, Action.ACCEPT) == Done(replace(state, accepted=True))
    assert encode(state, nul=False).splitlines() == [os.fsencode(tmp_path / n) for n in sorted(state.selected)]


def test_multiline_filename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = "first\nlast"
    (tmp_path / name).touch()
    m = Model(scan(tmp_path, hidden=False, limit=1), selected=frozenset({name}))
    view(m)
    monkeypatch.setattr("sys.stdout.isatty", lambda: False)
    with pytest.raises(ValueError, match="print0"):
        encode(m, nul=False)
    assert encode(m, nul=True) == os.fsencode(tmp_path / name) + b"\0"
