# Counter

Run these commands from `examples/counter/`. Use `uv run pytest` to run the tests.

```sh
uv run python -m counter
```

Press Enter to increment or use `+` and `-` to adjust the count from any button.
Press Tab twice from Add 1 to focus Accept, then Enter to return the final
count to the shell. Escape also accepts the current count. This is an inline session.

Read [main.py](src/counter/main.py) from the model through the two messages. `update`
returns a new model and `none()` or finishes with `Done`. Compare the
[headless test](tests/test_counter.py) to the live run.
