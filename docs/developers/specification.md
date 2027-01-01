# Tubame v0.25 specification

**Status: v0.25 API stabilization draft.** Public interfaces may change before release.
A change to a public contract requires an explicit specification change.

## 1. Scope

Support Python 3.13 and later on macOS and Linux, using UTF-8, interactive,
xterm-compatible input and output on the same terminal. The runtime has no
third-party dependencies. A synchronous entry point and an asynchronous entry
point run the same application. A terminal-free API exercises the same state
transitions.

Tubame covers single-line and multiline editing, buttons, styled text, keyed lists, stacks,
responsive grids, overlays, live resize, custom layouts, vertical focus tracking, finite asynchronous commands, subscriptions and
inline and full-screen operation. Windows, inline mouse input, interactive rich text
editing, horizontal scrolling, lazy item enumeration,
persistence and a command-line launcher are outside v0.25.

## 2. Public surface

`tubame.core` defines the stable application, view, effect and input
contracts. `tubame.core.layout` and `tubame.core.style` expose geometry and
presentation values. An application can run using Core alone. Its behavior
must be independent of the presence of standard components.

`tubame.builtin` groups optional standard implementations under `layout`,
`widgets`, `content`, `selection`, `shortcuts` and `effects`. Each feature
uses the same public operations available to applications. It must be
possible to replace a standard component without registering its replacement
with the framework. `tubame.testing` provides the headless test driver.
`tubame` and `tubame.builtin` expose no aliases for feature exports.
The [export index](../users/api.md#supported-imports) lists the supported names.
Use the documented factories and methods; dataclass storage, generated
constructors of factory-owned values and private module locations are
implementation details.

Use the export index for each name's import path. Layout extension types are
available from `tubame.core.layout`. Signatures use `S` for the application model,
`M` and `N` for message types, `T` for an arbitrary result, `E` for a subtype
of `Exception`. `FocusPath` is exported by `tubame.core`.
`View`, `Command` and `Subscription` are covariant in the message they produce.

```text
type FocusPath = tuple[str, ...]
type Transition[S, M] = tuple[S, Command[M]] | Done[S]
type Step[S, M]       = tuple[State[S, M], Command[M]] | Done[S]

Done(model: S)
App(*, initial: S, view: (S) -> View[M], update: (S, M) -> Transition[S, M],
    theme: Theme | ((S) -> Theme) = Theme(), color_depth: ColorDepth | None = None,
    initial_focus: FocusPath | None = None,
    subscriptions: (S) -> Iterable[Subscription[M]] | None = None)
App.run(mode: Inline | FullScreen) -> S
async App.run_async(mode: Inline | FullScreen) -> S

App.start() -> State[S, M]
App.snapshot(model: S, *, focus: FocusPath | None = None) -> State[S, M]
App.key(state: State[S, M], key: str | KeyCode | Key, *, size: Size | None = None) -> Step[S, M]
App.paste(state: State[S, M], text: str, *, size: Size | None = None) -> Step[S, M]
App.mouse(state: State[S, M], event: Mouse, *, size: Size) -> Step[S, M]
App.send(state: State[S, M], msg: M, *, size: Size | None = None) -> Step[S, M]
State.model: S
State.focus: FocusPath | None
State.cursor: int | None
State.selection: tuple[int, int] | None
State.focus_paths() -> Iterator[FocusPath]
State.focused(*path: str) -> State[S, M]
State.hit_test(size: Size, x: int, y: int) -> FocusPath | None
State.size(mode: Inline | FullScreen, columns: int, rows: int) -> Size
State.lines(size: Size) -> tuple[str, ...]
State.cells(size: Size, *, fill: bool = False) -> Frame
```

`App` takes keyword arguments. `initial` is an immutable value. Each call to
`start` or `run_async` begins a fresh session. `run` owns its event loop;
calling it inside a running event loop raises `RuntimeError` before changing
the terminal. `run_async` uses the caller's loop. Only one session may own a
terminal at a time. A state belongs to the application that created it.

### Headless scenarios

Import `Pilot` from `tubame.testing`. It has no dependency on pytest.

```text
Pilot[S, M](app: App[S, M], *, columns=80, rows=24, mode=FullScreen(mouse=True))
state: State[S, M]
done: bool
size: Size
lines: tuple[str, ...]
jobs: tuple[tuple[FocusPath, str | None], ...]
subscriptions: tuple[Subscription[M], ...]
resize(columns: int, rows: int)
press(*keys: str | KeyCode | Key)
paste(text: str)
mouse(event: Mouse)
click(x: int, y: int)
send(message: M)
expect_focus(*path: str)
expect_text(text: str)
complete(message: M, *, key: str | None=None, path: FocusPath=())
async run_job(*, key: str | None=None, path: FocusPath=())
```

Methods return `None`. One mutable pilot starts at `app.start()` and
keeps immutable snapshots. Every transition receives the current measured
viewport. Resize validates terminal dimensions before replacing them.
Lines follow `State.lines`. Each string in `press` represents one decoded
character. Mouse events require `FullScreen(mouse=True)`; a click is one
primary press. Each event is delivered separately. On `Done`, snapshot
the final model with the previous focus preference, clear jobs and sources
and reject further input with `RuntimeError`. Inspection remains available.

Focus assertions compare the complete active path; no arguments expect
no focus. Text assertions search rows stripped of trailing whitespace
and joined by LF. Failures raise `AssertionError` with numbered visible
lines and interaction state. No terminal is opened.

Record finite jobs in command order. Named jobs replace the previous
owner at an exact address. Respect local and subtree cancellation.
Select the oldest waiting job at the given path and key (`None` means
anonymous). Missing jobs raise `AssertionError`. `complete` consumes the
job and sends the supplied parent message without executing the factory.
`run_job` awaits the real factory in the caller's task. Errors propagate
and consume the job. Replacement, cancellation or session completion
during the await discards its result without interrupting the caller.
Running jobs remain listed but cannot be selected twice.

Validate subscription addresses at startup and on continuing steps.
Keep the original source for an unchanged address and revision, in current
declaration order. Do not start sources or simulate elapsed time. `send`
injects a parent message independently of pending jobs and sources.

### API design in the v0.25 draft

This package is unpublished. Choose the clearest interface for each
operation. Replace superseded entry points directly; update consumers,
type fixtures and the [API guide](../users/api.md) in the same change.

- Use keyword arguments for `Inline`, `FullScreen`, `Style`, `ResolvedStyle`,
  `Symbols` and `Theme`. Pass key and mouse modifiers by name. The `size`
  argument is keyword-only on all four application transitions and required
  for pointer input.
- In `tubame.core.layout`, `Stack(axis, *, gap=0, alignment=Alignment.top_leading)`
  takes `"x"` or `"y"`. `Tracks(*, columns=None, min_width=20, gap=0,
  alignment=Alignment.top_leading)` and `Layers(*, alignment=Alignment.center,
  base_only=False)` share the defaults of `Grid` and `ZStack`. The `frame`,
  `expand` and `padding` factories return `Layout`. Each requires exactly
  one child when called. Invalid axes and child counts raise `ValueError`.
- `View.bind`, `App.key` and `Pilot.press` accept one decoded character,
  a `KeyCode` or a `Key` per key argument. Normalize characters and named
  keys through `Key` before dispatch or registration. A string of any
  other length raises `ValueError`; an unsupported key type raises
  `TypeError`. `View.bind` also accepts `MouseButton`. Exception messages
  are diagnostic text; callers should use exception types for control flow.

- `View.scope(name)` prefixes identity. `FocusGroup(name, content, modal=...)`
  owns directional navigation and optional modal capture. Both add one
  path segment. `ScrollView(content, height=...)` owns the viewport.
- `FocusPath` is a tuple of nonempty strings from the outermost scope to
  the target. `None` means no active target. State exposes the model,
  focus, insertion cursor and selection. For new snapshots pass `focus` by keyword.
- Construct views, commands and subscriptions through factories and obtain
  states from `App`. Applications use `App.key`, `App.mouse`, `App.paste` and `App.send`.
  Geometry projection, input routing, cached views and delivery envelopes
  belong to the implementation.
- `Command.visit` is the single operation enumerator for custom executors.
  Applications normally return commands to the runtime.

Single-line arguments reject every Python `str.splitlines()` boundary,
including a trailing separator, with `ValueError`. This covers button
labels, text field labels and single-line values, border and panel titles,
badges and individual spinner frames. Empty frames are also invalid.
Previously badges and titles rejected CR and LF only; spinner frames
rejected LF only. Use `Text` for multiline display or normalize incoming
labels before construction. Multiline editors continue to accept LF.

### State transitions

1. Build the initial view and apply the initial focus request or select the first control.
   The first frame appears before the runtime waits for input.
2. Take one input, subscription event or command result from a single FIFO queue. Unbound Tab changes
   focus without calling `update`. An unhandled key leaves the state unchanged
   and returns `none()`. An active delivery goes straight to `update`, regardless
   of the current focus.
3. Call `update` once for each delivered message. On `(model, command)`, commit
   the model, rebuild the view, reconcile focus and schedule the command once.
   For a scroll request without a focus change, the runtime may reuse the
   displayed view when the model object and input state are unchanged.
   Equal models do not suppress commands. Redrawing never repeats a command.
   Reentrant updates are forbidden.
4. On `Done(model)`, stop accepting work, draw the final model, request
   cancellation of pending jobs and sources, await cleanup, restore the terminal and
   return `model`. Queued results may be discarded. Applications that require
   a completed write must return `Done` only after its success message.

`app.snapshot(model, focus=path)` is supported for headless use.
It builds a fresh state for the supplied model without consulting
`initial_focus`, starting jobs or reconciling subscriptions. It resolves
the supplied path or chooses the first active control, with no stored
cursor or modal return path. Use the state from each step for continuing
interactions. A failed `focused` call includes the requested path in the
error; applications should catch `ValueError` independently of its wording.

`start`, `snapshot`, `key`, `mouse`, `send`, `size` and `lines` perform no I/O and start no jobs.
`send` can inject a completion message directly. `Step` returns `Done[S]` on
completion, exactly as `Transition` does. `State` is read-only; its construction,
cached view and event representation are private. Application callbacks must
be deterministic and free of side effects. This is a behavioral contract;
Python's type checker cannot enforce it.

## 3. Views and focus

```text
Text(value: str | Span | RichText, *parts: str | Span | RichText) -> View[Never]
Spacer(weight: int = 1) -> View[Never]
Button(id: str, label: str, *, on_press: M, variant=ButtonVariant.secondary) -> View[M]
TextField(id: str, value: str, *, on_change: (str) -> M, label: str = "") -> View[M]
HStack(*children: View[M], gap: int = 0, alignment=Alignment.top_leading) -> View[M]
VStack(*children: View[M], gap: int = 0, alignment=Alignment.top_leading) -> View[M]
Grid(*children: View[M], columns=None, min_width=20, gap=0, alignment=Alignment.top_leading) -> View[M]
ZStack(*children: View[M], alignment=Alignment.center) -> View[M]
Overlay(base: View[M], content: View[M], *, alignment=Alignment.center) -> View[M]
Group(layout: Layout, *children: View[M]) -> View[M]
ForEach(items: Iterable[T], *, key: (T) -> str, content: (T) -> View[M]) -> View[M]

View[M].is_passive: bool
View[M].map(lift: (M) -> N) -> View[N]
View[M].scope(name: str) -> View[M]
View[M].disabled(disabled: bool = True, *, style=Style(dim=True)) -> View[M]
View[M].padding(n: int = 1) -> View[M]
View[M].frame(*, width=None, height=None, min_width=0, max_width=None,
              min_height=0, max_height=None, alignment=Alignment.top_leading) -> View[M]
View[M].expand(*, horizontal=True, vertical=False, weight=1, alignment=Alignment.top_leading) -> View[M]
```

- Without a message type from arguments or context, `Group`, `HStack`,
  `VStack`, `ZStack`, `Grid` and `batch` default to `M = Never`.
- Controls are controlled by the model. A field emits the proposed new string
  and displays the value from the next view. The session stores the active cursor.
  A button emits its supplied value. `Text` and `Spacer` produce no messages.
- `map` transforms only emitted messages. Geometry and paths remain unchanged.
  Treat no event separately from an emitted value, including `None`. Identity
  and composition must hold for pure transformations.
- `scope` prefixes descendant paths with one segment. `ForEach` consumes its
  iterable once in order and scopes each child by `key(item)`. IDs, scope
  names and keys are nonempty strings. Duplicate sibling keys and duplicate
  final active control paths raise `ValueError` when building the view. Use durable
  item IDs; positions are unsuitable for reorderable lists.
- Focus order is depth-first declaration order, independent of physical
  placement. Tab cycles forward. Preserve the focused path across updates.
  If it disappears, choose the first control; if none remain, use `None`.
  Keep surviving focus unless a modal or an explicit request overrides it.
- In the default rendering, a focused control has a `› ` prefix, an inactive
  control has two spaces, a button has a padded label, and a field displays
  its label and value with a caret at the insertion position. Button labels and TextField values and labels are single-line;
  reject embedded line breaks. Plain `Text` accepts LF-separated lines.

### Input contract

See [Interaction](#8-interaction).

## 4. Commands

Import command primitives from `tubame.core` and the error-mapping helper
`attempt` from `tubame.builtin.effects`. It wraps a public `task`.

```text
none() -> Command[Never]
request_focus(first: str, *rest: str) -> Command[Never]
Command[M].focus: FocusPath | None
request_scroll(first: str, *rest: str, by: int | Literal["start", "end", "page_up", "page_down"]) -> Command[Never]
Command[M].scroll: tuple[FocusPath, int | Literal["start", "end", "page_up", "page_down"]] | None
cancel(key: str) -> Command[Never]
cancel_scope(name: str) -> Command[Never]
Command[M].scope(name: str) -> Command[M]
task(start: () -> Awaitable[M], *, key: str | None = None) -> Command[M]
attempt(start: () -> Awaitable[T], *, key: str | None = None, catch: type[E],
        success: (T) -> M, failure: (E) -> M) -> Command[M]
batch(*commands: Command[M]) -> Command[M]
Command[M].map(lift: (M) -> N) -> Command[N]
```

For custom executors, `Command.visit(submit)` calls `submit(path, key, factory)`
for each operation in order. With a factory, `None` as the key means an
anonymous job. Without a factory, cancel the named key or, if the key
is also `None`, the entire subtree at `path`.
The visitor receives lazy operations and does not await any job. Normal applications return commands to the runtime.

A command describes optional focus and scroll requests and zero or more finite jobs. Construction, `map` and `batch`
are lazy. Every scheduled job calls its factory once to obtain a fresh
awaitable. A successful job emits exactly one message. A repeated command
represents another execution. `none()` and `batch()` contain no jobs.

For unkeyed jobs, `batch` preserves duplicates, permits concurrency and makes no completion-order
promise. Deliver each result independently. To sequence work, start the next
command when processing the previous completion. Include a request generation
in the model and response when older completions must be ignored.

`attempt` catches the specified exception and subclasses only around factory
invocation and awaiting. Exceptions in `success`, `failure` or `map` propagate.
Never convert cancellation into a failure message. An unhandled job exception
aborts the session and cancels sibling jobs. Propagate the error after cleanup;
an `ExceptionGroup` is possible. Cancellation is cooperative and cannot undo
external writes. Task handles are private.

### One-shot focus requests

Set `App(initial_focus=("editor", "body"), ...)` for startup. To move
focus after an update, return `request_focus("body")` from the child and
scope the command at its parent. `request_focus` requires at least one
nonempty segment and raises `ValueError` for an empty segment. A request
is data; constructing it never moves focus or starts work.

`Command.focus` is the optional local path. Mapping keeps it, scoping
prepends one segment and `batch` keeps the last request, even if that
path later proves unavailable. `App.send` consumes the request against the
rebuilt view before scheduling jobs. It returns only the remaining work.
`Command.visit` enumerates asynchronous operations, never requests.
An equal model can repeat the same request after each Tab. An unrelated
completion cannot steal focus unless its update explicitly requests it.

Resolve a valid explicit request first. Otherwise restore the path saved
for a closing modal, retain surviving focus, or fall back to the first
active control (no control means `None`). Requests to disabled, missing or
hidden modal targets are ignored. `State.focused` remains strict.

### Child composition

```text
Scope[Local, Parent](name: str, lift: (Local) -> Parent)
scope(child: View[Local]) -> View[Parent]
scope(child: Command[Local]) -> Command[Parent]
scope(child: Subscription[Local]) -> Subscription[Parent]
scope.subscriptions(sources: Iterable[Subscription[Local]]) -> tuple[Subscription[Parent], ...]
scope.cancel_jobs() -> Command[Never]
```

A `Scope` is an immutable value with public `name` and `lift` fields.
Reject an empty name with `ValueError` at construction. Calling a scope
has exactly the semantics of `child.scope(name).map(lift)`. It adds one
path segment, preserves the input kind and defers conversion until message
delivery or job completion. It never starts work or stores a child model.
`outer(inner(child))` prefixes the outer name first and applies the inner
lift first. It does not create a navigation group.

`subscriptions` consumes the iterable once in order, applying the scope to
each source without changing its key or revision. `cancel_jobs()` returns
`cancel_scope(name)` in the parent context; it does not stop subscriptions.
The parent determines model lifetime, desired subscriptions, child removal
and how to handle `Done`. The separate `scope` and `map` methods remain
available for identity-only or message-only composition.

### Ownership and removal

The owner path is an ordered tuple of nonempty strings, initially `()`.
Each `scope(name)` prepends one segment, so `job.scope("b").scope("a")`
has path `("a", "b")`. A slash in a name is literal. Empty scope names
raise `ValueError`. Mapping preserves ownership. Scoping a batch prefixes
all its operations, including cancellations. View scope affects only input
identity. It never starts or disposes work.

Within a session, named job identity is `(path, key)`. An unkeyed job has
its own identity even when scoped. `cancel_scope(name)` cancels finite
jobs in that child and every descendant, including anonymous jobs and
pending deliveries. It leaves subscriptions alone. For example,
`cancel_scope("editor").scope("left")` targets `("left", "editor")`.
Cancellation affects preceding operations, so a following start at the same
address belongs to a fresh owner. It cannot undo an accepted delivery.

To remove a child, return its cancellation and omit its subscriptions
from the new model's desired sources. Hiding a view alone does neither.
If the model replaces a child at the same path in a single step, also
change the source revision to distinguish the new instance.

### Named commands

A nonempty `key` on `task` or `attempt` replaces the previous job with
that key in the same scope, including a completed job whose message is still queued.
`cancel(key)` invalidates that job without starting another. An unknown
key is a no-op. Empty keys raise `ValueError`. A batch processes these
operations left to right; a job superseded before its first turn may
never invoke its factory. Unkeyed jobs retain v0.5 semantics. Mapping a
command preserves cancellation operations and keys.

### Subscriptions

Import `Subscription` and `stream` from `tubame.core`, and `every` from
`tubame.builtin.effects`. The timer uses `stream` with its own revision.

```text
stream(key: str, start: () -> AsyncIterator[M], *, revision=None) -> Subscription[M]
every(key: str, seconds: float, message: M, *, revision=None, sleep=asyncio.sleep) -> Subscription[M]
Subscription[M].scope(name: str) -> Subscription[M]
Subscription[M].path: tuple[str, ...]
Subscription[M].map(lift: (M) -> N) -> Subscription[N]
async Subscription[M].run(send: (M) -> Awaitable[None]) -> None
```

`App(subscriptions=...)` accepts a pure function from the current model to
a finite iterable of source descriptions. Omit it or return `()` for no
sources. Keys must be nonempty and `(path, key)` unique within this iterable.
Duplicate keys raise `ValueError` before applying changes. Command and
subscription keys occupy separate namespaces in each session.

- After drawing the first frame and after each continuing input or
  completion step, reconcile the desired sources. A resize alone does
  not restart work. Headless transitions never start or stop work.
- Keep the original factory, message and mappers while path, key, source kind,
  revision and (for timers) interval compare equal. Use an immutable
  revision such as `(path, filter)` for captured settings that can change.
  Function identity is ignored. Removing a key stops the source; changing
  its identity replaces it. A finite stream stays exhausted while retained.
- `stream` starts a fresh iterator and calls `aclose` when provided, including
  on cancellation. `every` waits a finite positive number of seconds before
  the first message and after each accepted delivery. Invalid intervals raise
  `ValueError`. There is no wall-clock alignment or replay of missed ticks.
  Supply an asynchronous `sleep(seconds)` to test with virtual time.
- Each source waits for the driver to accept its current value before
  requesting the next one. This limits outstanding deliveries per source
  to one. The shared FIFO has no global size limit. Commands and input
  remain independent. No ordering across simultaneous producers is assumed.
- Invalidation immediately suppresses pending messages, even if a key is
  reused or a coroutine catches cancellation and returns a value. Cleanup
  is cooperative and can overlap replacement work. Cancellation cannot
  interrupt a running thread or undo external effects.
- Convert expected source errors into messages inside the iterator. Uncaught
  factory, iteration, mapping and cleanup errors abort the session under the
  same task-group rules as command errors. `Done`, driver cancellation and
  failure all wait for task cleanup before releasing the terminal.
  A second shutdown request must not interrupt cleanup after cancellation.
  Once Tubame starts `aclose`, the session waits for it in the producer
  task, even on natural exhaustion. Cleanup must eventually return or raise.
- `Subscription.run` explicitly executes one description with caller-owned
  lifetime and a delivery callback. It does not perform session reconciliation.

## 5. Layout and text

```text
Proposal(width: int | None = None, height: int | None = None)
Size(width: int, height: int)
Child.measure(proposal: Proposal) -> Size
Child.weight: int
Slot(x: int, y: int, proposal: Proposal)
Plan(size: Size, slots: tuple[Slot, ...], layered: bool = False)
Layout.__call__(proposal: Proposal, children: tuple[Child, ...], /) -> Plan
```

A layout is a callable satisfying a structural protocol. Use integer terminal
cells with a top-left origin. Width increases rightward, height downward.
`None` requests natural size; zero offers no space on that axis. A finite
proposal is a hard upper bound. Reject negative dimensions, gaps and padding,
and nonpositive spacer weights with `ValueError`. Positions may be negative.

A plan contains one slot per child in declaration order. Its size must fit
the proposal. Reject a mismatched slot count or an oversized plan with
`ValueError`. Each child receives its slot's final proposal. Clip to all
ancestor bounds. Overlapping glyphs require a layered plan. Measurement
can occur multiple times with different proposals; caching must not alter
results or retain views across sessions. Overlapping viewport probes
may share pure row projections within a draw. A change in width still
requires measurement under the new proposal. Live rendering may reuse eligible
row and built-in group measurements across draws. Full-screen sessions
may also reuse pure row projections and fully visible painted cells.
Clearing these optimizations must preserve
the viewport size, resolved cells and input behavior. Application code
does not supply invalidation keys or retain renderer state.

### Built-in layout rules

- Stacks measure natural lengths on the main axis under the cross-axis limit.
  Reduce gaps as needed to leave at least one cell for each nonempty child
  when possible. With a deficit, satisfy shorter requests first, divide the
  remaining cells evenly among unsatisfied children and break ties by source
  order. With surplus, allocate to direct spacers and expanding children by weight. Use largest
  fractional remainders first, breaking ties by source order.
- Measure again at the assigned main-axis length. The cross-axis length is
  the largest resulting child length. Default to top or leading alignment. Empty
  stacks occupy zero cells. A spacer's natural length is zero.
- `padding(n)` subtracts `2*n` from each finite bound, floored at zero, then
  adds the inset back within the parent bounds. `frame` fixes specified axes
  up to the parent limit, leaving unspecified axes natural. The last modifier
  forms the outermost wrapper. Clip from the right and bottom.
- Compute the root's natural height at the available width. When it fits,
  offer the actual viewport size so spacers can expand. On overflow, use the
  natural layout and the focused leaf's measured rectangle. Scroll down only
  far enough from the top to show its bottom, keeping its top visible if the
  leaf is taller than the viewport. Clamp to the content. With no focus, start
  at the top. Scroll views also consider remembered paths (see below). Custom layouts and
  explicit frames are responsible for leaving controls reachable.

### Alignment, flexible sizes and composition

`Alignment` has nine positions: `top_leading`, `top`, `top_trailing`,
`leading`, `center`, `trailing`, `bottom_leading`, `bottom` and
`bottom_trailing`. Center offsets round down. Stacks use the cross-axis
component only; `HStack` aligns vertically and `VStack` horizontally.
Alignment uses the measured container size. To fill unused space, apply
`expand` or specify a larger frame.

- `frame` applies the maximum before measuring and the minimum afterward.
  The parent limit always wins. Reject negative, inverted or contradictory
  fixed and ranged dimensions. Text wraps at the offered width.
- `expand` uses the natural extent on unbounded axes. On bounded axes it
  fills the offer. At least one axis must be enabled and weight must be
  positive. Apply expansion outside other layout wrappers to participate
  directly in stack allocation. `Child.grow_x` and `grow_y` describe the
  per-axis weights; `Child.weight` remains the spacer weight. A finite
  horizontal stack may skip a growing child's natural-width probe when
  the other children and gaps already determine its allocation. Layout
  policies must not rely on the order or number of measurement calls.
- `Grid` places children in source order. Automatic tracks fit as many
  columns as possible at `min_width`, with at least one for a nonempty grid.
  A fixed column count overrides that threshold. Both counts are capped by
  the number of children. Width is split equally after gaps, with leftover
  cells assigned from the left. Each row measures its tallest child at the
  assigned widths. Unbounded width uses the widest natural child or
  `min_width`, whichever is larger, for each track. Counts and minimum
  widths must be positive. The same nonnegative gap separates rows and
  columns. Gaps shrink under pressure.
- `ZStack` takes the maximum child width and height. `Overlay` takes the
  base size and proposes it to the foreground. Layers paint back to front;
  focus order remains declaration order, including obscured controls outside modal groups.
  Unpainted padding and vacant cells are transparent. Literal spaces and
  explicitly applied backgrounds cover lower cells. Covering either half of
  a wide glyph erases both halves before painting the new cell. Custom
  layouts opt into these semantics with `Plan(..., layered=True)`.

### Cell contract

Segment Unicode 16 extended grapheme clusters before wrapping. Keep the
style and link of the cluster's first span and normalize display text to
NFC. Single control characters, Zl and Zp display as `?` after structural
newlines are handled. Keep joiners within clusters. Drop unattached leading
combining marks. Use two cells for an East Asian W/F base, emoji presentation
selector, keycap or paired regional indicators. Otherwise use one cell.
Segmentation is deterministic; terminal width, fonts and the host Python
Unicode database can still affect display. The official boundary tests
validate segmentation, not terminal widths.

Wrap at glyph boundaries. In a one-cell-wide text area replace a two-cell
glyph with `?`; at a clipping edge leave an incomplete glyph blank. Never
emit half a wide glyph. No user text may become an escape sequence.
`State.lines(size)` returns the visible rows padded to the rendered box width,
including significant trailing spaces. It need not fill the viewport. The
terminal driver must clear any stale cells or rows left by shorter content.

## 6. Terminal sessions

```text
FullScreen(*, mouse: bool = False)
Inline(*, height: int | None = None, max_height: int | None = None, keep: bool = True)
```

Validate TTY input and output before changing modes. A noninteractive stream
raises `RuntimeError`. Both modes require at least one row. `FullScreen`
uses all physical columns, including the last one. It positions each row
absolutely and cancels pending wrap with a carriage return. A one-column
screen is valid. `Inline` requires at least two columns and reserves the last
one, so its usable width is `columns - 1`. Invalid startup sizes raise
`ValueError`.

**Change from v0.3.0:** full-screen layout now receives one additional column.
The live frame always covers the alternate screen. Empty cells outside the
measured content use the root background, falling back to the theme.
`state.cells(size, fill=True)` reproduces this full canvas for tests.
`state.cells(size)` and `state.lines(size)` retain content-sized snapshots.

The runtime observes `SIGWINCH` when it can own the default handler and checks
dimensions every 100 ms as a fallback. It rechecks the terminal before a
write. Resize notifications invalidate the frame even if a burst ends at
the initial dimensions. Resizing preserves the model, focus and pending
commands without calling `update`. Temporarily unusable dimensions suspend
drawing.

The alternate screen redraws immediately. Inline sessions remove the active
frame on resize and wait for 300 ms without another notification before
repainting. This keeps intermediate frames out of a continuing reflow.
Input, subscriptions and commands still run during this interval. Completion draws the
final model before applying `keep`. Primary-screen reflow can move old
lines into scrollback before the application receives a notification.
Tubame never erases shell history. Use `FullScreen` when intermediate
output must stay out of scrollback.

| Mode | Reservation | Normal completion |
| --- | --- | --- |
| `FullScreen()` | Alternate screen, all cells | Restore the previous screen and cursor |
| `Inline()` | Current natural height, at least one row | Leave the last frame; continue below the used rows |
| `Inline(height=n)` | Exactly `n` rows up to terminal height | Same `keep` behavior |
| `Inline(max_height=n)` | Cap the current natural height at `n` | Same `keep` behavior |
| Any inline mode with `keep=False` | As above | Clear reserved rows and resume at the reservation origin |

Explicit heights must be positive and mutually exclusive. Cap every reservation
at the available terminal height. Inline starts at column one of a fresh line
with permission to overwrite the area below. Never clear preceding output.
Reserving space near the bottom may scroll history; clearing does not reverse
that scroll. The caller, jobs and sources must not write to the active
terminal during a session.

**Change from v0.6.0:** automatic inline layout used to keep the initial
height until the terminal resized. It now follows the current model,
including updates from commands and subscriptions and the final `Done`
frame. `State.size` reports the current layout size. To prevent growth,
use `Inline(height=n)`. `max_height` limits growth without preallocating
the maximum. No extra loading rows are required.

The physical reservation grows only when the frame exceeds its previous
maximum. On shrink, erase stale rows and reuse that space on subsequent
growth. Do not stretch shorter content to fill the previous maximum.
Recompute the reservation after a physical resize. The terminal may scroll
preceding lines into history when new content reaches its bottom margin.

Within one process, reserve the terminal by TTY name before capturing
attributes. Concurrent attempts on the same name raise `RuntimeError`.
Independent terminals can run concurrently. Release the reservation on
setup failure and after the restoration attempt.

Write the first frame in full, then only changed rows. Emit nothing for an
unchanged frame. Commit the previous frame only after successful output.
On EOF, interrupt, cancellation or failure, stop input, cancel and await
outstanding tasks, remove readers and timers, and restore display modes and
terminal attributes. Apply `keep` to the last available inline frame. Restore
attributes in an outer `finally` even if screen restoration fails. Discard
unread input on restoration (`TCSAFLUSH`). Propagate interruptions and failures
after cleanup. EOF is an `EOFError`, not a successful selection.

## 7. Styles, snapshots and output

The v0.2 API adds typed styling to the v0.1 model. Existing `Text("...")`,
`App(initial=..., view=..., update=...)` and `State.lines(size)` calls continue
to work. The former private renderer and terminal modules are now packages;
import primitives from `tubame.core`. Color values, themes, styles, spans
and cell types are also available from `tubame.core.style`.

### Public primitives and standard components

Implement standard widgets and content with the same exported operations
available to application code. A component may compose other components.
Keep input dispatch, rendering and session state behind public primitives.
Before extending a primitive, demonstrate the missing behavior with a
custom component and test both implementations through `App`.

Applications own selection, navigation policy, shortcut choices, visibility
and placement. Decorators may change presentation on focus without moving
content or creating input targets. Keep help, status and preview layouts
composable; examples may choose their own arrangements.

### Appearance and interaction

`Theme()` respects the terminal's base colors. `Theme.dark()` and
`Theme.light()` return immutable, explicit palettes. `App.theme` accepts
a theme or a pure function from the model to a theme. Resolve it once
when building each new view snapshot. Changing only the palette must
preserve interaction, measurement and hit targets. An existing snapshot
keeps its palette. No terminal queries or global theme state are required.

`ButtonVariant.secondary` is the default action. It uses bold text on
`Palette.surface`, with `Palette.secondary` text for explicit backgrounds
and ANSI bright white for the terminal-default background. Focus uses
reversed primary text. `primary` and `danger` use filled emphasis with
the primary and error roles; `ghost` uses a plain label.

Buttons reserve a marker, one cell on either side of the label and
`control_gap` trailing spaces. This gives two cells on each side at the
default spacing. In monochrome, square brackets replace the inner spaces
for all variants except `ghost`. Label positions and hit targets stay fixed.


The leading `›` identifies focus; a disabled button shows `-`. A danger
action must still have a descriptive label. Color alone cannot communicate
its consequences. Selected tabs retain their trailing selection mark when focus moves away.

`Theme.symbols` defaults to `Symbols()`. The controls below accept a
local `symbols` override for their value marks. The shared focus marker
remains consistent across the application. `Theme.control_gap` is the
nonnegative number of spaces after the one-cell focus column
(trailing spaces on buttons). Its default
is 1. `theme.marker(focused)` returns the prefix for a custom row. The
default `›` and the unfocused blank occupy the same space. `Tree` uses
the same gap for indentation. Labels retain a separator in compact mode.

`Symbols` accepts printable `checked`, `unchecked`, `selected`, `unselected`,
`enabled`, `disabled`, `expanded`, `collapsed`, `previous` and `following`
strings. The `focus`, `rule`, `fill`, `track` and `marked` glyphs must each be one
printable narrow character. `panel` selects a `Border` for panels and
dialogs without an explicit border. `Symbols.ascii()` supplies ASCII for
these marks. Text, Markdown, charts, spinners and explicit borders can
still contain Unicode. Prefer pairs of equal display width. Geometry
is measured from the actual marks; a symbol or spacing change can reflow
content. Terminal color depth does not select a symbol set.

`Themed(content: (Theme) -> View[Never]) -> View[Never]` defers passive
content until projection. The callback is pure and may run repeatedly or
not at all. As with `Pressable`, a non-passive result raises `ValueError`
when projected. Compose interactive controls around the builder so input
routes are available independently of measurement.

Headings use bold text, with an underlined primary title and secondary
level-two headings. Quotes have a secondary rule. Checked task markers use
the success role. The default block fill uses eighth-cell resolution; other fills round to whole cells; track and fill
together occupy exactly the requested width. `Alert` uses primary emphasis
for confirmation and focuses cancellation first.

### Color, inheritance and themes

```text
Color.default | Color.indexed(index) | Color.rgb(red, green, blue) | Color.hex("#RRGGBB")
Paint = Color | Palette
Style(*, foreground=None, background=None, bold=None, dim=None, italic=None,
      underline=None, reverse=None)
Style.merge(other: Style) -> Style
Style.resolve(theme: Theme) -> ResolvedStyle
Span(text: str, style: Style = Style(), link: str | None = None)
Text(value: str | Span | RichText, *parts: str | Span | RichText) -> View[Never]
```

Color channels and indices must be integers in 0..255. Invalid channels and
malformed hex values raise `ValueError`. The sixteen ANSI names are `black`,
`red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white` and each name
prefixed by `bright_`. `Color.default` explicitly requests the terminal default.

`Theme` maps the `Palette` roles `foreground`, `background`, `surface`,
`primary`, `secondary`, `muted`, `success`, `warning`, `error`, `selection` and `on_selection` to concrete
`Color` values. Pass a theme to `App(theme=...)`. The default theme leaves
base text and background at their terminal defaults. No global theme is read.
`App.color_depth` selects the output encoding. `MONO` also selects the
monochrome button labels described above. Headless snapshots use the
explicit setting and never probe the environment. Live sessions resolve
terminal capabilities before the first measurement.

- `View.style(style=Style(), *, focused=None)` merges the optional focused
  style over the base style when an active path belongs to this subtree.
  A remembered scroll target cannot activate it. A custom `disabled(style=...)`
  replaces the default dim style.
- `View.style(style)`, `.foreground(paint)`, `.background(paint)` and the
  Boolean modifiers `.bold()`, `.dim()`, `.italic()`, `.underline()` and
  `.reverse()` preserve the message type and focus paths. Boolean modifiers
  take an optional `enabled` flag, true by default.
- Merge order is parent, node, span. At each level, later explicit values
  win. `None` inherits; `False` disables an attribute. `Style()` is the identity
  of associative `merge`. A modifier on a wrapper sets defaults for descendants.
- The background covers the modified box including its empty cells.
  `Text("x").padding().background(color)` fills the padding, whereas
  `Text("x").background(color).padding()` leaves it outside the fill.
- Adjacent strings and spans share a wrapping cursor. Combining marks attach
  to the base glyph and keep its style. Text is literal. Neither markup nor
  user-provided terminal escapes are interpreted.

### Decorations

| API | Behavior |
| --- | --- |
| `view.border(border: Border | None = Border.light, *, title="", style=Style(), focused=None)` | One-cell outline with an optional single-line title, bold unless `style.bold` is `False`. Both border and Panel merge `focused` over `style` only for active descendant focus. Only edges and title change. `None` uses the theme's panel border. |
| `Panel(content, *, title="", border=None, style=..., focused=None, padding=0)` | Outline with optional inner padding; the default edge uses `Palette.muted`. Preserves `View[M]`. |
| `Badge(label, *, color=Palette.primary)` | Single-line reversed bold label with one space on each side. |
| `Rule(*, color=Palette.muted)` | Horizontal separator with a configurable color. |
| `ProgressBar(value, *, color=Palette.primary, track=Palette.muted)` | One row. The fraction must be in [0, 1] or construction raises `ValueError`. |

Borders are `ascii`, `light`, `rounded`, `heavy` or `double`. A border proposes an
inset area, reserves enough natural width for its title and clips the title
before the right corner. A title does not wrap. A rule or progress bar fills
the available width. Its natural width when unconstrained is one or twelve
cells respectively. Use `frame(width=...)` to reserve a specific length.
Badges, rules and bars are passive `View[Never]` values.

### Styled snapshots and terminal output

`State.cells(size)` returns a `Frame` (a tuple of immutable `Row` tuples).
Each `Cell` carries `text`, `style: ResolvedStyle`, `width` and optional `link`. A two-cell
glyph has one leading cell of width 2 followed by a cell of width 0 with
empty text and the same style and destination. Ordinary cells have width 1. Joining the text
of a row produces the corresponding `State.lines` entry. Neither API includes
ANSI sequences. Color reduction happens after the headless snapshot.

Row comparisons include resolved styles and continuation cells. A style-only
change invalidates its row. Equal frames emit no row data. Previously the
driver rewrote every changed row in full. It may now replace horizontal
intervals within a row of unchanged width. Updates must preserve whole
glyphs in both frames, clear stale content and leave the cursor at the
same anchor as a complete draw. The exact output bytes may vary. The
encoder groups adjacent cells with equivalent rendition. Within a row,
cursor movement between changed intervals can preserve the active style.
Close hyperlinks before each jump and reset active attributes at row end.
Cursor positioning and terminal mode changes remain necessary in monochrome mode.

The following rules select a session's color depth in precedence order:

1. Nonempty `NO_COLOR` or `TERM=dumb` selects `ColorDepth.MONO` (no SGR).
2. An explicit `App(color_depth=...)` selects `MONO`, `ANSI16`, `ANSI256`
   or `TRUECOLOR`.
3. `COLORTERM=truecolor`, `COLORTERM=24bit` or a `TERM` ending in `-direct`
   selects truecolor. A `TERM` containing `256color` selects 256 colors.
4. Otherwise use ANSI 16. RGB reduction uses squared sRGB channel distance
   to an approximate ANSI palette or the xterm cube and grayscale ramp.
   Actual terminal palettes may differ.

## 8. Interaction

`App.key(state, key)` accepts one character, a `KeyCode` or a `Key`. `Key`
contains one printable character or `KeyCode` plus `ctrl`, `alt` and `shift`
flags. CR/LF, BS/DEL, Tab and Escape normalize to named keys. Printable case
is preserved. Terminals cannot distinguish all control combinations.
Ctrl+C remains an interrupt. Ignore unknown CSI/SS3 sequences. Resolve a standalone Escape on timeout.

`view.bind(key, message, priority=False)` applies to the focused subtree.
Priority bindings run from outside in, then the control, then ordinary
bindings from inside out, then navigation. The first handler wins, including
messages whose value is `None`. Bindings map and scope with their views.
Tab and Shift+Tab wrap in declaration order. Arrow keys move to the
previous/next item within a focus group unless consumed. `FocusGroup`
can restrict interaction to a modal subtree. `State.focused(*path)` selects
an existing control. See [one-shot requests](#one-shot-focus-requests).

Field text stays in the model. The active insertion position belongs to the
immutable session; moving focus resets it to the end. Use Left/Right,
Home/End, Backspace and Delete to edit by grapheme cluster. A field may
bind Enter to a submit message.

`ScrollView(content, height=..., offset=0, follow_focus=True)` clips its
child vertically after measuring at the proposed width. Offsets are
nonnegative rows, clamped to the content, or `None` to follow the bottom. Reveal focused descendants from
the inside out. Hit testing uses painted cells after clipping and composition.
Mouse coordinates are zero-based relative to the viewport. Live mouse
reporting is opt-in on the alternate screen. Inline sessions lack a reliable
absolute origin; terminal cursor queries remain deferred.

### Keyboard and pointer details

```text
Key(value: str | KeyCode, *, ctrl=False, alt=False, shift=False)
Mouse(x: int, y: int, button=MouseButton.LEFT, *, ctrl=False, alt=False, shift=False, drag=False, release=False)
Paste(text: str)
Input = Key | Mouse | Paste
View[M].bind(key: str | KeyCode | Key | MouseButton, message: N, *, priority=False) -> View[M | N]
FocusGroup(name: str, content: View[M], *, modal=False) -> View[M]
LazyVStack(count: int, *, content: (int) -> View[Never]) -> View[Never]
ScrollView(content: View[M], *, height: int, offset: int | None = 0, follow_focus=True) -> View[M]
```

Named keys are `ENTER`, `TAB`, `ESCAPE`, `BACKSPACE`, `DELETE`, `LEFT`,
`RIGHT`, `UP`, `DOWN`, `HOME`, `END`, `PAGE_UP` and `PAGE_DOWN`.
Use `Key("a", ctrl=True)` for Ctrl+A. The decoder recognizes common CSI
and SS3 cursor sequences, CSI modifier parameters and Shift+Tab. Alt uses
an Escape prefix; an isolated Escape resolves after 50 ms. A second Escape
emits the pending Escape immediately and starts a new prefix. Ctrl+S and
Ctrl+Q reach bindings instead of pausing and resuming terminal output.
Ordinary shifted letters arrive as uppercase characters. Control bytes shared with Tab,
Backspace or Enter use their named meanings. Unbound plain Page Up and Page Down pan the focused viewport or the sole viewport when no control has focus.

**Change from v0.3.1:** arrow sequences formerly discarded by the terminal
can now edit text or move focus. Left/Up and Right/Down traverse declaration
order within the nearest group and stop at its edges. Tab crosses non-modal
groups. A group prefixes paths with its name. The last modal sibling owns
input and excludes its siblings' bindings. Modal groups form a stack in
declaration order, including nested groups. Each full modal path must be
unique. Duplicate control paths raise `ValueError` even across inactive
modal layers and nested stacks. Opening a modal records the
previous focus. Closing or replacing layers restores the target for the
surviving common prefix; newly opened layers start at their first control
unless explicitly targeted. An empty modal captures input with no active
control. Return paths that no longer exist fall back to the first active
control. A change of layer resets the cursor.

`view.disabled()` dims a subtree and suppresses its controls, bindings
and pointer actions. Disabled controls do not participate in navigation.
Painted cells still block controls below. Modal capture remains in force.
Bindings added outside the modifier retain their normal semantics.
`disabled(False)` leaves the input view unchanged. Use a visible label
or mark for monochrome terminals. An explicit
`state.focused(*path)` with an unknown path raises `ValueError`.
A `None` cursor means the end of the field. Cursor and selection offsets
index the original Python string. The model keeps its original spelling.
Move and delete by Unicode 16 extended grapheme clusters. Clamp edited
offsets to surviving boundaries after the application accepts, transforms
or rejects a proposed value. Ctrl+Left and Ctrl+Right move between the
starts of whitespace-delimited runs.

Shift extends movement with arrows, Home and End. Ctrl+A selects all.
`state.selection` is the ascending, half-open pair of source offsets, or
`None` for an empty selection. The anchor stays in the session. Plain
Left/Right collapse a selection to the corresponding edge. Typing, Delete,
Backspace and paste replace the range in one update. Changing focus clears
the selection. Segment the value independently of the label and marker.
In color, reverse the whole grapheme after the insertion point, preserving
its width, wrapping and pointer offsets. A selected LF adds selection styling
to the caret. At a line end, before a zero-width cluster or in monochrome,
insert `_` instead, or `=` if the selection includes LF.
A primary drag extends a press within the same editor.
Shift+click extends from the caret or existing anchor. There is no system
clipboard integration or automatic scrolling outside the editor.

A bracketed paste produces one `Paste(text)` input for the active editor.
The decoder buffers at most 65,536 payload code points plus framing and
one overflow sentinel; discard oversized payloads through the closing
delimiter. `app.paste(state, text, size=...)` bypasses terminal framing.
Normalize CRLF, CR and Unicode line separators to LF (spaces for a single
line), expand tabs to four spaces and discard nonprintable characters
except joiners. Ignore empty sanitized payloads. Pasted characters never
dispatch shortcuts. In terminals without paste framing ordinary keystrokes
cannot be distinguished from pasted input.

Scroll heights must be positive and numeric offsets nonnegative. `offset` is a
model-supplied row, with automatic focus visibility taking precedence
unless `follow_focus=False`. The root and inner viewports account for
the insertion point when the field wraps.

Default scroll views (`offset=0, follow_focus=True`) retain the previous
control's path and vertical position. For unchanged layout, keep the
current window whenever it contains the entire target. Otherwise scroll
only far enough to show the nearest missing edge. Align an oversized
control to the top; editors instead reveal the insertion line. Apply this
inside out. Recompute positions after wrapping and reordering, then clamp
to the available content.

On Tab or modal entry, remember the inactive target and optional editor
position for geometry only. A click that opens a modal preserves the
pre-click window. Closing returns focus to the clicked row in place if
it still fits. Inactive targets never receive input or redirect the root.
Use `app.key(state, key, size=size)` in tests to match live layout.
Without dimensions, transitions estimate positions from logical control
order and declared height, so wrapped and custom layouts can differ.

Use a stable, distinct `.scope(name)` on each independent scroll pane
if rows may move between panes. History follows the full control path
and nesting depth. Without separate scopes, a moved path can carry its
position into the destination. Removing the scoped anchor resets that
pane to its configured offset.

Drop an anchor when its path disappears from the viewport. A fresh
snapshot has no such history. With no target, use the configured offset.
Nonzero offsets, bottom following and `follow_focus=False` do not record
anchors. The root continues to follow active focus only.

### Manual scrolling

A wheel step moves three **terminal lines** in the innermost scroll
viewport under the pointer. A visible blank cell inside that viewport
counts; an opaque overlay and a modal sibling block input behind them.
Only panes inside the active modal subtree accept wheel, page and scroll
requests, even if a sibling shares the modal's path prefix.
At an edge, try the enclosing scroll viewport. A partial step consumes
the event. With no eligible viewport, do nothing. The terminal-owned
scrollback and root focus clip are outside this chain.

During live input, identical unbound wheel events already waiting in
the queue can share a draw. Each step still counts, including its effect
on the scroll origin after a later resize. A change of position,
direction or event kind ends the run. Explicit bindings receive individual
events. No timer delays the first step.

Wheel and page movements keep focus, selection, insertion point and model.
A focused control may remain off-screen. A deliberate focus or cursor
move resumes visibility tracking for its enclosing `follow_focus=True`
panes. A click uses the displayed bounds; a fully visible row stays put.
Nested panes and siblings keep separate manual origins. Use distinct
stable scopes around independent viewports. Unscoped panes use their
structural positions. Removing a pane, changing its scope or supplying a
different `offset` discards its manual origin. A bottom follower pauses
on upward scroll and resumes when scrolled back to the bottom.

`request_scroll("preview", by=3)` moves a `ScrollView(...).scope("preview")`
down three terminal lines. Negative values move up. `"page_up"` and
`"page_down"` use the measured pane height. `"start"` and `"end"` pin the
corresponding edge. Return to ordinary tracking by moving focus or the
caret in a following pane, or change the configured offset. Nonempty
path segments, mapping, scoping and last-request-wins batching follow
`request_focus`. The two requests are independent; apply scrolling after
focus reconciliation. A missing, ambiguous or modal-blocked destination
is ignored. The session consumes requests before scheduling work. Pass
`size` to headless `App.send` and `App.key` to reproduce wrapping and
clipping; without it a relative request uses natural geometry.

`LazyVStack(count, content=...)` is a gapless vertical stack of passive
rows indexed from zero. Count is nonnegative. Each builder returns a
passive view without nested scrolling. A direct `ScrollView` can defer
construction until the final width and height are known. Positions use
the row ordinal and a line displacement. Use keyed `PressableRows` for
interactive items. Builders must be pure and tolerate repeated or skipped
calls. Use full-width rows to let the layout prove the visible width.
An intrinsic probe, insufficient height or uncertain width can require
the entire stack.

`FullScreen(mouse=True)` enables xterm button tracking with SGR coordinates
and disables it on exit. `MouseButton` supports `LEFT`, `MIDDLE`, `RIGHT`,
`WHEEL_UP` and `WHEEL_DOWN`. A press focuses the hit control. Primary presses
activate buttons. In a text editor they place the cursor before the hit
glyph. Either cell of a wide glyph selects the same boundary. Clicking the
label selects the beginning; clicking the marker preserves its position.
Explicit wheel bindings on the hovered control take precedence over manual scrolling.
`State.hit_test(size, x, y)` returns the active path or `None`. Negative
`Mouse` coordinates raise `ValueError`. Full-screen mouse mode reports presses, wheel steps,
primary drags and primary releases. Ignore hover. A release ends the drag
without activation or changing the selection. A fresh primary press clears
any prior drag even on blank space. A model update preserves a drag only
with the same modal stack, focus path, editor mode and value. A release
cannot also be a drag or use a non-primary button. Headless pointer events
use the same coordinates independently of terminal mode.

## 9. Components

The factories below span Core and Builtin. Each returns a `View[M]`
unless specified otherwise. Components read immutable values from the
application. An activation proposes a message; only the next model decides
what changed. Message callbacks run on delivery. Presentation callbacks
may run repeatedly during projection and measurement and must be pure.

### Custom controls

```text
Pressable(id, content: View[Never] | (ControlState) -> View[Never], *, on_press: M, hit_area="rectangle")
PressableRows(items: Iterable[T], *, key: (T) -> str, content: (T, ControlState) -> View[Never],
              on_press: (T) -> M, bindings: ((T) -> Mapping[Key, M]) | None = None)
FlexibleText(content: (int) -> tuple[Span, ...], *, natural_width: int) -> View[Never]
EditableText(id, value: str, *, on_change: (str) -> M, label: str | ((ControlState) -> str)="", multiline=False)
```

`View.is_passive` is true when a view declares no controls, bindings or
modal capture. Reading it never runs builders. `View[Never]` is the static
message constraint, but even a modal containing only text captures input.
`Pressable`, `PressableRows` (including list and table rows), and Markdown
parser and fence callbacks require passive content. Raise `ValueError`
for an interactive view when supplied directly or when the builder returns
it. Do not construct hidden rows for validation. A disabled subtree without
modal capture has no active routes; disabling preserves the static message
type. Use a `ForEach` of independent controls for interactive row contents.

`Pressable` gives passive content one focus path `(id,)`. Static content
reverses on focus. A builder receives an immutable `ControlState` with `focused`,
`disabled`, `monochrome` and `theme` and owns the visual states. Enter, Space and a primary click activate it. The clipped rectangle
includes inner padding. Padding applied outside the control is excluded.
Later layers can cover the target. `hit_area="glyphs"` targets only the
painted glyphs of a styled `Text`, including literal spaces. A layout
wrapper inside this target raises `ValueError` at projection. `Button`
uses this mode.
Use `bind` for additional actions and `map` to lift the resulting messages.

`PressableRows` lays out a gapless vertical stack. It consumes `items`
once at construction and indexes every key, including off-screen ones.
It evaluates `key` and checks for an empty ID before requesting the next item.
Empty input has no targets. Keys must be unique, nonempty strings. Each
item has a single path `(key(item),)` before scoping. Reordering preserves
focus by key. Use `FocusGroup` to isolate directional movement and prefix
paths, or `.scope()` for the prefix alone. Use `ForEach` when each item
needs several independent controls.

`content(item, state)` supplies the visual state and the entire passive
hit rectangle, with the same clipping rules as `Pressable`. It can wrap
or change height. Keep items immutable and builders pure: sizing, drawing
and hit testing may skip an item or build it repeatedly. Wrap the stack
in `ScrollView(..., height=h)` to limit it to `h` terminal lines. At the
default offset, the allocated height can limit presentation work even
when `h` exceeds the item count or `follow_focus=False`. The latter
keeps focus independent of the viewport; off-screen keys still route
input. The height does not limit how many keys are indexed. A
natural-width request or uncertain coverage can still build all rows.
When probing a composite pane, a stack may measure sizes without placing
every off-screen row. Natural width still accounts for hidden rows in the
current expansion, including changes that shrink the widest cell.

Priority bindings on the enclosing view run first. For a key reaching the
focused row, the optional pure `bindings(item)` supplies a mapping from
exact `Key` values to messages. A match consumes the key, even when the
message is `None`. Otherwise unmodified Enter and Space call
`on_press(item)`; a primary click also calls it, bypassing the key mapping.
Remaining keys proceed to ordinary enclosing bindings and navigation.
Only the chosen message passes through `.map()`. Constructing the mapping
may create unused message values; keep effects in commands.

`FlexibleText` offers the available width in cells (or the nonnegative
natural width under an unbounded proposal), reserving that width and
showing at most one row. `EditableText` supplies the editing behavior of
`TextField` or, with `multiline=True`, the editor inside `TextArea`.
Its label is the complete single-line prefix, either a string or the result
of a pure callback evaluated at projection. It adds no marker or underline.
The standard fields supply `theme.marker` before their label and `TextField`
underlines the active field. Caret and selection rendering belong to the editor.

### Form controls

```text
Form(id, *children: View[M], on_submit: S, gap=0) -> View[M | S]
Field(label: str, content: View[M], *, hint: str | None=None, error: str | None=None) -> View[M]
Checkbox(id, label, checked: bool, *, on_change: (bool) -> M, symbols=None)
Switch(id, label, enabled: bool, *, on_change: (bool) -> M, symbols=None)
TextArea(id, value: str, *, on_change: (str) -> M, height=5, label="")
Choice[T](key: str, label: str, value: T)
RadioGroup(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M, symbols=None)
Select(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M, symbols=None)
Tabs(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M)
```

- `view.has_focus_targets` reports active input targets without visiting
  deferred content. Bindings and empty modal groups alone do not count.
- `Form` stacks children vertically with a nonnegative gap in terminal
  lines and prefixes paths with `id` as a non-modal `FocusGroup`. Tab
  can leave the group. Plain Enter on a descendant emits `on_submit`
  after the control and its ordinary bindings have declined it. The
  innermost form wins. Priority bindings still run first. No focusable
  descendants means no submit binding. `None` is a valid message.
  Submission does not collect data, change focus, validate or finish the
  application automatically. Send the same message from a submit button
  to share validation in `update`.
- `Field` stacks a bold label, the unchanged content and optional feedback.
  A nonempty error replaces the hint with `! ` and the error text in
  `Palette.error`. Otherwise a nonempty hint is dimmed. Empty feedback
  takes no space. The label and feedback wrap as text and add no controls
  or path segments. The model determines when errors appear.
- Checkbox and Switch propose the opposite value on activation. Left and
  Right on a switch propose false and true respectively.
- TextArea accepts LF-separated values and a single-line label. Enter inserts
  LF. Home and End target the current logical line. With a viewport,
  Up and Down choose the nearest available insertion
  column in the adjacent wrapped row, preferring the earlier offset on a tie.
  Live sessions supply the viewport during normal operation. Without a
  viewport, use the code-point column in the adjacent logical line.
  A positive height reserves a caret-following viewport.
- Choices require a nonempty sequence, distinct nonempty keys, distinct
  values by equality and one matching selection. Invalid input raises
  `ValueError`. RadioGroup and Tabs focus `(id, key)` in declaration order.
  Arrows move focus; activation proposes the value. Tabs underline focus and
  show selection with a trailing mark, bold and reverse video. The application renders
  the selected tab's content. Select has a single focus path. Activation,
  Down and Right cycle forward; Up and Left cycle backward. Home and End
  propose the first and last option.

### Collections

```text
ListView(id, items, *, key: (T) -> str, content: (T) -> View[Never], on_select: (T) -> M, selected_keys=None, empty=None, height=None)
Column[T](title: str, cell: (T) -> View[Never])
Table(id, items, *, columns: Iterable[Column[T]], key: (T) -> str, on_select: (T) -> M, selected_keys=None, empty=None, height=None, gap=1)
TreeNode[T](key: str, label: str, value: T, children: tuple[TreeNode[T], ...]=())
Tree(id, nodes, *, expanded: frozenset[str], on_toggle: (str, bool) -> M, on_select: (T) -> M, symbols=None, selected_keys=None, empty=None, height=None)
```

Each row has a stable `(id, key)` path, including after reorder. Empty
collections have no controls. Row activation delivers the item or node
value. Optional positive height limits body **terminal lines**, including
wrapped content, and reveals keyboard focus on navigation. Table requires at least one
column, uses equal tracks with a nonnegative gap and places its header
outside the body's scroll region. The root viewport may still scroll.
Tree keys are unique across the forest, including collapsed descendants.
Visible rows follow depth-first order. Space toggles a branch, Left closes
it and Right opens it. Enter and primary clicks select. The application
updates the expanded key set. `ListView`, the body of `Table` and the
visible nodes of `Tree` use the same `PressableRows` primitive available
to custom controls. They index keys at construction, so even an item
outside the current viewport can be focused and activated. A collapsed
descendant has no active path. Selection and disclosure callbacks run
only when their message wins dispatch, including when the result is `None`.

All three collections accept `selected_keys: frozenset[str] | None`.
`None` omits selection indicators. A set, even an empty one, reserves
two cells after the focus prefix: `Symbols.marked` (`✓`, ASCII `*`) or
a blank, then one space. The table header reserves the same width.
Use the local tree symbols when supplied. Compare keys, including tree
node keys, independently of labels and values. Missing, filtered and
collapsed keys have no visible effect. Selection neither moves focus
nor scrolls a viewport. Activation still emits the original message;
only the application changes the set.

`empty: View[Never] | None` replaces a body with zero items. It adds no
focus path. Reject interactive placeholders at construction with
`ValueError`, even for nonempty input. Body height limits still apply
and a table keeps its header. The default is an empty body.

Previously `ListView.content` and `Column.cell` ran for every item at
construction. They now build passive views during projection or
measurement. An off-screen builder might never run; drawing, sizing and
hit testing may call it repeatedly. Exceptions propagate when the builder
runs. Validate data up front and use immutable items and captured values
so a snapshot stays stable. A height-limited collection can skip off-screen presentation when
its visible extent is known. The same optimization is available to custom
controls using a gapless `VStack` of individual controls inside a default
`ScrollView`. Applying styles before scrolling preserves eligibility.
Earlier drafts could build all rows after a style modifier. Hidden builders
may now be skipped in that composition; validate inputs outside builders. Layout and presentation callbacks must be pure; callers
cannot rely on invocation counts. Rows outside the viewport still participate
in focus traversal and activation. The natural width must still account for
all rows in the current expansion when requested.

### Modal surfaces

```text
Dialog(id, content: View[M], *, title, on_dismiss: M,
       border=None, padding=0, style=Style(foreground=Palette.muted))
Alert(id, message, *, title, on_confirm: M, on_cancel: M, confirm_label="OK", cancel_label="Cancel",
      confirm_variant=ButtonVariant.primary)
```

Place the dialog after the main view in `ZStack`. The application controls
its presence. Dialog wraps a panel in a modal focus group and binds Escape
with priority. Alert adds one cell of inner padding and starts on `(id, "cancel")` by default; its second path
is `(id, "confirm")`. Escape emits the cancellation message. Removing the
dialog restores focus according to the interaction rules above.

## 10. Advanced content

These factories use the same wrapping, measurement, themes and snapshots as
`Text`. They return `View[Never]`. They perform no terminal I/O, file reads,
task scheduling or command execution. Applications provide values and pure
callbacks. Data formatting and highlighting are eager.

### Rich text and links

```text
RichText(*parts: str | Span | RichText)
RichText.plain -> str
RichText.spans -> tuple[Span, ...]
RichText.append(*parts) -> RichText
RichText.replace(start: int, end: int, *parts) -> RichText
RichText.styled(style: Style, start=0, end=None) -> RichText
Link(label: str, url: str) -> View[Never]
```

Pass the immutable value to `Text` or `LogView`. Ranges use half-open Python
slice bounds, including negative indices, on the original code points before
NFC normalization. `replace` with no parts deletes a range; an empty range
inserts at its start. `styled` merges the new attributes and preserves
existing destinations. Neither operation mutates the source.

`Link` produces an underlined label with a primary foreground. `Span.link`
and `Cell.link` accept an absolute HTTP(S) URL with a host, up to 2048
printable ASCII characters. Spaces, backslashes, credentials and control
characters are rejected with `ValueError`. Percent-encode non-ASCII paths.
Validation is for terminal encoding; a destination may still be untrusted.
Tubame never opens a URL. The driver emits OSC 8 only for linked cells,
closing each run on destination change or interval end. Monochrome output omits
links. A terminal without hyperlink support may show only the label.
`State.lines` always shows labels. Destination changes invalidate a row.

### Code, data and Markdown

```text
Highlighter = (str) -> Iterable[Span]
MarkdownParser = (str) -> View[Never]
Code(source, *, language="", line_numbers=False, start_line=1, highlight_lines=(), highlighter=None, tab_size=4)
JSON(value, *, indent=2, sort_keys=False)
Pretty(value, *, width=80, depth=None)
Markdown(source, *, parser=None, code_block=None)
```

- `Code` normalizes CRLF and CR to LF and expands tabs with Python's
  `expandtabs` at a positive tab size. Line numbers count logical lines,
  including a final empty line. Soft wraps do not repeat the number.
  `start_line` and `highlight_lines` use positive logical line numbers.
  Highlighting merges bold and the surface background over tokens and gutters.
  `py` and `python` use `tokenize` for keywords, strings, comments and
  numbers. `json` highlights literals without validating the document.
  Other languages use plain text. A custom highlighter overrides the
  built-in lexer and must return spans concatenating to the exact
  normalized input; a mismatch raises `ValueError`.
- `JSON` serializes a Python value with `json.dumps`, nonnegative indentation,
  Unicode text and `allow_nan=False`. A string is a JSON string value.
  For existing JSON source use `Code(source, language="json")`.
  `Pretty` uses `pprint.pformat` with a positive formatting width and
  dictionary insertion order. Use trusted objects: representation methods
  can run user code. The terminal can wrap both formats further.
- `Markdown` accepts ATX headings, single-line quotes, ordered and unordered
  list markers, task checkboxes, thematic breaks, blank lines, backtick and tilde fences, single-backtick
  code, asterisk emphasis and simple HTTP(S) links. Python and JSON fences
  reuse `Code`. A custom `code_block(source, language)` may return a
  passive view for each fence. It cannot be combined with `parser`. An invalid destination leaves the matched markup visible.
  Each ordinary source line starts a new display line. There is no HTML
  execution, image loading, nested inline parsing, reference resolution or
  full CommonMark support. A custom parser receives the original string
  and supplies the complete passive view. Adapter exceptions propagate.

### Logs, charts and activity

```text
LogView(entries, *, height=8, offset=None, limit=None)
Sparkline(values, *, color=Palette.primary)
BarChart(values, *, color=Palette.primary)
Spinner(tick: int, *, color=Palette.primary, frames=...)
```

- `LogView` consumes a finite iterable of strings, spans or rich text.
  A positive `limit` keeps the newest entries for this rendering. The
  application owns history and its memory bounds. `offset=None` follows
  the last wrapped row. An explicit nonnegative offset counts terminal
  rows from the start of the retained entries. A tail-following root
  scroll view refits to a smaller viewport before clipping. An enclosing
  layout may still clip a nested region. All retained entries contribute
  to the content width and scroll extent, even when outside the visible
  area. The view snapshots its finite input at construction. Rendering
  and scrolling do not consume the input again.
- `Sparkline` maps finite samples to eight levels using the whole series
  range. A constant series uses the middle glyph. A narrow proposal keeps
  the newest samples. `BarChart` takes `(label, value)` pairs and scales
  horizontal bars against the largest finite nonnegative value. Labels
  and numbers occupy one row each. Invalid samples raise `ValueError`.
- `Spinner` chooses a frame by tick modulo the frame count. Supply a
  nonempty tuple of nonempty single-line strings. Drive the tick from the
  model, for example with `every`. There is no implicit clock.
