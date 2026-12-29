# Pulse

Inspect host activity, storage and recent log events in a single session.

```sh
uv run python -m examples.pulse
uv run python -m examples.pulse . --log examples/pulse/sample.log.txt --inline
```

Use `1`, `2`, `3` or the tabs to switch pages. In full screen, click the buttons below each panel to control that page. Press `q` or Escape to exit.
The optional directory selects the filesystem and folder for inspection.
Pass `--log PATH` for a live UTF-8 log instead of the [sample](sample.log.txt).

| Page | Try this | Implementation |
| --- | --- | --- |
| Host | Space pauses sampling. `s` changes the interval. The CPU trend keeps up to 36 readings after the initial sample. | [monitor.py](monitor.py) |
| Storage | Press `r` to refresh after creating a file. Close exits Pulse. | [dashboard.py](dashboard.py) |
| Logs | Space pauses reading, `f` filters problems, `?` opens help. | [log_watch.py](log_watch.py) |

Pause Host, switch to Logs and append a complete line from another terminal.
The log advances independently. [Main](main.py) declares one `Scope` per
page and keeps the host and log subscriptions active across page changes
unless paused. Storage
refresh is a finite command. The application reports free physical memory
and filesystem space; those numbers differ from reclaimable memory and
directory size. The log keeps only recent complete records in memory.
