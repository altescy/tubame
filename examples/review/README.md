# Review

Run these commands from `examples/review/`. Use `uv run pytest` to run the tests.

Work through the changes in a local Git repository before committing.
Each item is a unified diff hunk, a metadata change or a new file.
Review never stages, discards or commits changes.

```sh
uv run python -m review
uv run python -m review --staged --theme dark
uv run python -m review /path/to/checkout --no-save
```

Git must be on `PATH`. The optional directory
can be anywhere inside the worktree you want to review. Use a trusted
repository: Git reads local configuration and attributes. Start at 100×24
for a file list alongside the patch. Below 88 columns use `/` to jump.

## A review pass

1. Use `--staged` to see exactly the staged scope. Without it, the queue
   shows **S**taged (HEAD to index), **W**orking (index to disk) and **N**ew
   (untracked, respecting Git ignores). One path can appear in both S and W.
   The left column counts checked hunks per file. Scroll it independently
   and click a file to open it in place. Switching hunks resets the patch.
2. Read the patch. Numbers refer to the new version except on removed lines.
   Click **Space check** or press Space to check it and advance. Flag anything that needs a fix
   with `f`, then Tab to continue. When only flags remain, Tab cycles them.
3. Edit in your usual editor and press `r`. Review reads Git again and
   opens the first outstanding change. Decisions survive only when the
   side, path and patch still match, including context and line positions.
   Staging a working change therefore requires another look.
4. Quit with `q`. Relaunch to resume at the first unchecked change.
   Recheck with `r` before finishing: the screen is a snapshot.

| Keys | Action |
| --- | --- |
| Mouse wheel | Scroll the file list or patch under the pointer |
| `j` / `k`, Up / Down | Scroll the patch by one terminal line |
| PgUp / PgDn, Home / End | Move one page, first / last line |
| `n` / `p`, Right / Left | Next / previous hunk |
| `]` / `[` | Next / previous file |
| `/`, Up / Down, Enter | Filter by path and open a match |
| Space, `u` | Check or reopen, undo a decision (last 100 since reload) |
| `f`, `b`, Tab | Toggle flag, next flag, next outstanding change |
| `?`, Escape | Show help, dismiss a dialog or status |

## Scope and storage

Normal exit saves only fingerprints and marks to `$XDG_STATE_HOME/tubame-review/`
(default `~/.local/state/tubame-review/`), separately per worktree and
review mode. `--no-save` ignores saved progress and leaves it untouched.
Each fingerprint can have only one decision. Review rejects malformed or
repeated entries without overwriting the saved file.
Use one session per worktree and mode; the last writer wins.

Renames appear as deletion and addition. Binary entries show metadata.
Untracked symlinks show the link target. Special files and new files over
2 MiB are skipped and cannot be checked. Resolve merge conflicts first.
The snapshot is held in memory; avoid huge generated diffs. Tabs expand
to four columns and control characters are escaped. Use Git directly to
inspect binary content, very long lines or exact whitespace.

## Implementation

[main.py](src/review/main.py) handles startup and exit. [git.py](src/review/git.py) builds the
immutable snapshot and [session.py](src/review/session.py) persists decisions.
[model.py](src/review/model.py) uses `attempt` to turn a background Git refresh
into a `Snapshot` or `Failed` message. A failure preserves the previous snapshot. [view.py](src/review/view.py) uses
a custom layout, a keyed file list and a passive `LazyVStack` for the patch. [Tests](tests/)
build a temporary repository and exercise the workflow in tmux.

Review uses the dark theme by default. Use `--theme light` or `--theme terminal` to change it.
