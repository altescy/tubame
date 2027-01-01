# Choose an example

Start with **Gallery** to see what Tubame can do. Start with **Counter**
to read a complete app in one file. Run these commands from the checkout
root with [uv](https://docs.astral.sh/uv/) in a UTF-8 terminal on macOS or Linux.

| Goal | Run | Try this first |
| --- | --- | --- |
| Explore [Gallery](gallery/README.md) | `uv run --project examples/gallery --frozen python -m gallery` | Down, Enter changes two panels. Ctrl+G shows source. Ctrl+R opens the page list. |
| Learn the update loop in [Counter](counter/README.md) | `uv run --project examples/counter --frozen python -m counter` | Press `+`, then Escape to return a value to the shell. |
| Monitor live data with [Pulse](pulse/README.md) | `uv run --project examples/pulse --frozen python -m pulse` | Pause metrics while the log keeps updating. |
| Navigate a Git repository in [Gitstage](gitstage/README.md) | `uv run --project examples/gitstage --frozen python -m gitstage` | Use `/` to find a file and Enter to inspect changes. Try staging in a disposable checkout. |

Counter runs inline. Gallery and Pulse also accept `--inline`. Gitstage
requires Git 2.23+ and can modify the repository. Start at 80×24 or larger.
Ctrl+C interrupts these four commands and returns status 130 to the shell.

## Follow one interaction in the source

- **Return a result:** follow `Change(1)` through [Counter](counter/src/counter/main.py)
  and [drive it without a terminal](counter/tests/test_counter.py).
- **Choose how much UI to build:** in Gallery → Workflows, compare
  [Route](gallery/src/gallery/trip.py), which uses standard form controls,
  with [Checklist](gallery/src/gallery/checklist.py), which uses Core alone.
  On Workflows press Ctrl+G to read the editor code, then Ctrl+G again. In Checklist press `a`, type a task, then Enter. Follow the new task's
  key from `update` to `request_focus` and [the test](gallery/tests/test_checklist.py).
- **Validate and navigate:** [Note](gallery/src/gallery/note.py) restores focus
  through nested dialogs. [Dual picker](gallery/src/gallery/dual_picker.py)
  runs two independent searches with the same child component.
- **Run background work:** compare [one storage refresh](pulse/src/pulse/dashboard.py)
  with [a stream of log entries](pulse/src/pulse/log_watch.py).
- **Build a larger app:** follow [panel navigation](gitstage/src/gitstage/navigation.py),
  [responsive layout](gitstage/src/gitstage/layout.py) and
  [staging](gitstage/src/gitstage/staging.py) through to [Git](gitstage/src/gitstage/repository/cli.py).

Each app is an independent uv project. To run its tests, change into that
directory and run `uv run --frozen pytest`. Install tmux for emulator tests.
The projects use the local checkout. See [package setup](../docs/users/package.md)
to build an app outside this repository.
