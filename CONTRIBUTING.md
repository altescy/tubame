# Contributing to Tubame

## Scope and language

Write maintained content in English, including code comments, public errors,
examples, test names and documentation. Use literal non-English text when the
text itself is test data, such as a wide glyph or combining sequence. Working
records in `reports/` and `research_notes/` are exempt from the language rule.

Use the [v0.8 specification](docs/specification.md) for observable behavior.
For a change to that contract, document the previous behavior, the proposed
behavior, compatibility implications and a test that distinguishes them.
Update the specification, examples and tests with the change. An experimental
example alone does not establish a public contract.

## Code conventions

- Target Python 3.13. Keep `project.dependencies` empty. Build and development
  tools are separate from runtime dependencies. Do not require an external
  command, C extension outside the standard library or terminal package at runtime.
- Use `snake_case` for functions and variables and `PascalCase` for types.
  Declarative view factories such as `Text` and `VStack` are the deliberate
  exception. Use verbs for operations and names such as `Loaded` for outcomes.
- Prefer immutable values, frozen dataclasses and tuples. Never share mutable
  defaults. Document ownership when an internal buffer, queue or cache is mutable.
  Do not put task handles, terminal state or mutable services in application models.
- Use Python 3.13 type parameters and `type` aliases. Use explicit covariant
  `TypeVar` declarations when inference fails on a read-only interface. Keep
  model and message types explicit at public component boundaries. Use
  `assert_never` for exhaustive matches over a closed message union.
- Require strict Pyright checks for maintained Python files. Do not use `Any`,
  unchecked casts or ignores to make a public API example pass. If a boundary
  needs a suppression, scope it to one diagnostic, justify it inline and test
  the boundary. Keep Ruff's configured 120-character limit.
- Use explicit public exports. Keep implementation modules private. Public
  docstrings describe units, defaults, errors and cancellation or ownership
  rules where relevant. Keep the import path free of I/O and terminal detection.
- Keep work under `src/tubame`, `tests`, `examples` and `docs` independent of
  working records. Include the `py.typed` marker in the distribution.

## Development checks

Use `uv sync --frozen` to prepare the locked environment. Install tmux for emulator tests.
The following checks run against the maintained tree. See the
[module ownership guide](docs/implementation.md#module-ownership) before
adding files. Mirror package paths in `tests/unit/` and put cross-module
workflows in `tests/integration/`.

```sh
uv run --frozen ruff format --check src tests examples benchmarks
uv run --frozen ruff check src tests examples benchmarks
uv run --frozen pyright
uv run --frozen pytest -q
uv build
```

Set Pyright's `pythonVersion` to `3.13`, `typeCheckingMode` to `strict` and
`include` to `src`, `tests`, `examples` and `benchmarks`. Keep intentionally invalid Python
programs in text fixtures and check them separately. Use the same interpreter
and locked tools in CI. Test the built wheel in a fresh environment with no
third-party runtime libraries and from outside the checkout.

For performance work, follow the [benchmark guide](benchmarks/README.md).
Capture a baseline before changing the implementation. Keep wall-clock
thresholds out of correctness tests.

## Test conventions

- Prefer deterministic tests of `start`, `key`, `send` and `State.lines`.
  Compare application values, focus paths and exact rows, including spaces.
  Closures have identity; comparing entire views or commands is unreliable.
- Test ordering with events or controlled futures. Use deadlines to detect
  blocked tests. Do not use elapsed time as proof of task ordering.
- Pair a positive type inference check (`assert_type`) with a rejected example
  for each significant generic boundary. Check diagnostic locations and rules,
  so unrelated errors cannot satisfy a negative test.
- Use a private PTY for mode changes. Keep emulator tests isolated from user
  sessions. Clean up subprocesses, tasks, file descriptors and temporary files
  on every exit path. Mark platform-specific skips explicitly.
- Include regression tests for fixed failures. For terminal changes, exercise
  both display modes and an exceptional exit. See the
  [acceptance matrix](docs/implementation.md#acceptance-matrix).
