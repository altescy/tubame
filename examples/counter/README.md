# Counter

```sh
uv run python -m examples.counter
```

Press Enter to increment or use `+` and `-` to adjust the count from any button.
Press Tab twice from Add 1 to focus Accept, then Enter to return the final
count to the shell. Escape also accepts the current count. This is an inline session.

Read [main.py](main.py) from the model through the two messages. `update`
returns a new model and `none()` or finishes with `Done`. Compare the
[headless test](../../tests/examples/counter/test_counter.py) to the live run.
