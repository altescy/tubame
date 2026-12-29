"""Save only decision fingerprints, outside the repository, on normal exit."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from .git import fingerprint
from .model import Marks


def location(folder: Path, *, staged_only: bool = False) -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "tubame-review" / (fingerprint(os.fsencode(folder)) + (".staged.marks" if staged_only else ".marks"))


def read(path: Path) -> Marks:
    try:
        records = path.read_text(encoding="ascii").splitlines()
    except FileNotFoundError:
        return Marks()
    if any(not re.fullmatch(r"[+!][0-9a-f]{64}", line) for line in records):
        raise ValueError(f"Invalid review file: {path}")
    return Marks(
        frozenset(s[1:] for s in records if s.startswith("+")), frozenset(s[1:] for s in records if s.startswith("!"))
    )


def write(path: Path, marks: Marks) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp: Path | None = None
    try:
        with NamedTemporaryFile("w", encoding="ascii", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.writelines("+" + k + "\n" for k in sorted(marks.done))
            stream.writelines("!" + k + "\n" for k in sorted(marks.flagged))
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
