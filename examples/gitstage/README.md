# Gitstage

Review, stage and commit changes in a full-screen Git client inspired by
lazygit. Gitstage runs real Git commands. Try it in a disposable clone
before experimenting with checkout, reset, stash or remote operations.

From `examples/gitstage/`, with Git 2.23 or later:

```sh
uv run --frozen python -m gitstage
uv run --frozen python -m gitstage path/to/project --theme light
```

The default theme is `dark`; `light` and `terminal` are also available.

## Workspace

The left column stacks **Status**, **Files**, **Branches**, **Commits**
and **Stash**. The active list gets a heavy border and extra rows. Click a
row in any list, press `1`–`4` to jump to a panel, or cycle with `h` and `l`.
Each list remembers its own selection. The right panel follows that selection.
`Tab` moves between the list and the diff; `z` maximizes the focused pane.

The Files panel uses two status columns. A green letter in the first column
marks an index change, a red letter in the second marks a working-tree change,
and `??` means untracked. A path with both staged and unstaged edits has
two selectable rows but counts once in the title. Its two diffs appear
together, with the selected side on top. Press `s` to swap sides.
Hunk review, zoom and short previews show only the selected side.

Below 66 columns, `Tab` switches between full-width lists and a full-width
preview. Below 13 rows, only the active list fits in the sidebar. The bottom
bar shows shortcuts that fit, or the result of the last operation. `?` opens
the key reference. Use `PgUp` and `PgDn` to scroll it.

## Review a change

1. In **Files**, press `/`, type part of a path and press `Enter`. Use
   `↑` and `↓` to choose among matches. `Esc` cancels without moving the
   selection. Search uses the rows in the active panel, including commit
   subjects, branch names and stash messages.
2. Press `Enter` on a modified text file. Move between hunks with `[` and
   `]`. Use `j` and `k` to scroll inside the selected hunk. Press `Space`
   to stage just that hunk or `Esc` to leave without applying it.
3. The file stays selected on the same side while it has changes there.
   A partially staged path has two entries. Review its staged
   entry the same way to unstage a hunk. Press `s` to jump between the two entries.
4. Press `c` to commit the index. Enter a summary and press `Enter`, or
   use `Tab` to add a description and move to the Commit button. If Git
   rejects the commit, the editor reopens with both fields intact.

Hunk review supports ordinary modifications to existing text files. Use
`Space` on the file row for additions, deletions, binary files and mode
changes. Gitstage compares the preview with a fresh diff before applying
a hunk to the index. If it changed, press `r` and review it again.

## Pick individual lines

Press `Enter` a second time inside a hunk. `j` and `k` move between
additions and deletions, skipping context. You can also click a changed
line. Press `Space` for just that line. For a range, press `v`, move to
the other end and press `Space`. Press `v` again to clear the anchor.
`Esc` returns to the hunk without touching the index.

A replacement consists of a deletion and an addition. Select both to
replace the old line. Selecting only the addition keeps the old line too.
If keeping an unterminated line would join it to the next one, Gitstage asks
you to select the entire replacement. The same keys unstage lines from
the staged preview. Neither operation writes to the working file.

## Resolve a merge conflict

Conflicts appear first in Files with Git's two-letter status code. For a
text file modified on both sides (`UU`) or added on both sides (`AA`):

1. Press `Enter`. Choose `o` for the upper section (ours), `t` for the
   lower section (theirs), or `b` to keep both in that order. In a diff3
   conflict the middle section is the common ancestor and is omitted.
   **During a rebase**, ours is the history built so far and theirs is the
   commit being replayed. Check the labels before choosing.
2. Use `[` and `]` to revisit blocks and `j`/`k` to scroll. When all blocks
   have a choice, press `Enter` to review the entire file. `Esc` returns to
   the choices; another `Esc` cancels without writing.
3. Press `Enter` and confirm **Save and stage**. Gitstage rechecks the
   working bytes and unmerged entries, replaces the file, then stages it.
   Saving and staging are separate operations. If staging fails, reload
   with `r`, review the saved file and press `Space` to stage it.

You can also edit externally, reload and press `Space` to mark a file
resolved after the markers are gone. Bulk staging and unstaging are blocked
while conflicts remain. Handle deletions, links, binary files, files over
2 MiB and unrecognized marker layouts with Git outside the app.

## Edit local history

In **Commits**, select the latest commit and press `e` to change its subject
while preserving the description. To reorder commits or fold a correction
into its predecessor, select the **oldest commit to include** and press `i`.
The range extends through HEAD and must have at least two commits.

The plan runs **oldest first**, the opposite of the log. Use `j`/`k` to
select, `J`/`K` to move a commit later or earlier, and `f` to toggle fixup.
Fixup keeps the changes and discards the selected commit's message. The
first step must be a pick. `Esc` cancels. `Enter` opens a confirmation;
only confirming starts `git rebase -i`.

Reword and rebase require a clean checkout on a branch, including no
untracked files. They exclude root and merge commits and refuse ranges
reachable from local remote-tracking refs. These checks cannot detect
every published commit. Fetch first and only rewrite your own local work.
Neither operation pushes. Before rewriting, Gitstage retains the old tip
under `refs/gitstage/undo/<full-commit-id>`. To inspect these refs and
recover a tip on a new branch, set `FULL_COMMIT_ID` to a listed ID:

```sh
git for-each-ref --format='%(refname) %(subject)' refs/gitstage/undo
git branch recovered "refs/gitstage/undo/$FULL_COMMIT_ID"
```

If rebase stops, resolve and stage the files, then press `C` and confirm to
continue using Git's pending message. `A` asks before aborting and restoring
the original branch. **Abort discards tracked edits made during the rebase.**
These controls act on the current interactive rebase, including after a
restart. Use Git directly for other sequencer operations.

## Browse and edit working files

In Files press `t` for the tree of changed paths. Use arrows to move,
`Space` to expand or collapse a folder, and `Enter` on a file to jump to
its preview. `Enter` on a folder proposes staging its unstaged and untracked
paths. The confirmation shows the count; Gitstage checks the list again
before staging. This stages current contents, including edits since preview.
Use `Esc` to cancel.

Press `e` in Files to edit the working copy, even when the index side is
selected. Gitstage exits full screen, runs `$VISUAL`, `$EDITOR` or `vi`,
then reloads and restores the selection if possible. Use a command that
waits for the editor to close (for example `code --wait`). Quoted arguments
are supported; shell pipelines and expansions are not. Links, deleted files
and paths outside the repository cannot be opened.

While browsing Files, Gitstage checks the repository and selected preview
every five seconds. Checks pause in dialogs, diff review, other panels and
during foreground operations. `r` still reloads on demand. Stash preview,
pop and drop verify the stash object ID before using its reflog number.
Avoid simultaneous Git writes: the check and Git command are separate.

## Keyboard and mouse

| Context | Keys |
| --- | --- |
| All panels | `1`–`4` select panels, `h`/`l` or left/right cycle, `j`/`k` or up/down move, `/` finds a row, `?` shows help, `r` reloads, `q` quits |
| 1 Files | `t` opens the tree, `e` edits the working file, `Space` toggles the selected file, `s` swaps sides, `a` stages all or unstages all according to the selected side, `Enter` reviews hunks or resolves a conflict, `c` commits |
| 2 Branches | `Space` checks out, `n` creates and checks out, `d` asks before deleting a merged branch |
| 3 Commits | `Enter` opens a commit's files, `Esc` returns, `n` branches here without switching, `e` rewords HEAD, `i` plans a rebase, `Space` asks before a soft reset |
| 4 Stash | `n` stashes tracked and untracked changes, `Space` pops, `d` asks before dropping |
| Preview | `Tab` switches between list and preview, `z` toggles zoom, `j`/`k` scroll the focused preview, `PgUp`/`PgDn` page through it |
| Remotes | `f` fetches all, `p` pulls fast-forward only, `P` pushes and sets an upstream on the first remote if needed |

Click a row to select it. The wheel scrolls the pane under the pointer.
Status shows the current branch and its tracking state. Branch rows show
their upstream, divergence or age. The history uses Git's graph lanes;
connector lines belong to the preceding commit and do not take extra
keystrokes to traverse. Multi-file previews retain file boundaries.

Checkout, pull and stash operations can change working files. Soft reset
moves the branch tip and preserves the index and working files.
The log shows the latest 50 commits;
search is local to the loaded list. Git commands time out after 30 seconds.

## Follow the Tubame code

Start with [main.py](src/gitstage/main.py): `build` connects the initial
model, focus path, subscriptions, `update` and `view` to `App`.

- [repository/](src/gitstage/repository/) contains synchronous Python and
  Git code. [queries.py](src/gitstage/repository/queries.py) reads a snapshot,
  [previews.py](src/gitstage/repository/previews.py) reads changes,
  [working_tree.py](src/gitstage/repository/working_tree.py) updates files
  and the index, and [operations.py](src/gitstage/repository/operations.py)
  handles refs, commits, remotes and stashes. None of these needs Tubame.
- [panels/](src/gitstage/panels/) presents the sidebar and preview.
  [dialogs/overlay.py](src/gitstage/dialogs/overlay.py) selects the visible
  dialog. [dialogs/forms.py](src/gitstage/dialogs/forms.py) keeps form views,
  validation and submission together.
- [navigation.py](src/gitstage/navigation.py) owns movement, focus requests
  and selection after reload. [actions.py](src/gitstage/actions.py) handles
  the primary action and explicit confirmations across panels.

Trace one press of `Space` through these modules:

1. [view.py](src/gitstage/view.py) uses [shortcuts.py](src/gitstage/shortcuts.py)
   for both the key binding and the shortcut bar. [layout.py](src/gitstage/layout.py)
   allocates space with `Group` proposals. [sidebar.py](src/gitstage/panels/sidebar.py)
   assembles the lists, and [preview.py](src/gitstage/panels/preview.py)
   renders diff lines with `LazyVStack`.
   Files passes a single row source directly to `ScrollView`, allowing it
   to build just the visible rows. Keys include the section so the same
   path can appear in both staged and unstaged changes.
2. [model.py](src/gitstage/model.py) defines immutable state and
   [messages.py](src/gitstage/messages.py) defines the messages.
   [update.py](src/gitstage/update.py) dispatches `Action.ACTIVATE`
   to `actions.activate`, which delegates file changes to
   [staging.py](src/gitstage/staging.py). Its `toggle` function chooses a
   file, a hunk, selected lines or a resolution prompt.
3. [lines.py](src/gitstage/lines.py) is a small controlled component. Its
   selection holds a cursor and optional anchor. A click and a keyboard
   move both go through `select_lines`. `request_focus` targets a keyed
   row inside the scoped `ScrollView`; Tubame reveals it automatically.
4. [commands.py](src/gitstage/commands.py) uses `attempt` and
   `asyncio.to_thread` to run [Git](src/gitstage/repository/cli.py) off the UI thread.
   [patches.py](src/gitstage/repository/patches.py) keeps raw patch bytes separate
   from escaped display text. A pending write owns the selection; a new
   preview replaces the previous job under the same key.
5. `navigation.settle` handles `Loaded` and batches `request_focus` with a preview
   fetch. The same `Select` message handles a click and a jump from
   [finder.py](src/gitstage/dialogs/finder.py). Editing the search field starts
   no Git jobs.

The `tubame.builtin.shortcuts` and `tubame.builtin.layout` helpers are interchangeable. This example
uses `Keymap.hints` with its own `FitRow` children, while Review uses
`ShortcutBar`. `Split.sizes` supplies a sidebar width and the application
allocates the remaining panels. No core layout depends on these choices.

[tree.py](src/gitstage/dialogs/tree.py) uses `Tree` inside a `Scope` that maps
local events to `Browse`. The model has a single union for the active
dialog, with a separate confirmation above it. [watch.py](src/gitstage/watch.py)
combines `every` and `attempt`; the update drops late observations if the
snapshot, selection or browsing context changed. [main.py](src/gitstage/main.py)
handles terminal handoff after `Done`, outside the update and the view.

Two larger workflows follow the same separation:

- [merge.py](src/gitstage/dialogs/merge.py) stores one choice per conflict block.
  [conflicts.py](src/gitstage/repository/conflicts.py) uses the same generic `splice`
  operation on display rows for review and byte rows for saving.
- [rebase.py](src/gitstage/dialogs/rebase.py) handles the planner's `PressableRows`
  and focus requests. [history.py](src/gitstage/repository/history.py) validates the
  range on a worker. Git invokes [sequence.py](src/gitstage/repository/sequence.py)
  as an isolated sequence editor. It checks the proposed picks against the
  original range before writing the reviewed order and fixups.

Run `uv run --frozen pytest -q` for all tests, or add `-m "not terminal"`
to skip terminal scenarios. [test_lines.py](tests/test_lines.py) drives
the app with `Pilot` and checks actual index bytes in temporary repositories.
[test_tmux.py](tests/test_tmux.py) exercises the full-screen session in tmux.
