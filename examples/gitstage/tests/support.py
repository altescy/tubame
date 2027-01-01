"""Build a headless Gitstage session over a temporary repository."""

from pathlib import Path

from tubame.core import Theme
from tubame.testing import Pilot

from gitstage.main import application, load
from gitstage.messages import Msg
from gitstage.model import Model


def open_screen(folder: Path, rows: int = 18, columns: int = 100) -> Pilot[Model, Msg]:
    return Pilot(application(folder, *load(folder), Theme.dark()), columns=columns, rows=rows)
