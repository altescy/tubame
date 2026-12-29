"""Scoped submission, field feedback and independent control bindings."""

from typing import assert_type

import pytest

from tubame import (
    App,
    Button,
    Checkbox,
    Dialog,
    Done,
    Field,
    Form,
    Key,
    KeyCode,
    Mouse,
    Size,
    Text,
    TextArea,
    TextField,
    Theme,
    View,
    VStack,
    ZStack,
    none,
)


def test_submit_preserves_control_priority_and_message_types() -> None:
    editor = Field("City", TextField("city", "", on_change=str))
    assert_type(editor, View[str])
    assert_type(Form("empty", on_submit=None), View[None])
    assert_type(Form("form", editor, on_submit=42), View[str | int])
    form = Form(
        "edit",
        editor,
        TextArea("body", "note", on_change=str),
        Checkbox("notify", "Notify", False, on_change=lambda _: "toggle"),
        Button("cancel", "Cancel", on_press="cancel"),
        TextField("local", "", on_change=str).bind(Key(KeyCode.ENTER), "local"),
        on_submit=None,
    )
    app = App[str | None, str | None](initial="", view=lambda _: form, update=lambda _, msg: Done(msg))
    for id, result in (
        ("city", None),
        ("body", "note\n"),
        ("notify", "toggle"),
        ("cancel", "cancel"),
        ("local", "local"),
    ):
        assert app.key(app.start().focused("edit", id), "\r") == Done(result)
    assert app.paste(app.start(), "hello") == Done("hello")


def test_nested_and_sibling_forms_only_submit_the_focused_group() -> None:
    field = TextField("query", "", on_change=str)
    body = (
        VStack(
            Form("outer", field, Form("inner", field, on_submit="inner"), on_submit="outer"),
            Form("other", field, on_submit="other"),
        )
        .scope("panel")
        .map(str.upper)
    )
    app = App[str, str](initial="", view=lambda _: body, update=lambda _, msg: Done(msg))
    state = app.start()
    for group in (("outer",), ("outer", "inner"), ("other",)):
        assert state.focus == ("panel", *group, "query")
        assert app.key(state, "\r") == Done(group[-1].upper())
        step = app.key(state, "\t")
        assert not isinstance(step, Done)
        state = step[0]


def test_submission_does_not_escape_disabled_controls_or_modal_capture() -> None:
    field = TextField("city", "", on_change=str)
    for body in (
        Form("a", on_submit="bad"),
        Form("a", Text("No items").bind("q", "close"), on_submit="bad"),
        Form("a", field.disabled(), on_submit="bad"),
        Form("a", field, on_submit="bad").disabled(),
    ):
        app = App[str, str](initial="", view=lambda _, body=body: body, update=lambda _, msg: Done(msg))
        assert not isinstance(app.key(app.start(), "\r"), Done)
    dialog = Dialog("modal", field, title="Edit", on_dismiss="close")
    screen = ZStack(Form("a", field, on_submit="bad"), dialog)
    app = App[str, str](initial="", view=lambda _: screen, update=lambda _, msg: Done(msg))
    assert not isinstance(app.key(app.start(), "\r"), Done)


@pytest.mark.parametrize("error,feedback", [(None, "Required"), ("", "Required"), ("Invalid", "! Invalid")])
def test_feedback_is_passive_and_uses_the_session_theme(error: str | None, feedback: str) -> None:
    body = Form(
        "f",
        Field("City", TextField("city", "", on_change=str), hint="Required", error=error),
        Field("Code", TextField("code", "", on_change=str)),
        gap=1,
        on_submit="ok",
    )
    app = App[int, str](initial=0, view=lambda _: body, update=lambda n, _: (n, none()), theme=Theme.dark())
    state = app.start()
    size = Size(30, 10)
    assert [s.strip() for s in state.lines(size)][2:5] == [feedback, "", "Code"]
    assert len(state.lines(size)) == 6
    assert state.hit_test(size, 0, 0) is None and state.hit_test(size, 0, 2) is None
    if error:
        assert state.cells(size)[2][0].style.foreground == Theme.dark().error
    step = app.mouse(state, Mouse(2, 5), size=size)
    assert not isinstance(step, Done)
    assert step[0].focus == ("f", "code")
