# Pulse

Run these commands from `examples/pulse/`. Use `uv run pytest` to run the tests.

Inspect host activity, storage and recent log events in a single session.

```sh
uv run python -m pulse
uv run python -m pulse . --log src/pulse/sample.log.txt --inline
```

Use `1`, `2`, `3` or the tabs to switch pages. In full screen, click the buttons below each panel to control that page. Press `q` or Escape to exit.
The optional directory selects the filesystem and folder for inspection.
Pass `--log PATH` for a live UTF-8 log instead of the [sample](src/pulse/sample.log.txt).

| Page | Try this | Implementation |
| --- | --- | --- |
| Host | Space pauses sampling. `s` changes the interval. The CPU trend keeps up to 36 readings after the initial sample. | [monitor.py](src/pulse/monitor.py) |
| Storage | Press `r` to refresh after creating a file. Close exits Pulse. | [dashboard.py](src/pulse/dashboard.py) |
| Logs | Space pauses reading, `f` filters problems, `?` opens help. | [log_watch.py](src/pulse/log_watch.py) |

Pause Host, switch to Logs and append a complete line from another terminal.
The log advances independently. [Main](src/pulse/main.py) declares one `Scope` per
page and keeps the host and log subscriptions active across page changes
unless paused. In `update`, follow `Host`, `Storage` or `Log` from the
child's update function to the scope that routes its next command.
[The application tests](tests/test_app.py) show how pausing one stream
leaves the other running. Storage refresh is a finite command. The application reports free physical memory
and filesystem space; those numbers differ from reclaimable memory and
directory size. The log keeps only recent complete records in memory.
