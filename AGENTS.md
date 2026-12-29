# Repository instructions

- Write maintained repository content in English. This includes documentation,
  source code, identifiers, comments, docstrings, diagnostics, examples and test
  descriptions. Preserve literal multilingual data needed to test terminal
  behavior. Working records under `reports/` and `research_notes/` may use any
  language. Reply to the user in their preferred language.
- Read [the specification](docs/specification.md) and
  [the implementation plan](docs/implementation.md) before implementing a
  feature. Follow [the contribution rules](CONTRIBUTING.md).
- Keep runtime dependencies empty and support Python 3.13. Keep terminal I/O
  and task execution outside application updates, views and layout functions.
- Treat the two working-record directories as experiments. Do not import them
  from the package, tests or maintained examples. Do not overwrite old records
  when changing an accepted decision.
- Mirror source paths in `tests/unit/` as `test_<stem>.py`. Group framework
  workflows by subsystem under `tests/integration/`. Put application tests
  in `tests/examples/<name>/`, including terminal scenarios. Mark terminal
  tests with `terminal` and tmux tests additionally with `tmux`. Share helpers
  in `tests/support/`. Keep contracts under `tests/contracts/` and benchmark
  tooling tests under `tests/benchmarks/`. Use only the public API in
  `examples/<name>/`. Follow the module ownership guide.
- Keep user-visible behavior, documentation and tests in sync. Report the
  checks actually run and any limitations that remain.
