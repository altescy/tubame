"""Editing flows across routing, rendering, controlled updates and terminal coordinates."""

from examples.workbench.markdown_editor import application
from tubame import (
    Done,
    Size,
    State,
    Step,
)


def ongoing[S, M](step: Step[S, M]) -> State[S, M]:
    assert not isinstance(step, Done)
    return step[0]


def test_markdown_draft_preview_and_export() -> None:
    app = application()
    current = ongoing(app.key(app.start(), "\x01"))
    current = ongoing(app.key(current, "\x7f"))
    assert ("accept",) not in current.focus_paths()
    current = ongoing(app.paste(current, "# Ready\n- [x] Done\n```py\npass\n```"))
    screen = "\n".join(current.lines(Size(95, 20)))
    assert "1 │ pass" in screen and "[x] Done" in screen
    result = app.key(current.focused("accept"), "\r")
    assert isinstance(result, Done) and result.model.export
