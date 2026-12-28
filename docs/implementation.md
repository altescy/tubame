# Tubame v0.8 implementation plan

The [specification](specification.md) defines the release contract. This plan
sets the implementation order and records why the boundaries exist. The package is implemented under `src/tubame`; the acceptance matrix below
is the regression checklist for future changes.

## Decisions

| Decision | Reason | Trade-off |
| --- | --- | --- |
| Keep application state in one immutable model | A message sequence is reproducible without a terminal. | The application owns domain state and request generations. |
| Store focus in immutable runtime state | Tab navigation works across reusable components without application plumbing. | An unchanged request leaves user navigation intact. |
| Use `View[M]` and `Command[M]` with the same `map` operation | Parents can wrap input and completion messages with one constructor. | Callback purity requires discipline and behavioral tests. |
| Use deferred job factories | Effects can be composed locally without a global effect interpreter. | Closures cannot generally be serialized or compared by value. |
| Return one layout plan from a callable | Measurement and placement share wrapping decisions. A plain function can implement a custom layout. | Rejected proposals may compute unused placements. |
| Grow inline reservations on demand | A relative origin works without a terminal cursor-position query. | Growth can scroll earlier output; shrinking clears unused rows without restoring history. |
| Use cell-aware row differences | Intervals preserve complete glyphs and reduce sparse output. | Fragmented edits can add cursor moves or fall back to whole rows. |

## Module ownership

Start with the behavior that is changing. Keep application-specific work
in the example that needs it. Add a package abstraction when multiple uses
require the same contract. The table lists implementation owners; the
[specification](specification.md) defines public names.

| File under `src/tubame/` | Owns | Keep out |
| --- | --- | --- |
| `__init__.py`, `py.typed` | Explicit exports and typing metadata | Initialization, I/O, application launchers |
| `app.py` | Models of a session, modes, `App`, `State`, `Done`, headless transitions and session rendering | Reading file descriptors, managing tasks |
| `subscription.py` | Lazy streams, timers and mapping | Task ownership, application state |
| `_work.py` | Per-session owners, replacement, delivery receipts and cancellation | Terminal I/O and application updates |
| `command.py` | Deferred work, error mapping, composition | Loop ownership, task lifetime, application services |
| `layout/core.py` | Geometry, alignment, measurement protocol and plans | View and renderer dependencies |
| `layout/bounds.py` | Insets, fixed and ranged dimensions, expansion | Sibling allocation |
| `layout/stack.py` | Stack placement and weighted allocation | Focus and styles |
| `layout/composition.py` | Responsive tracks and layer placement | Cell compositing |
| `style/color.py` | Color values, semantic roles, immutable themes and depth choices | SGR codes, environment detection |
| `style/rich.py` | Immutable composition and range editing | Layout, tokenization and ANSI |
| `content/code.py`, `content/markdown.py` | Source, data and document formatting, parser adapters | File I/O and dependency detection |
| `content/chart.py`, `content/live.py` | Charts, log viewport and spinner frames | History ownership, clocks and scheduling |
| `style/core.py` | Partial and resolved styles, spans, borders and immutable cells | Layout, mutable buffers |
| `events.py` | Public key and mouse values and normalization | Terminal escape codes, callbacks |
| `view/routing.py` | Active paths, priority, bindings, navigation and typed replies | Terminal I/O and layout |
| `view/core.py` | `View`, `Text`, row projection, message mapping, identity and modifiers | I/O and device-dependent colors |
| `view/editing.py` | TextField, EditableText and logical line editing | Model ownership and viewport policy |
| `view/controls.py` | Pressable, PressableRows, Button and activation | Application state and effects |
| `view/containers.py` | Child grouping, stacking, keyed iteration and spacers | Cell painting |
| `widgets/` | Controlled and presentational components built from public views | Geometry internals, terminal commands |
| `_events.py` | Private message envelopes, path alias and driver notifications | Byte decoding and application messages |
| `_render/cells.py` | Normalization, glyph width, wrapping and span boundaries | Theme and capability lookup |
| `_render/geometry.py` | Element and box trees, per-pass measurement cache, nested viewports, row coverage and placement validation | Input dispatch and terminal writes |
| `_render/reuse.py` | Eligibility, resource bounds and measurement reuse across draws | View callbacks, message handlers and terminal state |
| `_render/paint.py` | Rectangular clipping, hit probing, style inheritance, immutable frames, changed rows and cell intervals | Escape sequences |
| `_terminal/input.py` | UTF-8 and escape-sequence parser state | Reading from the OS and scheduling timeouts |
| `_terminal/ansi.py` | Color depth selection, reduction and row encoding | File descriptors and layout |
| `_terminal/screen.py` | Alternate and inline screen ownership, frame cache, output planning and cursor positioning | Reading dimensions, input decoding |
| `_terminal/session.py` | POSIX descriptors, lifetime of input readers and timers, resize observation | Calling user updates |
| `_runtime.py` | FIFO delivery, task group, session orchestration | Geometry decisions and application-specific actions |

### Dependency directions

The main paths below point from consumers to their dependencies. The package
facade re-exports selected symbols. Internal modules import their owners
directly, without going through the facade.

```text
content -> view, style
widgets -> view -> _render.geometry -> _render.cells -> layout
app -> view, _render.paint, command, subscription, _events
view, _render, app -> style
view -> layout, _events, events
app, _terminal.input, _terminal.session -> events
_work -> command, subscription
_runtime -> _work, app, events, command, _events, _terminal.session
_terminal.session -> _terminal.input, _terminal.screen, _terminal.ansi, _events, style
_terminal.screen -> _terminal.ansi, _render.paint, style
_terminal.ansi -> style
```

The live entry point makes one local import of `_runtime` in `App.run_async`.
This keeps the POSIX driver out of the import path for pure, headless use.
The driver calls the same `App.key` and `App.send` as a test. Keep new
dependencies pointing toward pure values and policies. For example, the
grid policy takes `Child` measurements in `layout/composition.py`; `Grid`
composes children with it in `view/containers.py`. A new key sequence starts in
`_terminal/input.py`; the meaning of that key belongs to the focused control.

### Where to put additions

- Unit tests mirror `src/tubame/` under `tests/unit/`. Replace the file name
  with `test_<stem>.py` and preserve any subdirectories. For instance,
  `layout/core.py` maps to `layout/test_core.py`, `_render/cells.py` to `_render/test_cells.py`,
  and `widgets/table.py` to `widgets/test_table.py`.
- Cross-module behavior belongs in `tests/integration/test_<scenario>.py`.
  Place non-test drivers used only by those scenarios beside them. Keep
  negative type-checking programs in `tests/integration/typing/*.py.txt`.
- Runnable, documented applications belong in `examples/`. Keep their domain
  models and side effects local. Give larger applications a subdirectory
  when they need multiple modules. Exercise the public API without private
  imports. Add one realistic workflow to the integration suite.
- Keep accepted contracts in `docs/specification.md`, design decisions here
  and developer practice in `CONTRIBUTING.md`. Do not import working records.

### Performance measurement

The [benchmark suite](../benchmarks/README.md) lives outside the runtime.
`benchmarks/cases.py` owns fixtures and internal phase boundaries,
`measure.py` owns sampling and profiling, and `__main__.py` owns the CLI
and report comparison. Package code must remain independent of the suite.

## Integration rules

### Ordered input routes

`view/routing.py` stores entries in declaration order. A `Control[M]` has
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
skip other groups and stop at the group's ends. Wheels start from the
hovered position when it belongs to a different group. None of these
moves constructs the destination handler.

Each key index owns a tuple and a read-only inverse. Scope prefixes and
binding membership share that index without retaining a handler. Mapping
lifts a delivered message once, preserving cursor-only replies. Combining
siblings checks path collisions before selecting a modal subtree. Distinct
run prefixes need no key scan. Runs sharing a prefix require checking
their keys for overlap. Search is linear in the number of entries, with
expected constant-time lookup inside each run. `row_lookup()` returns
ordinals for projection independently of input callbacks.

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
normal glyph rules for text and `layout/composition.py`'s `natural_tracks`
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

Projection and measurement share the optimization. `View.compose` recognizes
a built-in gapless vertical `Stack` with one control per direct child and no
modal route. `View.scroll` builds an index of local paths only for a
focus-following, zero-offset viewport shorter than that stack. Routes,
bindings and item construction still cover every child. Neither a widget
name nor a private widget-to-renderer import is needed.

Given a requested height H and focused index i, initially project H children
beginning at `max(0, i + 1 - H)`. With focus elsewhere, start at zero.
Nested selection falls back to ordinary projection. This range is tentative:
an unbounded vertical stack assigns natural main-axis lengths independently,
but the width and the actual height of a slot's contents can still vary.

- At each concrete proposal, require the measured width to fill the finite
  offer. An omitted child cannot then increase the cross-axis extent.
  An intrinsic probe must account for all rows, even when a bounded
  `HStack` requests it. A width-only scan can avoid retaining all boxes.
- Check that the slice spans at least the effective viewport height.
  When predecessors were omitted, the last candidate must be the focused
  row and its actual bottom must reach that height. The ordinary reveal
  rule then hides every omitted predecessor and needs no successor.
  Fall back for a caret in this case, since it can reveal an earlier line.
- Keep the original child index in selection paths. A sliced box records
  its first child so all enclosing viewports translate the selection
  consistently. Paint and hit testing traverse the same measured slots.
- The complete projection is available on demand and cached only inside
  `solve`. Insufficient coverage and intrinsic probes may incur extra work.
  Arbitrary offsets, gaps, passive logs and custom stack policies retain
  normal traversal. No application state is retained between frames.

The [window tests](../tests/integration/test_windowing.py) compare against
a custom policy delegating to the same stack algorithm with full traversal.
Use `render.list`, `render.table`, `render.tree` and `input.hit` to measure
prepared views; use `build.list` separately for construction cost.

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
No row builder output is cached. A reused state may spend more time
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
replacements erase it first. The existing encoder closes attributes and
links at every run boundary. Both paths return to the same anchor.

For a valid frame each complete row needs at least its width in UTF-8
bytes, plus positioning. If a patch exceeds that lower bound, compare
its actual byte length with a complete row. This limits repeated SGR
and OSC 8 overhead. The planner does not attempt global minimization.
The [replay tests](../tests/integration/test_intervals.py) check encoded
cells, styles, destinations and cursor state against fresh draws.
The [terminal driver](../tests/integration/interval_app.py) exercises
overlapping wide glyphs and writes at the usable right margin in tmux.

### Glyph and cell sharing

`wrap` uses a fixed table of 95 immutable printable ASCII glyphs for
unlinked text with the default span style. For bounded ASCII lines the
prefix that fits plus one overflow character is sufficient: control
characters also occupy one cell after sanitization. Newlines are structural.
An exactly full row stays open until a new base character or a line break
arrives, allowing a combining mark in the next span to modify its last
entry. That modification replaces the glyph in the row.

Unicode input still goes through NFC and the same width and control policy.
A local dictionary reuses plain non-ASCII glyphs until it contains 128
distinct entries, then wrapping constructs them directly. Styles and links
outside the plain path stay on individual glyphs.

Each canvas shares unlinked single-character ASCII cells in its resolved
base style. Style lookup is reused within a line while the local style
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

- Use the scoped target path and exact finite-width proposal as an index.
  Require equal projected groups before reusing a box. Local styles, links,
  focus indicators, text and layout values participate in equality.
  Ancestor positions, inherited colors and clipping are applied again.
- `Pressable` wraps content in a shared unconstrained frame with no growth.
  This has the same placement as zero padding and a comparable value policy.
  The eligible subtree consists of plain text and built-in stacks, tracks,
  layers or frames. Reject nested targets, custom policies, adaptive callbacks,
  outlines and scroll projections before comparing. No user handler, route
  table or application model belongs in this cache.
- Collect only entries used by this draw. Limit each generation to 256
  path/proposal pairs and 65,536 units counting projected nodes, spans and
  characters in paths, text and destinations. This bounds inputs rather
  than predicting allocator bytes. Two generations may coexist while drawing.
  Dense changes still pay eligibility and comparison costs.
- `State.cells`, `State.lines` and pointer probes continue to work without
  a session cache. [Equivalence tests](../tests/integration/test_incremental.py)
  check warm and cleared sessions against those independent snapshots.
  The final cell comparison remains authoritative for terminal output.

### Advanced content and optional adapters

Keep formatting in `content/` and immutable runs in `style/`. The
architecture check limits content imports to public view and style names.
Parsers produce spans or compose passive views. Wrapping, clipping and
theme resolution run once through the ordinary render pipeline.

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
  Each encoded interval is self-contained for incremental repainting.

The [content tests](../tests/integration/test_content.py) cover URL validation,
clipping, wrapping, monochrome fallback and output boundaries. The
[log watcher](../examples/log_watch.py) combines a bounded model, a cancellable
stream and pure content views in both display modes.

### Component boundaries

A prototype based on `Text.bind` could handle a shortcut but had no focus
path. A button supplied a path while imposing its own bracketed label.
`Pressable` gives a passive subtree one activation target and lets its
builder render focus. Static typing rejects message-producing children.
The renderer records ownership after painting the contents, within the
same clip. This gives an entire table row one target, including gaps.

Use `widgets/forms.py` and `widgets/choice.py` for controlled values,
`widgets/lists.py` for shared row and viewport composition, and
`widgets/table.py` and `widgets/tree.py` for their own data contracts.
Keep modal surfaces in `widgets/dialogs.py`. The architecture test checks
imports from sibling packages against the public exports. The custom card
in [component tests](../tests/integration/test_components.py) exercises
focus, adaptive content, padding, scope, mapping and mouse activation
without renderer access. The [CSV viewer](../examples/csv_viewer.py)
exercises keyed rows, sorting and modal restoration in both terminal modes.

### Rendering boundaries

Start new decoration work in `widgets/decoration.py`. A control belongs in `view/controls.py`
only if it consumes input. Add a layout policy for a new allocation rule,
and add a rendering primitive only when existing elements cannot express its
geometry. Keep names and concrete color values in `style/`; platform escape
codes belong exclusively to the terminal layer. Style modifiers and theme
resolution must preserve the message type, focus path and glyph dimensions.

The [architecture checks](../tests/integration/test_architecture.py) verify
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
Do not parse rendered text to locate the cursor or focus. Map changes message
delivery without changing geometry. Scope changes paths without changing
messages. A layout modifier wraps a subtree without changing its control IDs.

### Input design and alternatives

The first prototype tried parent-first shortcut handling. With a parent
binding for `q`, a focused query field lost the character. A control-first
trial kept the text editable. Priority bindings provide an explicit override.
Keep the order covered by [routing tests](../tests/unit/view/test_routing.py).
`None` from a handler means unhandled, a `Reply` without a message consumes
an event locally, and `Reply(Emit(None))` delivers a real application message.

The design draws on these specific examples:

- [Elm Browser.Events](https://github.com/elm/browser/blob/master/src/Browser/Events.elm)
  decodes physical events into user-defined messages. Tubame keeps terminal
  escape parsing in the driver and message selection in the view.
- [SwiftUI FocusState](https://developer.apple.com/documentation/swiftui/focusstate)
  provides programmatic focus. Here a changed model request is reconciled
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
[Work tests](../tests/unit/test__work.py) exercise a 10,000-value producer,
key reuse and stale completions. [Driver tests](../tests/integration/test_subscriptions.py)
exercise virtual time, exhaustion, failure and cleanup. The
[system monitor](../examples/monitor.py) keeps measurements outside `view`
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
`app.py` measures at the usable width. Automatic rendering passes the
measured box to `_render/paint.py` so ordinary content does not require a
second layout pass. `State.size` and `State.cells` reproduce the current
frame without needing any terminal history. A fixed height still proposes
a fixed viewport, including space for flexible children.

Only `_terminal/screen.py` knows the previous reservation. For growth
from R to H, move down R − 1 rows from the anchor, emit H − R line feeds
with carriage returns and move up H − 1 rows. Only overflow scrolls.
The old cells move together, so unchanged rows stay valid for diffing.
On shrink, clear obsolete rows and retain capacity. Commit the new frame
and reservation only after the write succeeds. On exit, `keep=True`
advances by the final used rows; `keep=False` clears the whole reservation.
This requires neither cursor queries nor synchronized output.

The [growth driver](../tests/integration/growth_app.py) and
[tmux tests](../tests/integration/test_tmux.py) check bottom-of-screen
growth, clipped and fixed modes, rapid delivery, wide glyphs, resize,
final-frame growth and exceptional exits. The
[screen tests](../tests/unit/_terminal/test_screen.py) check exact relative
movement, row reuse, invalidation and retry after a failed write.

### One terminal owner

Use a dedicated session lifetime for saved attributes, input registration,
timers, the active screen, the previous frame and the task group. Acquire
resources only after validating streams. Register cleanup immediately at each
acquisition. Prevent new work on teardown. Keep attribute restoration outside
screen cleanup so a bad write cannot leave the shell in cbreak mode.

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

Use the deterministic [resize application](../tests/integration/resize_app.py)
and [emulator tests](../tests/integration/test_tmux.py) to compare the entire
visible pane, including empty rows and the shell prefix. Check absolute cursor
position, alternate-screen state, bottom-right background and teardown.
Exercise both settled steps and bursts without waiting between steps. Query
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

The [contribution checks](../CONTRIBUTING.md#development-checks), positive
and negative typing fixtures, and the acceptance matrix are required for
v0.8. An emulator test cannot establish physical terminal glyph widths.
Record the platform, terminal, Python version and limitations of manual checks.
Document any unsupported behavior in the release notes. Expand the public
contract only through an explicit change to the specification.
