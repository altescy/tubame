"""Local history operations. Validate the reviewed range again on the Git worker."""

import json
import shlex
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from gitstage.repository import cli, queries, records


@dataclass(frozen=True)
class Step:
    commit: records.Commit
    fixup: bool = False

    @property
    def action(self) -> str:
        return "fixup" if self.fixup else "pick"


@dataclass(frozen=True)
class Plan:
    """Unlike the log, Git's todo list runs oldest first."""

    branch: str
    original: tuple[records.Commit, ...]
    steps: tuple[Step, ...]
    cursor: int = 0

    @classmethod
    def start(cls, snapshot: records.Snapshot, sha: str) -> "Plan":
        index = next(i for i, commit in enumerate(snapshot.commits) if commit.sha == sha)
        commits = tuple(reversed(snapshot.commits[: index + 1]))
        return cls(snapshot.branch, commits, tuple(Step(c) for c in commits))

    @property
    def error(self) -> str:
        if any(len(commit.parents) != 1 for commit in self.original):
            return "Select a linear range without root or merge commits"
        if self.steps[0].fixup:
            return "The first commit must be picked"
        if all(not s.fixup and s.commit == c for s, c in zip(self.steps, self.original, strict=True)):
            return "Move a commit or mark a fixup first"
        return ""

    def move(self, delta: int, *, reorder: bool) -> "Plan":
        target = max(0, min(len(self.steps) - 1, self.cursor + delta))
        steps = list(self.steps)
        if reorder:
            steps.insert(target, steps.pop(self.cursor))
        return replace(self, steps=tuple(steps), cursor=target)

    def toggle(self) -> "Plan":
        steps = list(self.steps)
        step = steps[self.cursor]
        steps[self.cursor] = replace(step, fixup=not step.fixup)
        return replace(self, steps=tuple(steps))


def protect(folder: Path, branch: str, commits: tuple[records.Commit, ...]) -> None:
    """Protect the current tip and refuse published, dirty or stale ranges."""
    if any(len(commit.parents) != 1 for commit in commits):
        raise OSError("Cannot rewrite a root or merge commit")
    current = cli.git(folder, "symbolic-ref", "--short", "HEAD").rstrip(b"\n")
    if cli.display(current) != branch or cli.git(folder, "rev-parse", "HEAD").strip().decode() != commits[-1].oid:
        raise OSError("Branch changed; press r to reload")
    if cli.git(folder, "status", "--porcelain", "-z", "--untracked-files=all"):
        raise OSError("Commit or stash all changes before editing history")
    directory = folder / cli.git(folder, "rev-parse", "--git-dir").rstrip(b"\n").decode(errors="surrogateescape")
    if any(
        (directory / name).exists()
        for name in (
            "rebase-merge",
            "rebase-apply",
            "MERGE_HEAD",
            "CHERRY_PICK_HEAD",
            "REVERT_HEAD",
            "sequencer",
        )
    ):
        raise OSError("Finish the active Git operation first")
    if cli.git(
        folder, "for-each-ref", "--count=1", "--format=%(refname)", "--contains", commits[0].oid, "refs/remotes"
    ):
        raise OSError("Range includes a commit on a remote-tracking branch")
    tip = commits[-1].oid
    cli.git(folder, "update-ref", f"refs/gitstage/undo/{tip}", tip)


def reword(folder: Path, branch: str, tip: records.Commit, subject: str) -> str:
    """Replace the HEAD subject, preserving the description and excluding the index."""
    protect(folder, branch, (tip,))
    message = cli.git(folder, "log", "-1", "--format=%B", tip.oid).removesuffix(b"\n")
    _, separator, body = message.partition(b"\n")
    text = subject.encode() + (separator + body if separator else b"\n")
    cli.git(folder, "commit", "--amend", "--only", "--allow-empty", "--cleanup=verbatim", "-F", "-", data=text)
    return f"Reworded {tip.sha}"


def apply(folder: Path, plan: Plan) -> str:
    if plan.error:
        raise OSError(plan.error)
    protect(folder, plan.branch, plan.original)
    original = [c.oid for c in plan.original]
    commands = [(s.action, s.commit.oid) for s in plan.steps]
    with tempfile.TemporaryDirectory(prefix="gitstage-") as directory:
        data = Path(directory) / "plan.json"
        data.write_text(json.dumps([original, commands]), encoding="ascii")
        editor = shlex.join([sys.executable, "-I", str(Path(__file__).with_name("sequence.py")), str(data)])
        try:
            cli.git(
                folder,
                "-c",
                "rebase.updateRefs=false",
                "-c",
                "rebase.abbreviateCommands=false",
                "-c",
                "core.commentChar=#",
                "rebase",
                "-i",
                "--no-autosquash",
                "--no-autostash",
                "--no-rebase-merges",
                plan.original[0].parents[0],
                env={"GIT_SEQUENCE_EDITOR": editor},
            )
        except OSError:
            if queries.rebase_state(folder):
                return "Rebase paused · Resolve conflicts, C continue or A abort"
            raise
    return f"Rebased {len(plan.steps)} commits · previous tip {plan.original[-1].sha}"
