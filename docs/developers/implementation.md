# Tubame v0.25 implementation plan

The [specification](specification.md) defines the release contract. This plan
sets the implementation order and records why the boundaries exist. The package is implemented under `src/tubame`; the acceptance matrix below
is the regression checklist for future changes.

## Independent scrolling

Wheel routing starts from the painted cell. During a one-row probe the
canvas records the stack of measured viewports, including their blank
space. An overlay can replace this stack at the probed cell. A matching
binding on a hovered control wins; otherwise walk the measured stack
inside out and consume the first movement within the active modal.
Mark inactive panes during route composition. Preserve their origins across
modal changes and exclude them from wheel, page and command routing.
The root focus clip has no scroll identity. Page keys use the focused
subtree. Neither path fabricates an arrow event.

The immutable session keeps only origins: scope, local structural slot,
configured offset and a physical displacement, optionally relative to
a keyed or ordinal row. Only the live renderer retains the last measured layout for live input.
A manually positioned pane suppresses its selected geometry path while
still styling the actual focus. When revealing focus again, recover a
visible row from the **clamped** clip, including after a partial final step.
A `request_scroll` resolves against the updated tree, after focus requests.

`LazyVStack` reuses the gapless row projection with no input entries.
Compute candidate indices at the actual scroll height. Use measured
slot positions for wrapped rows, and fall back to the complete stack if
a proposed width or either omitted edge cannot be proved. Keyed controls
retain their separate path lookup. See [pointer and page tests](../../tests/integration/application/test_scroll.py)
and the [review replay](../../benchmarks/replay.py).

## Visual design

Use semantic colors for status and emphasis. Resolve a static or
model-derived palette at the same boundary as the view. The renderer
uses the palette stored in the state for each draw, including incremental
and inline frames. It owns no second copy of the current theme. The
measurements contain unresolved styles. Color changes can reuse geometry.

`Themed` passes the session theme into passive builders during projection,
including lazy rows. Custom mark lengths flow
through the same wrapping and hit testing as user text. Group controls
preserve the difference between selection and keyboard focus. Keep
per-widget options limited to meaningful semantics: action emphasis,
confirmation emphasis, symbols and frame decoration. Reuse partial
`Style` values and `Pressable` builders for custom appearances. Do not
add a second state hierarchy for hover, focus or disabled styling.
The live driver resolves color depth before the first measure. Session
snapshots pass a monochrome flag to view projection so a button can
exchange padding for delimiters without changing its footprint.
The [appearance tests](../../tests/integration/components/test_appearance.py)
check cell roles, overrides, color-free markers and live/headless agreement.

## Public API boundaries

Use the [public import index](../users/api.md#supported-imports). Keep
implementation modules private and check the installed wheel with
`pyright --verifytypes tubame` in a fresh environment. Check the package
location as well as the module names and type completeness. A typed
interface can still expose unintended modules.

Default the message parameter of variadic stacks, grids, custom groups and
batches to `Never`. Preserve covariance for heterogeneous children. Check
declared input routes with `View.is_passive` at the point a passive value
is consumed. A callback that never returns can still own a focus target.
The check is independent of row count and does not build content.

Use `Rule()` for the default separator. Keep `TextField` and `TextArea`
as common editor configurations and `EditableText` for custom viewports.
`Overlay` takes its size from the base; `ZStack` considers all children.
These differences affect layout and are part of the public contract.

## Correctness and runtime integrity

- Reserve the TTY name under a process-local lock before saving attributes.
  Hold the lock for set operations only. Release the reservation after
  restoration, including when setup fails.
- A task-group supervisor joins each worker. Shield the join so that a
  group abort goes through the same idempotent stop operation as ordinary
  replacement. Signal the owner before explicit iterator close and await
  it in the producer task. Moving a generator's cleanup to a separate task
  can invalidate `ContextVar` tokens.
- Keep inactive control paths and row key indexes for collision checks
  through mapping, scopes and bindings. Only the top modal supplies active
  routes. Inactive identities require no row construction.
- Editor spans have explicit breaks between the prefix, value segments
  and insertion marker. Segment each part independently for wrapping,
  pointer placement, vertical movement and caret reveal. Style boundaries
  within the value already fall on grapheme boundaries. The caret covers
  the next visible cluster in color. Only an inserted fallback marker adds
  a cell and shifts subsequent click offsets. A selected LF changes the
  marker to `=` or applies selection styling to the block.
- Check closing Markdown heading hashes by trimming the suffix backwards.
  A search beginning at each space in a long run can take quadratic time.

## Expressiveness and developer experience

Keep presentation data on the view. Focus styles consult the active routes
at projection time; disabled styles use the same projected ranges as ordinary
styles. `State.focus_paths()` lazily expands route keys for inspection.
Never invoke content builders just to inspect focus order.

Use [Unicode 16 UAX #29](https://www.unicode.org/reports/tr29/tr29-45.html)
for extended grapheme boundaries. `core/_render/grapheme.py` contains generated
property ranges and a streaming boundary iterator. Regenerate the ranges
and fixtures with `python tools/update_graphemes.py UCD_DIR` using the
[16.0.0 UCD](https://www.unicode.org/Public/16.0.0/ucd/) with
`auxiliary/GraphemeBreakProperty.txt`, `auxiliary/GraphemeBreakTest.txt`,
`emoji/emoji-data.txt`, `DerivedCoreProperties.txt` and the
[Unicode license](https://www.unicode.org/license.txt) saved as `license.txt`. Run `uv run --frozen ruff format src/tubame/core/_render/grapheme.py` after regeneration.
The generated tables and tests include the full license. No downloads occur
at runtime. ASCII editors use a range; non-ASCII editors index source
boundaries once per value. Selection and the moving end of a drag are
session data. Project selection as styled spans; calculate marker geometry
from the same isolated parts. Reconcile offsets after controlled updates.

For display, `core/_render/cells.py` recognizes runs of independent NFC characters
with known widths, including kana, common ideographs and printable ASCII.
Check the entire run across style boundaries before skipping segmentation.
Limit this check to 4,096 code points so long lines can stream into a clipped
viewport. After general segmentation, reuse normalization and width results
for up to 128 clusters of at most 16 code points each within one iterator.

[Textual Input](https://github.com/Textualize/textual/blob/main/src/textual/widgets/_input.py)
keeps a selection and handles paste separately. [Bubbles textinput](https://github.com/charmbracelet/bubbles/blob/master/textinput/textinput.go)
also consumes paste as a distinct message. Keep terminal framing in the
decoder, normalization in the editor and effects in the application.
[Rich Syntax](https://github.com/Textualize/rich/blob/master/rich/syntax.py)
motivates logical line highlighting. The [Markdown tests](../../tests/unit/builtin/content/test__markdown.py)
pass a code block renderer using public factories.

## Decisions

| Decision | Reason | Trade-off |
| --- | --- | --- |
| Keep application state in one immutable model | A message sequence is reproducible without a terminal. | The application owns domain state and request generations. |
| Store focus in immutable runtime state | Tab navigation works across reusable components without application plumbing. | Only an explicit request redirects surviving focus. |
| Use `View[M]` and `Command[M]` with the same `map` operation | Parents can wrap input and completion messages with one constructor. | Callback purity requires discipline and behavioral tests. |
| Use deferred job factories | Effects can be composed locally without a global effect interpreter. | Closures cannot generally be serialized or compared by value. |
| Return one layout plan from a callable | Measurement and placement share wrapping decisions. A plain function can implement a custom layout. | Rejected proposals may compute unused placements. |
| Grow inline reservations on demand | A relative origin works without a terminal cursor-position query. | Growth can scroll earlier output; shrinking clears unused rows without restoring history. |
| Use cell-aware row differences | Intervals preserve complete glyphs and reduce sparse output. | Fragmented edits can add cursor moves or fall back to whole rows. |

## Component ownership

The [composition helper](../../src/tubame/core/_scope.py) pairs one stable owner
segment with a pure lift. In [Pulse](../../examples/pulse/src/pulse/main.py), the
same names and wrappers previously appeared at eight call sites across
three pages. Three declarations now cover the views, commands and sources.
The [dual picker](../../examples/gallery/src/gallery/dual_picker.py) no longer needs its
own overloads. Its mapper closes over the name alone so a retained source
does not extend an old picker model's lifetime.

Keep `Scope` outside the application driver. Delegate to the existing
`scope` and `map` operations without inspecting job factories or routes.
The [type and ownership tests](../../tests/unit/core/test__scope.py) exercise
description kinds, nested paths and lazy conversion. The [driver tests](../../tests/integration/application/test_composition.py)
use colliding local keys and a cancelled job that returns a late value.
A parent keeps explicit control of child updates, `Done`, source lifetime
and page visibility. A scope has no registry and needs no teardown.

`_work.Work` indexes named jobs and sources separately by owner path and
local key. Anonymous jobs use the owner token in place of a key. Keep all
finite entries until acceptance, cancellation or failure: a task can finish
while a stale result is still queued. Check the original token before
removing a reused address. Named replacement uses dictionary lookup.
Subtree cancellation scans pending jobs once and compares tuple prefixes.
Source reconciliation validates the complete desired set before stopping
old owners. Changing a view never implicitly changes that set.

Test local replacement, structural path collisions, cancellation-resistant
tasks, old queued deliveries after reopening, and source retention across
reordering. Run the same picker in both terminal modes. Preserve batch order
for scheduling without imposing an order on independent completions.

### Terminal-free test sessions

`testing/_pilot.py` owns the mutable test cursor over immutable application
states. Delegate input and final snapshots to `App`. Use `State.size` on
each input so automatic inline growth, wrapping and page navigation follow
the supplied terminal dimensions. The diagnostic paths on a failed
`State.focused` request read at most six entries to show five examples.

Use `Command.visit` to record waiting factories. Keep each running job's
identity distinct, including anonymous jobs and later uses of the same
key. Simulated results bypass factories. A real await runs in the caller's
task, so suppression of a late value requires no background task group.
Share source address validation with the live driver. The pilot keeps
descriptions only; the live driver owns cancellation and delivery receipts.
[Tests](../../tests/unit/testing/test__pilot.py) cover replacement during an
await, invalid source sets, terminal modes and failure diagnostics.

## API stabilization

Normalize key arguments in `core/_input.py` for `App.key` and `View.bind`.
`Pilot.press` delegates to `App.key`. Keep pointer bindings separate from
key normalization. Expose frame policies through the `Layout` protocol;
only internal rendering code needs the concrete frame and bounds types.

Design around the current use cases. Keep focus identity, navigation and
clipping independent. The [API tests](../../tests/contracts/test_public_api.py)
exercise each through the same application and check example imports against
the public package. Avoid aliases and old-signature fixtures during development.
Keep [the API guide](../users/api.md), type fixtures and installed-wheel checks in sync.

`View` describes composition. Only `core/_view/core.py` unwraps the projection
function and route table. `ScrollView` preserves the table and wraps the
projector. `FocusGroup` and `scope` use the same path-prefix operation.
`App` dispatches through the route table and creates a new state. Keep
renderer trees, cursor replies and message envelopes outside `View` methods.

A control's `id`, a scope's `name` and an item's `key` serve different
purposes. Use `on_press` for activation,
`on_change` to propose a controlled value and `on_select` to pick an item.
Preserve `View[Never]` for passive content. Changes to these conventions
require examples for callers and an explicit decision in the specification.

## Module ownership

Start with an application example. Keep repository logic, navigation choices
and visual conventions specific to that application there. When several
applications need the same behavior, try implementing it using only the
[public API](../users/api.md#supported-imports).

| If the addition ... | Put it in | Example |
| --- | --- | --- |
| Places children using `Group` and the public `Layout` protocol | `builtin/layout/` | `Split`, `VStack` |
| Provides a control, decoration or dialog | `builtin/layout/` | Group factories and reusable placement policies | Renderer assumptions |
| `builtin/shortcuts/` | Shortcut declarations and hints | Input dispatch |
| `builtin/selection/` | Key movement and reconciliation | Focus and scrolling |
| `builtin/effects/` | Error mapping and timer streams | Scheduling and task ownership |
| `builtin/widgets/` | `Button` and `ButtonVariant`, `Panel` |
| Formats domain data into passive views | `builtin/content/` | `Markdown`, `Sparkline` |
| Describes key bindings or presents their hints | `builtin/shortcuts/` | `Keymap`, `ShortcutBar` |
| Transforms model-owned selection values | `builtin/selection/` | `reconcile_selection` |
| Composes existing commands or subscriptions | `builtin/effects/` | `attempt` using `task`, `every` using `stream` |
| Drives an application in tests | `testing/` | `Pilot` |

Choose one owner by the behavior it promises. For example, a timer belongs
to effects, a frame drawn for a supplied tick belongs to content, and deciding
when to show it belongs to the app. Add a private module under the feature
and export its supported names from that feature's `__init__.py`. Add a new
feature only when the existing responsibilities do not fit. Record its public
exports, dependency direction, unit tests and installed-wheel checks together.

Treat Core contracts as long-lived. Propose a Core change only with a small
example showing the missing capability, the alternatives tried with public
APIs, and tests for both a custom implementation and the standard use case.
A new visual style alone does not justify a new primitive. `Stack`, `Tracks`
and `Layers` remain geometry policies in Core because the renderer uses
their measurement guarantees. `HStack`, `Grid` and `Overlay` apply them using
`Group` in Builtin. New layouts can be ordinary callables without any changes
to the renderer. `LazyVStack`, `LogView` and `Spacer` participate directly in
projection or measurement and remain in Core.

The table below lists implementation owners relative to `src/tubame/`.

| File under `src/tubame/` | Owns | Keep out |
| --- | --- | --- |
| `__init__.py`, `py.typed` | Package marker and typing metadata | Initialization, I/O, application launchers |
| `testing/_pilot.py` | Headless scenarios, deferred test jobs and assertion diagnostics | Terminal I/O, task supervision |
| `core/_app.py` | Models of a session, modes, `App`, `State`, `Done`, headless transitions and session rendering | Reading file descriptors, managing tasks |
| `core/_scope.py` | Shared child identity and typed message conversion | Child models, navigation, task lifetime |
| `core/_subscription.py` | Lazy streams and mapping | Task ownership, application state |
| `core/_work.py` | Per-session owners, replacement, delivery receipts and cancellation | Terminal I/O and application updates |
| `core/_command.py` | Deferred work, one-shot focus intent, error mapping, composition | Loop ownership, task lifetime, application services |
| `core/layout/_core.py` | Geometry, alignment, measurement protocol and plans | View and renderer dependencies |
| `core/layout/_bounds.py` | Insets, fixed and ranged dimensions, expansion | Sibling allocation |
| `core/layout/_stack.py` | Stack placement and weighted allocation | Focus and styles |
| `core/layout/_composition.py` | Responsive tracks and layer placement | Cell compositing |
| `core/style/_color.py` | Color values, semantic roles, immutable themes and depth choices | SGR codes, environment detection |
| `core/style/_rich.py` | Immutable composition and range editing | Layout, tokenization and ANSI |
| `builtin/content/_code.py`, `builtin/content/_markdown.py` | Source, data and document formatting, parser adapters | File I/O and dependency detection |
| `builtin/content/_chart.py`, `builtin/content/_live.py` | Charts and spinner frames | History ownership, clocks and scheduling |
| `core/style/_core.py` | Partial and resolved styles, spans, borders and immutable cells | Layout, mutable buffers |
| `core/_input.py` | Public focus paths, key, paste and mouse values and normalization | Terminal escape codes, callbacks |
| `core/_view/routing.py` | Active paths, priority, bindings, navigation and typed replies | Terminal I/O and layout |
| `core/_view/core.py` | `View`, `Text`, `ScrollView`, `LogView`, row projection, message mapping, identity and modifiers | I/O and device-dependent colors |
| `core/_view/editing.py` | EditableText, selection and literal insertion | Model ownership and viewport policy |
| `core/_view/controls.py` | Pressable, PressableRows, ControlState and activation | Application state and effects |
| `core/_view/containers.py` | Child composition, focus groups and spacers | Cell painting |
| `builtin/widgets/` | Controlled and presentational components built from public views | Geometry internals, terminal commands |
| `core/_events.py` | Private message envelopes and driver notifications | Byte decoding and application messages |
| `core/_render/caret.py` | Editor offsets, wrapped motion and pointer columns | Dispatch, model updates and terminal I/O |
| `core/_render/history.py` | Log and document widths, physical extents and visible ranges | User input, styled glyph storage |
| `core/_render/cells.py` | Normalization, glyph width, wrapping and span boundaries | Theme and capability lookup |
| `core/_render/grapheme.py` | Unicode 16 boundary properties and segmentation | Terminal width and styling |
| `core/_render/geometry.py` | Element and box trees, per-pass measurement cache, nested viewports, row coverage and placement validation | Input dispatch and terminal writes |
| `core/_render/reuse.py` | Eligibility, resource bounds and measurement reuse across draws | View callbacks, message handlers and terminal state |
| `core/_render/paint.py` | Rectangular clipping, hit probing, style inheritance, immutable frames, changed rows and cell intervals | Escape sequences |
| `core/_terminal/input.py` | UTF-8 and escape-sequence parser state | Reading from the OS and scheduling timeouts |
| `core/_terminal/ansi.py` | Color depth selection, reduction and row encoding | File descriptors and layout |
| `core/_terminal/screen.py` | Alternate and inline screen ownership, frame cache, output planning and cursor positioning | Reading dimensions, input decoding |
| `core/_terminal/session.py` | POSIX descriptors, lifetime of input readers and timers, resize observation | Calling user updates |
| `core/_runtime.py` | FIFO delivery, task group, session orchestration | Geometry decisions and application-specific actions |

### Dependency directions

Core must work with the entire Builtin tree removed. Its implementation
imports sibling owners directly. A Builtin feature may import private
implementation modules within its own package. Across boundaries it uses
only named public exports, just like an application. Keep dependencies
acyclic. The package markers `tubame` and `tubame.builtin` load no features.
`testing` has a separate role: it shares subscription reconciliation with
the driver. [Architecture tests](../../tests/contracts/test_architecture.py)
enforce ownership and exercise Core in isolation.

The arrows point from consumers to dependencies. Unqualified private names
below belong to Core.

```text
builtin.{widgets,content,shortcuts} -> builtin.layout
builtin.* -> public core, core.layout, core.style
_view -> _render.geometry -> _render.cells -> layout
_app -> _view, _render.paint, _command, _subscription, _events
_view, _render, _app -> style
_view -> layout, _events, _input
_app, _terminal.input, _terminal.session -> _input
testing -> _app, _input, _subscription, layout
_work -> _command, _subscription
_runtime -> _work, _app, _input, layout, _command, _events, _terminal.session
_terminal.session -> _terminal.input, _terminal.screen, _terminal.ansi, _events, style
_terminal.screen -> _terminal.ansi, _render.paint, style
_terminal.ansi -> style
```

The live entry point makes one local import of `_runtime` in `App.run_async`.
This keeps the POSIX driver out of the import path for pure, headless use.
The driver calls the same `App.key` and `App.send` as a test. Keep new
dependencies pointing toward pure values and policies. For example, the
grid policy takes `Child` measurements in `core/layout/_composition.py`; `Grid`
composes children with it in `builtin/layout/_containers.py`. A new key sequence starts in
`core/_terminal/input.py`; the meaning of that key belongs to the focused control.

### Where to put additions

- Unit tests mirror `src/tubame/` under `tests/unit/`. Replace the file name
  with `test_<stem>.py` and preserve any subdirectories. For instance,
  `core/layout/_core.py` maps to `core/layout/test__core.py`, `core/_render/cells.py` to `core/_render/test_cells.py`,
  and `builtin/widgets/_table.py` to `builtin/widgets/test__table.py`.
- Group framework workflows under `tests/integration/` by `application`,
  `components`, `rendering` or `terminal`. Put dedicated terminal programs
  under `terminal/apps/` and shared emulator helpers in `tests/support/`.
- Put import, architecture and type contracts in `tests/contracts/` and
  negative fixtures in `tests/contracts/typing/`. Check benchmark tooling
  in `tests/benchmarks/`. Neither unit nor framework integration tests
  depend on example applications.
- Each `examples/<name>/` is an independent uv project with a README,
  `pyproject.toml` and `uv.lock`. Keep `__main__.py` and `main.py` under
  `src/<name>/` and application tests (including emulator scenarios) under
  `tests/` in that project. Use only public Tubame APIs and keep application
  code and test helpers independent of other projects.
- Keep accepted contracts in `docs/developers/specification.md`, design decisions here
  and developer practice in `CONTRIBUTING.md`.

### Performance measurement

The [benchmark suite](../../benchmarks/README.md) lives outside the runtime.
Use `cases.py` and `measure.py` for calibrated microbenchmarks. Use
`replay.py` for buffered interaction through the driver and `latency.py`
for raw frame distributions and comparison. `soak.py` follows memory
across a session. `panes.py` shares a synthetic two-pane view across
construction, replay and terminal benchmarks. `terminal.py` owns private
PTY and tmux clients, including immediate and spaced input measurements.
`__main__.py` owns the CLI. Package code remains independent of the suite.

Check builder calls and retained measurements across 100 to one million
rows. Compare cold and live paths and verify command delivery. The
[interaction checks](../../benchmarks/README.md#live-interaction-regression-checks)
record application-level latency separately from these deterministic tests.

## Integration rules

### Ordered input routes

`core/_view/routing.py` stores entries in declaration order. A `Control[M]` has
one path and handler. A `Run[M]` has a nonempty `KeyPaths` index and one
handler taking a local row number, input and cursor. A run requires one
target per key, a common path prefix and one directional focus group. Use
no entries for an empty collection. Use separate entries when controls
have different navigation groups. The run is an internal representation;
`PressableRows` exposes this behavior to widgets and applications.

`Routes[M]` is covariant. A position consists of the entry ordinal and
local row ordinal. It is valid only during dispatch; persistent focus always
uses a path. Locate the active target once. After bindings and the active
handler decline the event, Tab steps across entries and wraps. Arrows
skip other groups and stop at the group's ends. Wheels leave keyboard navigation unchanged. None of these
moves constructs the destination handler.

Each key index owns a tuple and a read-only inverse. Scope prefixes and
binding membership share that index without retaining a handler. Mapping
lifts a delivered message once, preserving cursor-only replies. Combining
siblings checks path collisions before selecting a modal subtree. Distinct
run prefixes need no key scan. Runs sharing a prefix require checking
their keys for overlap. Search is linear in the number of entries, with
expected constant-time lookup inside each run. `row_lookup()` returns
ordinals for projection independently of input callbacks.

Consecutive `bind` calls share a control path set and a tuple of keyed
runs. The first binding records the validated active and hidden tuples
on the resulting routes. Reuse requires both tuples to be identical by
reference. Replacing either one discards the record and checks collisions
again, including when a modal hides siblings. Individual bindings keep
only the membership collections, never the route entries or their handlers.

### Natural width and fitting a frame

A finite horizontal stack can assign the remainder to a single growing
child without probing its natural width when the full gap is guaranteed
and no sibling's ideal exceeds the remainder. If the growing child is
shorter, it receives all surplus. If it is longer, water filling leaves
the smaller siblings at their ideals and assigns the same remainder.
Probe normally when gaps can shrink, several children grow or a sibling
could lose width. This rule applies to every child, including spacers.

For an unbounded width probe from a finite horizontal stack, `solve`
can compute a `Size` without constructing boxes for the discarded
allocation. It invokes the same built-in `Stack` and single-child
`FrameLayout` policies with measurement proxies, so final height offers,
minimums, gaps and weights still participate. Finite child proposals and
unknown policies go through the normal box builder in the same solve,
including validation of custom slot counts and limits. The final placements
use ordinary layout, coverage checks, clipping and hit testing.

A scroll reserves its capped height and gives its content unbounded height.
Its intrinsic width is therefore independent of the outer height, offset
and focus-following translation. For a scroll without a candidate window,
measure the child at unbounded width and height. This lets a nested stack
share its result across different height proposals. A windowed scroll
reuses the projected candidates and measures omitted ranges in batches
of at most 64 rows. Each row in a gapless vertical stack receives its own
natural height independently of its siblings. Take the maximum batch width.

Text, unconstrained frames, horizontal stacks and equal tracks consisting
of these elements preserve their natural width at that height. Use the
normal glyph rules for text and `core/layout/_composition.py`'s `natural_tracks`
for both sizing and placing a grid. Its unbounded width uses the widest
cell, minimum track width, effective column count and horizontal gaps.
An opaque descendant sends the batch through full layout, including the
final height proposal. A hidden row can still determine the widest cell.

The natural and fitted root passes share box results by live node and
exact proposal, size results by node and height for unbounded width,
and window widths by scroll identity. Release all three caches when
the solve finishes or fails. Resizing or changing an off-screen label
requires no application invalidation. This does not extend the bounded
session cache or retain natural widths between draws. Unbounded final
slots, arbitrary wrappers and uncertain coverage can still require the
complete tree.

### Focus-following vertical stacks

Projection and measurement share the optimization. The `compose` function in `core/_view/core.py` recognizes
a built-in gapless vertical `Stack` with one control per direct child and no
modal route. Each default `ScrollView` shares a local path lookup between session
reconciliation and projection. Keep viewport membership across modal
boundaries even though only the top layer routes input. The session stores
the most recent surviving path and optional editor offset for each inactive
viewport. Pass this target down for geometry only and stop forwarding its
selection at the owning viewport. Routes,
bindings and item construction still cover every child. Neither a widget
name nor a private widget-to-renderer import is needed.

Styling a row projection preserves its range function. Apply the style to
the projected stack root for each candidate range, intrinsic batch or full
fallback. Moving style to the viewport changes how blank cells inherit
background colors. Keep the original modifier order.

For a sized input transition that moves focus or the caret, measure the
previous state at the supplied size. Pointer hit testing, vertical caret
movement and position capture share one lazy measurement per event. Record the selected leaf's path,
scroll nesting depth and top relative to each clip. This top may be
negative for a long editor. Keep these values in the immutable session;
rendering and hit testing never commit scroll state. Given the old
control's new top `y` and saved relative row `r`, start at `y - r`.
Clamp to `[bottom - height, top]` for the new target, preferring its
top when oversized, and finally clamp to the content. Keep a separate
inactive target so modal return and a click's original frame can differ.

For a direct `PressableRows` target, the route index identifies the
selected child before its body is built. Defer its window until the
layout supplies a proposal. Use the smaller of the configured height
and the offered height for H, and share the projection for equal H
within the current solve. The scroll still reserves its configured
height subject to the proposal. Composite controls can have deeper
selection paths and retain their existing projection policy.

When focus following is disabled at offset zero, use the same measured
slice as passive rows, retaining the control targets and the absolute
line displacement for manual scrolling. An enclosing clip may need the
position of an omitted target; measure the complete stack in that case.
At zero height, probe a candidate for width before falling back to all
rows. A narrow row cannot establish the width of hidden siblings.

With no previous position, project H candidates ending at the focused
index i, starting at `max(0, i + 1 - H)`, or start at zero without a
target. For a retained position, allow successors below i to cover the
previous window. A distant upward jump can start at i and reveal its top.
Nested selection falls back to ordinary projection. This range is tentative:
an unbounded vertical stack assigns natural main-axis lengths independently,
but the width and the actual height of a slot's contents can still vary.

- At each concrete proposal, require the measured width to fill the finite
  offer. An omitted child cannot then increase the cross-axis extent.
  An intrinsic probe must account for all rows, even when a bounded
  `HStack` requests it. A width-only scan can avoid retaining all boxes.
- Check that the slice spans at least the effective viewport height.
  With a retained position, verify both omitted ends against the actual
  clip before accepting the slice. Otherwise, if predecessors were
  omitted, the last candidate must be the focused
  row and its actual bottom must reach that height. The ordinary reveal
  rule then hides every omitted predecessor and needs no successor.
  Fall back for a caret in this case, since it can reveal an earlier line.
- Keep the original child index in selection paths. A sliced box records
  its first child so all enclosing viewports translate the selection
  consistently. Paint and hit testing traverse the same measured slots.
- The complete projection is available on demand and cached only inside
  `solve`. Insufficient coverage and intrinsic probes may incur extra work.
  Arbitrary offsets on control stacks, gaps and custom stack policies retain
  normal traversal. No application state is retained between frames.

The [window tests](../../tests/integration/rendering/test_windowing.py) compare against
a custom policy delegating to the same stack algorithm with full traversal.
Use `render.list`, `render.table`, `render.tree` and `input.hit` to measure
prepared views; use `build.list` separately for construction cost.

### Log history

`LogView` snapshots its finite input once. `core/_render/history.py` records
the cell widths and explicit line boundaries needed to place each entry.
Single-line ASCII needs only a length. Other text uses the same grapheme
and width rules as `Text`. A bounded dictionary within construction shares
repeated fragments; no user text is stored in a process-wide cache. Adjacent
entries with the same width sequence share a run. Styles and links stay
on the original entries.

When the proposed width accommodates the natural width, use the recorded
extent. Otherwise compute the wrapped size of each run, including the gap
before a wide glyph that would cross the edge. The full width and height
determine placement, wheel bounds and the clamped physical offset. Select
entries by direct index when every entry fits one line, or count from the
nearer edge for wrapped logs. Only intersecting entries produce styled
text boxes, with absolute row positions inside a full-height body. A
partial entry is wrapped in full. Root viewports can apply a known terminal
height on the first pass because they reserve their configured height.

[History tests](../../tests/unit/core/_render/test_history.py) check extents against
ordinary wrapping and count the actual text wraps. [Session tests](../../tests/integration/rendering/test_log.py)
compare the optimized view with a complete stack after input and resizing.
Measure construction and prepared rendering separately with `build.log`
and `render.log`. Variable-width histories can still require a linear scan
of run widths at a narrow proposal.

### On-demand collection content

`PressableRows` uses one `Run` for all nonempty rows and a `RowProjection`
over the same immutable item tuple and ordered keys. Its input handler
resolves activation and per-item shortcuts without invoking the content
builder. Projection calls the shared `Pressable` frame helper directly,
without constructing an intermediate control or per-item view wrapper.
The shared stack window retains full selection indices and the fallback
for natural sizes. A non-modal scope on a row projection preserves range
selection by forwarding the requested bounds with the extended prefix.
The public factory owns neither scroll height nor focus group.

`ListView` supplies a focus marker and reverse style to `PressableRows`.
With selection enabled, pair each item with its key once during capture.
Check membership when projecting a visible row. The default path avoids
allocating those pairs. Trees already carry keys on their nodes. A shared
prefix keeps the header aligned with focus and selection markers. Only an
empty set of row routes produces a passive body in this helper; substitute
the placeholder before applying the viewport and focus group.
[Collection tests](../../tests/integration/components/test_collections.py)
exercise one-shot inputs, filtering, disclosure, narrow marks and hit tests.

`Table` delegates its body to `ListView`, keeping the header outside the
viewport. `Tree` checks keys over the whole forest with an iterative
depth-first traversal. It indexes only the visible `(node, depth)` pairs,
deferring indentation, disclosure markers and labels to projection. Its
per-item bindings produce inert toggle descriptions. A single `map`
delivers the winning action to `on_toggle` or `on_select`, so navigation,
unmatched keys and higher-priority bindings invoke neither callback.

The shared primitive validates each nonempty ID before requesting the
next item. It reuses a plain input tuple and snapshots other iterables in
one pass. Duplicate detection runs over the collected keys. The input
index, viewport and measurement policy are the same for standard and
custom rows; widget modules need no routing or rendering imports.

`Text` and `FlexibleText` share an immutable empty route set. Composing
only these empty routes reuses it; a single child can pass its routes
through unchanged. Binding, mapping and scoping still produce new values.
Headless projections rebuild visible rows. A reused state may spend more time
rebuilding expensive visible content, particularly without a height limit.

Custom controls can use the same `Pressable` builder. A deferred arbitrary
`View` would need its control paths and bindings before projection.
Reusing a whole view by data identity could also preserve stale message
handlers. Neither optimization is part of this contract.

### Changed cell intervals

`differences` first rejects equal rows. On an eligible row,
`_render.paint.intervals` compares the two resolved rows and returns
half-open ranges. An equal continuation cell cannot end a range: its
leading glyph may have changed. A range cannot start at a continuation
in either frame because any difference in the trailing cell also changes
the corresponding leading cell or its width. This relies on `Frame`'s
paired-cell invariant. Ranges are independent of terminal commands.

`_terminal.screen` uses whole rows on the first draw, after invalidation,
on width changes, below eight cells and when four samples suggest dense
changes. Otherwise, it joins gaps of up to six cells and falls back after
16 runs. These are performance choices. Each run starts with an absolute
position on the alternate screen or a carriage return and optional forward
movement inline. Inline patches preserve the rest of the row; whole inline
replacements erase it first. The encoder closes links before cursor movement but
keeps the current SGR attributes across runs on the same row. Both paths
reset attributes at row end and return to the same anchor.

For a valid frame each complete row needs at least its width in UTF-8
bytes, plus positioning. If a patch exceeds that lower bound, compare
its actual byte length with a complete row. This limits repeated SGR
and OSC 8 overhead. The planner does not attempt global minimization.
The [replay tests](../../tests/integration/rendering/test_intervals.py) check encoded
cells, styles, destinations and cursor state against fresh draws.
The [terminal driver](../../tests/integration/terminal/apps/interval_app.py) exercises
overlapping wide glyphs and writes at the usable right margin in tmux.

### Glyph and cell sharing

`wrap` uses a fixed table of 95 immutable printable ASCII glyphs for
unlinked text with the default span style. For bounded ASCII lines the
prefix that fits plus one overflow character is sufficient: control
characters also occupy one cell after sanitization. Newlines are structural.
An exactly full row stays open until a new base character or a line break
arrives, allowing a combining mark in the next span to modify its last
entry. That modification replaces the glyph in the row.

Mixed text uses the Unicode boundary rules before treating a single printable
ASCII character as one cell. Characters without grapheme, pictographic or
Indic properties can only join a preceding Prepend character. Preserve spans
whose ends already align with clusters. Other clusters still go through NFC
and the same width and control policy.
A local dictionary reuses plain non-ASCII glyphs until it contains 128
distinct entries, then wrapping constructs them directly. Styles and links
outside the plain path stay on individual glyphs.

A layered background replaces a contiguous row slice. Erase wide glyphs
split at either edge and clear any hit target under the fill. A glyph
overlay only needs to erase wide cells before assigning its new target.

Canvases share unlinked single-character ASCII cells by resolved
style. Style lookup is reused within a line while the local style
object stays the same. Positions, clips, target ownership, overlap checks
and wide-cell erasure are evaluated on every draw. Reusing a measured
`Box` alone cannot justify copying cells from a previous frame: inherited
styles and underlying layers can change independently.

### Session-local incremental layout

`run_session` creates one `Renderer` for the terminal session. It projects
the current view on every draw. Geometry still memoizes a node and proposal
within each `solve`. On a miss for a targeted group, an optional measurement
function can reuse a previously measured control subtree. Both automatic
inline measurement and the final viewport solve share the draw's entries.
A failed draw cannot replace the previous generation. A completed snapshot
can be reused even if a concurrent resize prevents sending it to the terminal:
the next draw checks the new proposals. Screen ownership and output history
stay independent.

- In a mouse-enabled session, retain the last completed layout for mouse,
  keyboard and paste input. A scroll command may use that geometry only
  when the model object and input state are unchanged and focus is not
  requested. Require identical state (a weak reference) and viewport dimensions;
  otherwise measure again. The layout consists of measured boxes, including
  off-screen content when full measurement was necessary.
- Combine up to six identical buffered wheel events for flat panes without
  a matching binding, modal or subscription. Keep the first different event
  for the next iteration. Nested panes need individual boundary checks.
  For virtual windows, resolve intermediate origins when a burst crosses
  the measured slice. The row used as an anchor affects later reflow.
  Share bounded row projections and measurements across these intermediate
  layouts. Discard both at the end of the burst and repeat hit testing at
  every step. For a flat passive lazy pane with a partial slice, the slice
  proves the offered width and the pane reserves its height. Moving its
  origin cannot change the size returned to any parent probe. Solve just
  that pane and replace the boxes along its path while all other origins
  and focus positions remain stable. Fall back to full layout for keyed
  windows, uncertain geometry or a changed sibling. The final draw still
  runs the ordinary renderer. The recursive layout helpers compare the root
  by its identity key so their cycles cannot retain the projected tree and
  its row builders after the measurement tables are cleared.
  Skip unchanged pointer frames with no command. Share immutable unlinked
  ASCII cells across frames for up to 64 resolved styles.
- Index control rows by scoped target path or passive row ordinal and
  exact finite-width proposal. For ordinary groups, visit at most 256
  projected nodes in declaration order before measurement. Assign local
  numbers to built-in groups outside control rows and scroll projections.
  This order is independent of which layout probes hit the cache. Group
  keys include the exact proposal, including natural width when requested.
  The number only selects a candidate: require equal projected groups
  before reusing a box. Local styles, links, focus indicators, text and
  layout values participate in equality. Ancestor positions, inherited
  colors and clipping are applied again.
- Rectangular `Pressable` targets wrap content in a shared unconstrained frame with no growth.
  This has the same placement as zero padding and a comparable value policy.
  The eligible subtree consists of plain text, spacers and built-in stacks,
  tracks, layers or frames. Glyph hit areas store their paths as part of
  the text projection; dispatch always uses the current routes. Reject
  nested control groups, editors, custom policies, adaptive callbacks,
  outlines and scroll projections before comparing. No user handler, route
  table or application model belongs in this cache.
- Collect only entries used by this draw. Limit each generation to 256
  entries and 65,536 units counting projected nodes, spans and
  characters in paths, text and destinations. This bounds inputs rather
  than predicting allocator bytes. Two generations may coexist while drawing.
  Only admit a newly measured parent if it still fits after its children
  have consumed their share. Dense changes still pay eligibility and
  comparison costs. Compare `fresh.subtree` and `session.subtree` for an
  isolated header change over independently constructed equal panels.
- `State.cells`, `State.lines` and pointer probes continue to work without
  a session cache. [Equivalence tests](../../tests/integration/rendering/test_incremental.py)
  check warm and cleared sessions against those independent snapshots.
  The final cell comparison remains authoritative for terminal output.

### Reusing projected rows and painted cells

Within a draw, overlapping probes check the current projection candidates
before the previous generation. The index holds at most 256 elements,
including passive text. Inline and headless scroll projections start with
an empty local index. Only eligible measured groups can enter the next
full-screen generation. A cache miss always invokes the ordinary builder.

Within one `solve`, a lazy scroll reuses the group for an identical
start and end on the same scroll node. The ordinary measurement cache
still checks the proposal: outer heights can share a body measurement
at equal width, while changing width recomputes wrapping and placement.
Clear the slice index when the solve ends, including on failure.

For `FullScreen`, separate three questions:

1. Can we skip a pure row builder? Each `PressableRows` and `LazyVStack`
   factory owns a private token. The projection index uses that token,
   prefix, ordinal, monochrome mode and focus decoration, and expires on theme changes.
   Only groups admitted by the current measurement cache survive a draw.
   Tokens carry no references to closures or models. Rebuilding an application
   view can still produce equal groups that share a measurement.
2. Does a fitted proposal change a row? A gapless, top-leading vertical
   stack with finite width and unconstrained height can directly place
   targeted or ordinal labels at their natural heights. Check every row:
   only built-in, single-child frames around text, without vertical minimum,
   vertical growth or editor state, qualify. Other stacks use normal allocation.
3. Can we reuse the actual cells? Only copy a complete measured rectangle
   when box identity, inherited style, layering, theme and base background
   agree and the destination still contains only the base blank. Check this
   at the point of painting, before any later overlays. A clipped row or a
   nonempty backdrop takes the ordinary path. Retain at most 32,768 cells
   for one generation. Placement can change, including between two scroll
   origins. Pointer probes always use the current geometry and paint order.

Publish all three indexes only after a successful draw. Neither a session
snapshot nor an application callback needs to invalidate a region. The
final frame diff still governs output, independently of reuse.

[Textual's compositor](https://github.com/Textualize/textual/blob/main/src/textual/_compositor.py)
tracks dirty regions and builds partial updates. [Ratatui's buffer](https://github.com/ratatui/ratatui/blob/main/ratatui-core/src/buffer/buffer.rs)
compares successive cell grids. [Bubble Tea's renderer](https://github.com/charmbracelet/bubbletea/blob/main/cursed_renderer.go)
checks view equality, screen bounds and pending terminal work before skipping
a render. Tubame uses local checks on immutable row values and measured
bounds. It avoids whole-model equality and application-managed dirty flags.

### Advanced content and optional adapters

Keep formatting in `builtin/content/` and immutable runs in `core/style/`. The
architecture check limits content imports to public view and style names.
Parsers produce spans or compose passive views. Wrapping, clipping and
theme resolution run once through the ordinary render pipeline.

At the root or directly inside a scroll viewport, measure a passive text
block or gapless, top-leading vertical stack of text and single-row rules
at its natural height. Use the log width policy to count physical rows,
including empty lines and gaps before wide characters. Keep the full width
and height for padding, positioning and scrolling. Only intersecting blocks
produce glyphs. Start a partially visible line at its logical beginning so
combining marks, styles, links and soft wraps agree with a complete draw.
Use ordinary layout for editors, targets, custom layouts and intrinsic widths.

Formatting and highlighting remain eager, including multiline tokens and
custom adapters. While parsing one Markdown document, reuse up to 128 small
built-in blocks by content and fence language. Custom fence callbacks still
run for every occurrence. Neither the block table nor the width fragments
survive the operation.

- [Rich Markdown](https://github.com/Textualize/rich/blob/main/rich/markdown.py)
  uses markdown-it-py, and [Rich Syntax](https://github.com/Textualize/rich/blob/main/rich/syntax.py)
  uses Pygments. Tubame ships a small line parser, `tokenize` for Python
  and JSON literal highlighting. Applications can supply `MarkdownParser`
  or `Highlighter`. Never import an optional package at framework startup.
  In an isolated environment, a Pygments 2.21.1 Bash lexer supplied spans
  through `get_tokens_unprocessed`, preserving the final newline choice.
  A markdown-it-py 4.0.0 adapter extracted table cells as passive views.
  This verifies the extension points; neither adapter is bundled.
- [Textual RichLog](https://github.com/Textualize/textual/blob/main/src/textual/widgets/_rich_log.py)
  exposes history limits and tail following. Tubame consumes an immutable
  snapshot per view. Apply the entry limit before layout, and locate the
  bottom after wrapping. `ScrollView(offset=None)` shares this behavior.
- [Ratatui Sparkline](https://github.com/ratatui/ratatui/blob/main/ratatui-widgets/src/sparkline.rs)
  illustrates cell-based data scaling. A `FlexibleText` callback selects
  the visible suffix; scaling the entire input keeps a resize from changing
  the meaning of retained points.
- [OSC 8](https://gist.github.com/egmontkob/eb114294efbcd5adb1944c9f3cb5feda)
  links belong to glyphs. Carry destinations from spans through both halves
  of wide cells. This keeps padding inert and allows a destination-only
  change to repaint. Only the terminal encoder emits the control sequence.
  Close each hyperlink at the interval boundary, even if a later run on the same row reopens it.

The [content tests](../../tests/integration/components/test_content.py) cover URL validation,
clipping, wrapping, monochrome fallback and output boundaries. The
[log watcher](../../examples/pulse/src/pulse/log_watch.py) combines a bounded model, a cancellable
stream and pure content views in both display modes.

### Component boundaries

A prototype based on `Text.bind` could handle a shortcut but had no focus
path. A button supplied a path while imposing its own bracketed label.
`Pressable` gives a passive subtree one activation target and lets its
builder render focus. `ControlState` exposes only the current theme and
three presentation flags. It carries no routes, commands or application data.
`Button` uses the public glyph hit area for styled text; other pressables
use a rectangular target by default. `TextField` delegates to `EditableText`.
Keep `builtin/widgets` and `builtin/content` limited to exported operations. Static typing rejects message-producing children.
For rectangles the renderer records ownership after painting the contents, within the
same clip. This gives an entire table row one target, including gaps.

Build `Form` in `builtin/widgets/_forms.py`. Check `View.has_focus_targets` before attaching
an ordinary Enter binding: a binding with no paths could otherwise fire
when the entire screen has no focus. Reuse focus groups, binding precedence
and stack layout. `Field` composes public views; feedback has no interaction
state. [Form tests](../../tests/integration/components/test_forms.py) cover
nested forms, disabled children, modal isolation and message types.
[The route example](../../examples/gallery/src/gallery/trip.py) keeps cross-field checks
in one pure function shared by the update and view.

Use `builtin/widgets/_forms.py` and `builtin/widgets/_choice.py` for controlled values,
`builtin/widgets/_lists.py` for shared row and viewport composition, and
`builtin/widgets/_table.py` and `builtin/widgets/_tree.py` for their own data contracts.
Keep modal surfaces in `builtin/widgets/_dialogs.py`. The architecture test checks
imports from sibling packages against the public exports. The custom card
in [component tests](../../tests/integration/components/test_components.py) exercises
focus, adaptive content, padding, scope, mapping and mouse activation
without renderer access. The [Checklist](../../examples/gallery/src/gallery/checklist.py)
exercises keyed rows, text editing and focus changes using Core alone.

### Rendering boundaries

Start new decoration work in `builtin/widgets/_decoration.py`. A control belongs in `core/_view/controls.py`
only when the public primitives cannot express its input behavior.
First try a composition in `builtin/widgets` and verify equivalent user code. Add a layout policy for a new allocation rule,
and add a rendering primitive only when existing elements cannot express its
geometry. Keep names and concrete color values in `core/style/`; platform escape
codes belong exclusively to the terminal layer. Style modifiers and theme
resolution must preserve the message type, focus path and glyph dimensions.

The [architecture checks](../../tests/contracts/test_architecture.py) verify
top-level import directions and mirrored unit-test paths. Update the dependency
allowlist and this table together when introducing a new boundary. Test a new
style with a headless cell assertion, a plain-text assertion and an encoding
test if terminal behavior changes.

### One transition path

Use the same functions for headless and live operation. `key` resolves a
control using the current view. Its result is navigation, an ignored key or
a message. `send` handles both messages from controls and completed jobs.
Commit the returned state before starting work. The driver owns scheduling;
the reducer never calls the driver. Preserve the final `Done[S]` value without
exposing a nested runtime state.

Separate the stable control path from the temporary path of child indices in
a measured tree. The first survives reorder; the second is valid only for
that projection. Build controls and geometry together to prevent mismatches.
Do not parse rendered text to locate the cursor or focus. `View.map` changes message
delivery without changing geometry. `View.scope` changes paths without
changing messages. The `Scope` helper applies both. A layout modifier wraps a subtree without changing its control IDs.

### Focus and editing

Store the current view, theme and modal history in private session data.
Keep one return path per modal path in the route table. On each transition
compare the old and new modal stacks by longest common prefix. Pop before
pushing replacements. Intermediate layers introduced in a single step
have never been active and start with no saved selection. Preserve only
the top route table for dispatch. An inactive subtree keeps its geometry
and an unmatchable prefix for hit testing. Preserve row projections when
disabling a collection.

Consume the final scoped `request_focus` synchronously after constructing
the next view. Reuse `Command` composition to lift it across boundaries;
the task scheduler only sees finite operations. This keeps ordinary
updates as pairs and avoids encoding transient intent in the model.

Supply the last usable viewport for live key events. Without dimensions,
headless and suspended sessions can still edit by logical line. On a plain
vertical arrow in an active multiline control, resolve geometry lazily,
after priority bindings. Use the final width proposal at the editor leaf.
For a primary press, reuse the clipped paint probe to resolve local coordinates.
Track original string indices across NFC composition. Account for the visible
marker cell when translating between columns and insertion offsets. Verify
against rendering every possible prefix independently, including a wide
glyph at the right edge. Keep source offsets on grapheme boundaries.

### Input design and alternatives

The first prototype tried parent-first shortcut handling. With a parent
binding for `q`, a focused query field lost the character. A control-first
trial kept the text editable. Priority bindings provide an explicit override.
Keep the order covered by [routing tests](../../tests/unit/core/_view/test_routing.py).
`None` from a handler means unhandled, a `Reply` without a message consumes
an event locally, and `Reply(Emit(None))` delivers a real application message.

The design draws on these specific examples:

- [Elm Browser.Events](https://github.com/elm/browser/blob/master/src/Browser/Events.elm)
  decodes physical events into user-defined messages. Tubame keeps terminal
  escape parsing in the driver and message selection in the view.
- [SwiftUI FocusState](https://developer.apple.com/documentation/swiftui/focusstate)
  provides programmatic focus. Here a one-shot command is reconciled
  with the paths of the rebuilt immutable view.
- [Textual's binding chain](https://github.com/Textualize/textual/blob/main/src/textual/app.py)
  motivates separate priority and ordinary bindings. Tubame records the
  eligible paths during composition; it needs no mutable parent references.
- [Ratatui's user input example](https://github.com/ratatui/ratatui/blob/main/examples/apps/user-input/src/main.rs)
  distinguishes editing keys from character input. Tubame keeps the active
  cursor in session state and lets the application accept or reject new text.
- [Bubble Tea's Update](https://github.com/charmbracelet/bubbletea/blob/main/tea.go)
  handles messages and returns work. Tubame preserves one typed update
  path for callbacks, bindings and completed commands.

A rectangle alone cannot distinguish transparent padding from a literal
space. The paint pass can: a pointer query clips traversal to one row and
tracks ownership at one column through wide-glyph erasure, borders, layer
order and scroll translations. Normal snapshots carry no message handlers
or persistent hit map. This trades an extra measurement pass per click for
a single source of truth about painted cells.

### Subscription lifetime and cancellation

- [Elm Time](https://github.com/elm/time/blob/master/src/Time.elm) merges
  desired and existing intervals, keeping processes for common entries.
  Tubame reconciles explicit keys so independent streams can share a period.
- [SwiftUI task identity](https://developer.apple.com/documentation/swiftui/view/task%28id:priority:_%3A%29)
  ties cancellation and restart to changes in a value. A source revision
  plays that role across immutable application models. Comparing freshly
  constructed Python closures would restart work on every update.
- [Textual worker groups](https://github.com/Textualize/textual/blob/main/src/textual/worker_manager.py)
  support exclusive workers. Named commands implement replacement; unkeyed
  commands preserve concurrent batch semantics.
- [Bubble Tea timers](https://github.com/charmbracelet/bubbletea/blob/main/commands.go)
  distinguish aligned and relative one-shot commands. Tubame uses a
  repeating relative delay while a source remains declared. A single
  delayed action still fits a finite command.

`Work` belongs to one driver and uses its task group. A queue entry carries
the exact owner object that produced it. Looking up only the key at delivery
would wrongly accept a value from an earlier use of the same key. Keep the
owner of a completed named job until delivery, and retain exhausted sources
until the model removes or replaces them. No task handles enter `State`.

A synchronous burst from an async iterator could otherwise monopolize the
loop. Each source awaits a receipt from the consumer before reading ahead.
The receipt is resolved on dequeue; the synchronous transition, reconciliation
and draw complete before the source gets another turn. This bounds source
backlog without dropping individual stream values or blocking input callbacks.
[Work tests](../../tests/unit/core/test__work.py) exercise a 10,000-value producer,
key reuse and stale completions. [Driver tests](../../tests/integration/application/test_subscriptions.py)
exercise virtual time, exhaustion, failure and cleanup. The
[system monitor](../../examples/pulse/src/pulse/monitor.py) keeps measurements outside `view`
and `update`; its OS-specific probes are local to the example.

### Inline height changes

The v0.6 monitor exposed two different quantities. Its first loading frame
needed six lines, yet a sample needed twelve. Holding the initial layout
height clipped the disk row and controls. Padding the loading state worked
only when the author could predict later content. A search result, a tree
or a stream need not have a known maximum.

We inspected the following implementations at the linked revisions:

- [Rich LiveRender](https://github.com/Textualize/rich/blob/7d1483398facc2a90e7dd247cf5a355980fb2d97/rich/live_render.py#L51-L105) tracks the last shape, moves up and
  clears old lines, and applies a vertical overflow policy.
- [Textual Screen](https://github.com/Textualize/textual/blob/f69e7d783f28bea326823a6a8d03ac7c2f4e6a18/src/textual/screen.py#L1194-L1209) computes the current inline height and
  requests clearing when that height decreases.
- [Ratatui Terminal](https://github.com/ratatui/ratatui/blob/6db589aae4b03d43382bbebc1c85b706ca4a25a6/ratatui-core/src/terminal/inline.rs#L36-L87) supports changing the requested inline
  height, capping it and scrolling for the overflow below the screen.
  Its viewport stores an absolute origin. Tubame uses relative movement.
- [Bubble Tea](https://github.com/charmbracelet/bubbletea/blob/5fa601554ac54b88b389c6a313866229d1f07bac/cursed_renderer.go#L387-L419) derives inline frame height from the current
  content and limits the retained area to the visible screen.
- [Ink log-update](https://github.com/vadimdemedes/ink/blob/2ffa3adbd694d8bd762b43e5292f81f27f3e5fa2/src/log-update.ts#L101-L118) bounds erasure of the previous frame by
  the visible terminal height. Rows that have entered history are outside
  an inline renderer's control.

**Comparison.** In a private eight-row tmux pane we put seven numbered
prefix lines above a one-row application. With the same row differencer,
we requested 1, 20, 1, 6, 2, 7, 1, 8, 3 lines. The terminal capped each
request at eight. A fixed initial reservation showed only the first row.
Releasing capacity on every shrink and reserving it again on each increase
required 24 extra line feeds. Retaining capacity required seven. Both
adaptive variants preserved all seven prefix lines in history and showed
the three final rows. These counts describe reservation output, not the
number of lines that scrolled or an end-to-end timing benchmark.

**Decision.** Use the current measured height for layout and keep the
largest physical reservation since entry or the last physical resize.
`core/_app.py` measures at the usable width. Automatic rendering passes the
measured box to `core/_render/paint.py` so ordinary content does not require a
second layout pass. `State.size` and `State.cells` reproduce the current
frame without needing any terminal history. A fixed height still proposes
a fixed viewport, including space for flexible children.

Only `core/_terminal/screen.py` knows the previous reservation. For growth
from R to H, move down R − 1 rows from the anchor, emit H − R line feeds
with carriage returns and move up H − 1 rows. Only overflow scrolls.
The old cells move together, so unchanged rows stay valid for diffing.
On shrink, clear obsolete rows and retain capacity. Commit the new frame
and reservation only after the write succeeds. On exit, `keep=True`
advances by the final used rows; `keep=False` clears the whole reservation.
This requires neither cursor queries nor synchronized output.

The [growth driver](../../tests/integration/terminal/apps/growth_app.py) and
[tmux tests](../../tests/integration/terminal/test_tmux.py) check bottom-of-screen
growth, clipped and fixed modes, rapid delivery, wide glyphs, resize,
final-frame growth and exceptional exits. The
[screen tests](../../tests/unit/core/_terminal/test_screen.py) check exact relative
movement, row reuse, invalidation and retry after a failed write.

### One terminal owner

Use a dedicated session lifetime for saved attributes, input registration,
timers, the active screen, the previous frame and the task group. Acquire
resources only after validating streams. Register cleanup immediately at each
acquisition. Prevent new work on teardown. Keep attribute restoration outside
screen cleanup so a bad write cannot leave the shell in cbreak mode.
Derive cbreak attributes from a copy of the saved settings. Clear `IXON`
and `ICRNL` for control bindings and literal paste framing, retaining `ISIG`.

Decode input incrementally. Keep incomplete byte sequences separate from
escape-sequence state. Bound parser buffers and escape timeouts. Only the
terminal writer emits control sequences. Keep a distinct continuation cell
for a wide glyph and share one width policy between wrapping and painting.
Cache only within a layout pass unless tests show an invalidation strategy is
safe. Do not retain closures or old application models in global caches.

### Screen ownership and resize tests

A resize notification invalidates a frame; it does not carry a durable size.
The runtime measures the latest terminal dimensions before composing a frame
and checks them again before output. A size change and its replacement frame
commit together. The main-thread monitor takes `SIGWINCH` only when its
handler is the system default. It releases the handler on exit and keeps a
timer fallback for embedded loops and PTYs.

`Alternate` uses absolute row origins and a filled canvas. `InPlace` returns
to the first reserved row after each draw. On resize, old logical line counts
cannot bound reflowed output. Delete the suffix from the anchor through the
bottom margin, then reserve the new region after the burst. A whole-screen
erase at the top of a primary screen can push its contents into history.
Never clear scrollback to conceal an old frame.

Use the deterministic [resize application](../../tests/integration/terminal/apps/resize_app.py)
and [emulator tests](../../tests/integration/terminal/test_tmux.py) to compare the entire
visible pane, including empty rows and the shell prefix. Check absolute cursor
position, alternate-screen state, bottom-right background and teardown.
Exercise both settled steps and bursts. Start each tmux burst with a
settled frame at the narrowest width in the sequence. The server may
apply every resize before the application can clear the old frame. If
reflow moves a line above the cursor, it is indistinguishable from shell
output. Check wide-to-narrow reflow separately with settled steps. Send
the burst as one command list and verify the final frame at a different
width. Check individual resize notifications on a PTY. Query
history separately for prior output and final results: a marker in scrollback
cannot prove that the active display is correct.

### Differences from the experiments

- Collapse the experimental key wrappers, command bridge and terminal adapter
  into one event loop using the same transition path as headless tests.
- Replace the ambiguous `None` sentinel with distinct ignored and emitted
  outcomes. Require a regression test for a button emitting `None`.
- Hide view internals, job collections and raw render trees. Validate keys
  before flattening a list, even when two items have no focusable controls.
- Move incomplete escape parsing, non-TTY validation and exception cleanup
  into the supported driver. The earlier examples are not independent proof
  of these guarantees.
- Measure nested scroll content with unbounded height. Apply viewport clipping
  after child measurement so focus and hit tests use the same slot positions.

## Acceptance matrix

Work in order. Each milestone adds its own tests; later milestones retain them.

| ID | Deliverable | Required evidence |
| --- | --- | --- |
| M1 | Package and transition core | Strict Pyright configuration; import with no TTY or side effects; typed wheel marker; a reducer can return unchanged state with work, or `Done`; no coroutine created by command construction. |
| M2 | Typed views and input | Heterogeneous stacks infer a message union; `Text` produces `Never`; `map` identity and composition; keyed reorder, removal, duplicate keys, scoped reuse and an emitted `None`; every Tab cycle visits each control once. |
| M3 | Geometry and cells | Custom callable layout; zero dimensions, odd remainders, weighted spacers, nested modifiers, full-width and combining characters, clipping, sanitization and focus after wrapping. Verify exact cells as well as size bounds. |
| M4 | Unified headless application | Run the README example through `start`, `key`, `send` and `lines`. Repeated rendering starts no jobs. Replay the same input and completion sequence and compare model, focus and visible rows. |
| M5 | Asynchronous runtime | Job factories start once per scheduling; batches preserve duplicate jobs; out-of-order results, stale success and failure, cancellation cleanup and unhandled errors are tested. Verify completion delivery after focus changes. |
| M6 | POSIX terminal driver | Private PTY tests for split UTF-8, split and coalesced escape sequences, malformed bytes, EOF, Ctrl+C, cancellation and failing writes. Restore attributes and remove readers and timers on every exit. |
| M7 | Release integration | Exercise inline, cleared inline and full screen at the bottom of a small terminal. Verify prior output, final result, prompt position, cursor, unchanged frames and no stale rows. Test a clean wheel on macOS and Linux with Python 3.13 and a newer supported version. |
| M8 | Styled rendering | Check inheritance, modifier order, wide glyphs across spans, theme-independent geometry, SGR reduction and reset, style-only differences and dashboard refresh in both modes. |
| M9 | Layout and composition | Alignment, bounded frames, weighted expansion, grid breakpoints, wide glyph overlays, resize and restoration in both modes. |
| M10 | Interaction and focus | Verify split input, typed propagation, caret visibility, modal restoration, scoped hits through nested viewports and outline navigation in both display modes. |
| M11 | Components | Test controlled values, multiline editing, keyed reorder, column alignment, tree disclosure, custom controls and CSV workflows. |
| M12 | Subscriptions and runtime | Verify source identity, named cancellation, bounded stream delivery, virtual delays, failure cleanup, repeatable PTY sessions and live monitor controls. |
| M13 | Adaptive inline height | Compare automatic, capped and fixed growth at the bottom margin. Verify stale-row cleanup, headless parity, resize and shell restoration. |
| M14 | Advanced content | Preserve token text, styles and links across wraps, verify chart scaling and tail offsets, and run live log and Markdown workflows in both terminal modes. |
| M15 | Rendering performance | Check windowed and complete geometry, cached and cold frames, deferred content with eager routing, Unicode wrapping and interval replay. Exercise the minimum usable width and recovery in both modes. Measure construction separately from prepared snapshots, with no timing thresholds in tests. |

### Required reference scenarios

1. **Counter.** Enter increments the initial count; Tab then Enter returns
   count 1. Confirm the inferred type is `App[Model, Msg]`. Reject a view
   emitting an unrelated type and an update accepting only one variant.
2. **Keyed list.** Reorder while a row is focused, activate it, remove it,
   and verify fallback. Reuse the component twice with different scopes.
   Exercise narrow screens with multi-line labels.
3. **Async picker.** Render a child with `view.map` and route its command with
   `command.map`. Simulate failure, recovery and reversed completion order.
   Move focus during a request. Verify the result reaches the correct child.
   Complete the same workflow in both terminal modes.
4. **Drawing equivalence.** Apply row differences to the previous buffer.
   The result must equal a fresh complete render. Cover shrinking strings,
   wide glyph replacement, disappearing rows, equal frames and a write failure.
5. **Consumer check.** Type-check an example importing only the installed
   package. Build without runtime dependencies, install the wheel in a fresh
   environment, and run outside the repository so local imports cannot hide
   a missing module or marker.

## Release boundary

The [v1.0 architecture review](architecture-review.md) records proposals
and acceptance criteria for the next iteration.

The [contribution checks](../../CONTRIBUTING.md#development-checks), positive
and negative typing fixtures, and the acceptance matrix are required for
v0.25. An emulator test cannot establish physical terminal glyph widths.
Record the platform, terminal, Python version and limitations of manual checks.
Document any unsupported behavior in the release notes. Expand the public
contract only through an explicit change to the specification.
