# Learn Tubame

Run these from the checkout root after `uv sync --frozen`. Each directory is
an application. Its `__main__.py` is the launcher; start reading at `main.py`.

| Goal | Run | First thing to try |
| --- | --- | --- |
| Understand state and messages | `uv run python -m examples.counter` | [Counter](counter/README.md): increment and accept |
| Explore the public building blocks | `uv run python -m examples.gallery` | [Gallery](gallery/README.md): press Down to try the demo, Ctrl+R to browse pages or Ctrl+G to inspect source |
| Review a Git checkout | `uv run python -m examples.review` | [Review](review/README.md): check a hunk, flag another and reload after editing |

Review requires Git and runs full screen. Counter runs inline.
Gallery supports `--inline`. Try `NO_COLOR=1` to inspect plain output.

## Additional integration demos

| Goal | Run | First thing to try |
| --- | --- | --- |
| Build a document workflow | `uv run python -m examples.workbench` | [Workbench](workbench/README.md): turn selected CSV records into a Markdown report |
| Compose independent live services | `uv run python -m examples.pulse` | [Pulse](pulse/README.md): pause metrics while a log continues to update |

Use a UTF-8 terminal on macOS or Linux. Start at 80×24 or larger. Gallery,
Workbench and Pulse support `--inline`; their default full-screen sessions
enable mouse input. Counter runs inline. Try `NO_COLOR=1` to inspect plain
output. All examples use the public API and the Python standard library.

## Find a technique

For cross-field validation and keyboard submission, try the [route form](gallery/trip.py)
with `uv run python -m examples.gallery.trip`.

- [Layout policies and live components](gallery/pages.py): `Grid`, `Group`,
  `Stack`, nested scroll views, typography and custom rows.
- [Checklist](gallery/checklist.py): immutable edits, keyed focus and per-row shortcuts.
- [Note](gallery/note.py): nested confirmation dialogs and focus restoration.
- [Dual picker](gallery/dual_picker.py): two instances of an asynchronous component.
- [File catalog](workbench/file_picker.py), [CSV table](workbench/csv_viewer.py),
  [heading index](workbench/outline.py) and [live preview](workbench/markdown_editor.py).
- [Host metrics](pulse/monitor.py), [storage refresh](pulse/dashboard.py)
  and [log rotation](pulse/log_watch.py).

The smaller modules can be exercised in isolation. The [application tests](../tests/examples/)
show how to drive each workflow. See the [API guide](../docs/users/api.md) for the contracts.
