"""Build a synthetic review session without filesystem access."""

from tubame.core import App, Theme

from . import records
from .model import Marks, Model, Msg, file_id, start, update
from .view import view


def application(snapshot: records.Snapshot, marks: Marks, theme: Theme) -> App[Model, Msg]:
    initial = start(snapshot, marks)
    focus = ("files", file_id(initial.current)) if initial.current else None
    return App(initial=initial, initial_focus=focus, view=view, update=update, theme=theme)
