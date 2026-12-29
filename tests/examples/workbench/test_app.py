from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

from examples.workbench import csv_viewer, main
from tubame import Done, Key, KeyCode, Size, Theme
from tubame.testing import Pilot


def test_report_and_exclusive_export(tmp_path: Path) -> None:
    model = csv_viewer.application(["City,Country", "Osaka,Japan", "Kyoto,Japan", "Seoul,Korea"]).initial
    text = main.report("trip", replace(model, query="japan"))
    assert text.index("Kyoto") < text.index("Osaka") and "Seoul" not in text
    path = tmp_path / "notes.md"
    main.save(path, text)
    with pytest.raises(FileExistsError):
        main.save(path, "replacement")
    assert path.read_text() == text


def test_outline_uses_latest_draft_and_restores_focus() -> None:
    app = main.author("Start")
    state = app.start()
    for key in ("\r", "#", " ", "A", "\x06"):
        step = app.key(state, key)
        assert not isinstance(step, Done)
        state = step[0]
    assert state.model.index is not None
    assert state.focus == ("index", "query")
    close = app.key(state, Key(KeyCode.ESCAPE))
    assert not isinstance(close, Done)
    assert close[0].focus == ("source",)
    assert close[0].model.document.source.endswith("# A")


def test_dirty_draft_requires_confirmation() -> None:
    app = main.author("Plan")
    edit = app.key(app.start(), "!")
    assert not isinstance(edit, Done)
    confirm = app.key(edit[0], "\x1b")
    assert not isinstance(confirm, Done) and confirm[0].focus == ("discard", "cancel")
    keep = app.key(confirm[0], "\r")
    assert not isinstance(keep, Done) and keep[0].focus == ("source",)
    assert keep[0].model.document.source == "Plan!"
    assert isinstance(app.key(confirm[0].focused("discard", "confirm"), "\r"), Done)


def test_filter_recovery_and_first_match(tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text("# Notes")
    pilot = Pilot(main.browser(tmp_path), columns=40)
    pilot.paste("missing")
    pilot.expect_text("Ctrl-L")
    pilot.press(Key("l", ctrl=True), KeyCode.ENTER)
    assert pilot.done and pilot.state.model.selected == path
    table = Pilot(csv_viewer.application(["City", "Osaka"]))
    table.paste("missing")
    table.expect_text("No matching records")
    table.press(Key("l", ctrl=True))
    table.expect_text("Osaka")


def test_output_action_and_empty_filter(tmp_path: Path) -> None:
    pilot = Pilot(main.author("Hello", output=tmp_path / "copy.md"))
    pilot.expect_text("Save copy")
    pilot.expect_text("New file: copy.md")
    data = csv_viewer.application(["City", "Osaka"])
    table = Pilot(replace(data, view=partial(csv_viewer.view, report=True)))
    table.press("x", Key("r", ctrl=True))
    assert not table.done
    table.press(Key("l", ctrl=True), Key("r", ctrl=True))
    assert table.done


@pytest.mark.parametrize("width", [40, 85])
def test_editor_outline_follows_focus_without_reflow(width: int) -> None:
    theme = Theme.dark()
    app = replace(main.author("# Review"), theme=theme)
    size = Size(width, 24)
    editor = app.start()
    button = editor.focused("edit")
    row = next(y for y, line in enumerate(editor.lines(size)) if "Markdown" in line)
    assert editor.cells(size)[row][0].style.foreground == theme.primary
    assert button.cells(size)[row][0].style.foreground == theme.muted
    assert editor.lines(size)[row] == button.lines(size)[row]
    assert editor.hit_test(size, 3, row + 1) == button.hit_test(size, 3, row + 1) == ("source",)
