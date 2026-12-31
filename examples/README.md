# Learn Tubame

Each directory is an independent uv project with its own `pyproject.toml`,
`uv.lock`, `.venv`, `src/` and `tests/`. Run the commands in the tables from the
checkout root. To work inside an application:

```sh
cd examples/gallery
uv sync --frozen
uv run python -m gallery
uv run pytest
```

Install tmux to run the emulator tests. Start reading at `src/gallery/main.py`.
Each project uses the local Tubame checkout as an editable dependency.
To use a published release in a separate repository, remove the local
`[tool.uv.sources]` entry, choose a compatible version and run `uv lock`.

| Goal | Run | First thing to try |
| --- | --- | --- |
| Understand state and messages | `uv run --project examples/counter --frozen python -m counter` | [Counter](counter/README.md): increment and accept |
| Explore the public building blocks | `uv run --project examples/gallery --frozen python -m gallery` | [Gallery](gallery/README.md): press Down to try the demo, Ctrl+R to browse pages or Ctrl+G to inspect source |
| Review a Git checkout | `uv run --project examples/review --frozen python -m review` | [Review](review/README.md): check a hunk, flag another and reload after editing |

Review requires Git and runs full screen. Counter runs inline.
Gallery supports `--inline`. Try `NO_COLOR=1` to inspect plain output.

## Additional integration demos

| Goal | Run | First thing to try |
| --- | --- | --- |
| Build a document workflow | `uv run --project examples/workbench --frozen python -m workbench` | [Workbench](workbench/README.md): turn selected CSV records into a Markdown report |
| Compose independent live services | `uv run --project examples/pulse --frozen python -m pulse` | [Pulse](pulse/README.md): pause metrics while a log continues to update |

Use a UTF-8 terminal on macOS or Linux. Start at 80×24 or larger. Gallery,
Workbench and Pulse support `--inline`; their default full-screen sessions
enable mouse input. Counter runs inline. Try `NO_COLOR=1` to inspect plain
output. All examples use the public API and the Python standard library.

## Reading the examples

- Start with [Counter's update loop](counter/src/counter/main.py) and
  [its tests](counter/tests/test_counter.py). Follow one button press from
  the message it emits to the next model.
- To build a form, follow the [route example](gallery/src/gallery/trip.py)
  and [its validation tests](gallery/tests/test_trip.py). Each exhibit can
  be read independently of the Gallery shell.
- For background work, compare a [single refresh](pulse/src/pulse/dashboard.py)
  with a [stream of log entries](pulse/src/pulse/log_watch.py).
- For a larger application, follow a review decision through
  [the model](review/src/review/model.py) and [saved progress](review/src/review/session.py),
  or trace how [Workbench](workbench/src/workbench/main.py) passes a CSV report
  to the editor in [one terminal session](workbench/tests/test_session.py).

## Find a technique

- [Layout policies and live components](gallery/src/gallery/pages.py): `Grid`, `Group`,
  `Stack`, nested scroll views, typography and custom rows.
- [Checklist](gallery/src/gallery/checklist.py): immutable edits, keyed focus and per-row shortcuts.
- [Note](gallery/src/gallery/note.py): nested confirmation dialogs and focus restoration.
- [Dual picker](gallery/src/gallery/dual_picker.py): two instances of an asynchronous component.
- [File catalog](workbench/src/workbench/file_picker.py), [CSV table](workbench/src/workbench/csv_viewer.py),
  [heading index](workbench/src/workbench/outline.py) and [live preview](workbench/src/workbench/markdown_editor.py).
- [Host metrics](pulse/src/pulse/monitor.py), [storage refresh](pulse/src/pulse/dashboard.py)
  and [log rotation](pulse/src/pulse/log_watch.py).

The smaller modules can be exercised in isolation. Each application's `tests/` directory
shows how to drive each workflow. See the [API guide](../docs/users/api.md) for the contracts.
