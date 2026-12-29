# Changelog

## Unreleased

These entries describe development milestones. No distribution release
is implied by the milestone numbers.

- Ctrl+S and Ctrl+Q reach key bindings. Pasting CRLF inserts one line
  break, and consecutive Escape presses no longer lose the first key.
- Modal scroll input stays within the active subtree even when scopes
  share a prefix. Batched wheel steps preserve the same virtual row
  after resizing as individual steps.
- `LogView` indexes the retained history and renders only entries that
  intersect its viewport. The default retains all entries for scrolling.
- **0.25:** `View.bind`, `App.key` and `Pilot.press` accept a character,
  `KeyCode` or `Key`. Pass modifiers, mode and style options by name.
  Use `app.mouse(state, event, size=size)` and
  `FlexibleText(render, natural_width=width)`. Import `frame` and `expand`
  from `tubame.layout` and use `Layout` for annotations. `FrameLayout`
  is internal. Pass `Stack` options after the axis by name; `Tracks` and
  `Layers` take keyword options.
- **0.24:** `tubame.testing.Pilot` drives headless scenarios, exposes
  pending work and reports visible rows and focus on assertion failure.
- **0.23:** `Scope` composes child identities, messages, jobs and sources.
- **0.22:** `Form` and `Field` support grouped editing and validation.
- **0.21:** Lists, tables and trees support controlled selection and
  empty content.
- **0.18–0.20:** Independent viewport scrolling, rendering benchmarks
  and bounded reuse of visible content in live sessions.

### Compatibility

Python 3.13+ on macOS and Linux; UTF-8, xterm-compatible terminals.
Mouse input requires full-screen mode. See the [specification](docs/specification.md)
for supported behavior and the [release checks](docs/release.md) for verification.
