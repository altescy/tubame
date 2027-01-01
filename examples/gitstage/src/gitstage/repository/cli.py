"""Run Git and convert arbitrary bytes to terminal-safe text."""

import os
import subprocess
from pathlib import Path


def git(folder: Path, *args: bytes | str, data: bytes | None = None, env: dict[str, str] | None = None) -> bytes:
    """Run one Git command without taking optional index locks."""
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=folder,
            env=None if env is None else {**os.environ, **env},
            stdin=subprocess.DEVNULL if data is None else None,
            input=data,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OSError("Git did not respond in 30 seconds") from exc
    if result.returncode:
        raise OSError(display((result.stderr or result.stdout).rstrip()) or "Git failed")
    return result.stdout


def display(raw: bytes) -> str:
    """Decode bytes for labels, escaping anything the terminal would act on."""
    text = raw.decode("utf-8", "backslashreplace")
    return text if text.isprintable() else ascii(text)[1:-1]


def source(line: bytes) -> str:
    """Decode one diff line, expanding tabs and escaping control characters."""
    text = line.decode("utf-8", "backslashreplace").expandtabs(4)
    return "".join(character if character.isprintable() else ascii(character)[1:-1] for character in text)


def root(folder: Path) -> Path:
    return Path(os.fsdecode(git(folder, "rev-parse", "--show-toplevel").removesuffix(b"\n")))
