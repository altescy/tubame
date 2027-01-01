"""Git sequence editor. Run by Git in isolated Python mode, with no app imports."""

import json
import sys
from pathlib import Path


def write_todo(todo: Path, original: list[str], planned: list[tuple[str, str]]) -> None:
    """Refuse if Git offers a different range, extra commands or ambiguous IDs."""
    picks: list[str] = []
    for line in todo.read_bytes().splitlines():
        if not line.strip() or line.startswith(b"#"):
            continue
        fields = line.split(maxsplit=2)
        if len(fields) < 2 or fields[0] != b"pick":
            raise ValueError("Unexpected command in Git's rebase plan")
        picks.append(fields[1].decode("ascii"))
    if len(picks) != len(original) or any(
        not oid.startswith(short) for oid, short in zip(original, picks, strict=True)
    ):
        raise ValueError("Git's commit range changed")
    if sorted(original) != sorted(oid for _, oid in planned) or any(
        action not in ("pick", "fixup") for action, _ in planned
    ):
        raise ValueError("Invalid rebase plan")
    todo.write_text("".join(f"{action} {oid}\n" for action, oid in planned), encoding="ascii")


if __name__ == "__main__":
    write_todo(Path(sys.argv[2]), *json.loads(Path(sys.argv[1]).read_bytes()))
