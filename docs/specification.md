# Tubame v0.8 specification

**Status: v0.8 release draft.** The public signatures remain compatible with v0.7.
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
persistence and a command-line launcher are outside v0.8.

## 2. Public surface

Names below are exported from `tubame`. Layout extension types are also
available from `tubame.layout`. Signatures use `S` for the application model,
`M` and `N` for message types, `T` for an arbitrary result, `E` for a subtype
of `Exception`, and `Path` for `tuple[str, ...]`. `Path` is notation here.
`View`, `Command` and `Subscription` are covariant in the message they produce.

```text
type Transition[S, M] = tuple[S, Command[M]] | Done[S]
type Step[S, M]       = tuple[State[S, M], Command[M]] | Done[S]

Done(model: S)
App(*, initial: S, view: (S) -> View[M], update: (S, M) -> Transition[S, M],
    theme: Theme = Theme(), color_depth: ColorDepth | None = None,
    focus: (S) -> Path | None = None,
    subscriptions: (S) -> Iterable[Subscription[M]] | None = None)
App.run(mode: Inline | FullScreen) -> S
async App.run_async(mode: Inline | FullScreen) -> S

App.start() -> State[S, M]
App.key(state: State[S, M], key: str | Key) -> Step[S, M]
App.mouse(state: State[S, M], event: Mouse, size: Size) -> Step[S, M]
App.send(state: State[S, M], msg: M) -> Step[S, M]
State.model: S
State.focus: Path | None
State.cursor: int | None
State.focused(*path: str) -> State[S, M]
State.hit_test(size: Size, x: int, y: int) -> Path | None
State.size(mode: Inline | FullScreen, columns: int, rows: int) -> Size
State.lines(size: Size) -> tuple[str, ...]
State.cells(size: Size, *, fill: bool = False) -> Frame
```

`App` takes keyword arguments. `initial` is an immutable value. Each call to
`start` or `run_async` begins a fresh session. `run` owns its event loop;
calling it inside a running event loop raises `RuntimeError` before changing
the terminal. `run_async` uses the caller's loop. Only one session may own a
terminal at a time. A state belongs to the application that created it.

### State transitions

1. Build the initial view and apply the initial focus request or select the first control.
   The first frame appears before the runtime waits for input.
2. Take one input, subscription event or command result from a single FIFO queue. Unbound Tab changes
   focus without calling `update`. An unhandled key leaves the state unchanged
   and returns `none()`. An active delivery goes straight to `update`, regardless
   of the current focus.
3. Call `update` once for each delivered message. On `(model, command)`, commit
   the model, rebuild the view, reconcile focus and schedule the command once.
   Equal models do not suppress commands. Redrawing never repeats a command.
   Reentrant updates are forbidden.
4. On `Done(model)`, stop accepting work, draw the final model, request
   cancellation of pending jobs and sources, await cleanup, restore the terminal and
   return `model`. Queued results may be discarded. Applications that require
   a completed write must return `Done` only after its success message.

`start`, `key`, `send`, `size` and `lines` perform no I/O and start no jobs.
`send` can inject a completion message directly. `Step` returns `Done[S]` on
completion, exactly as `Transition` does. `State` is read-only; its construction,
cached view and event representation are private. Application callbacks must
be deterministic and free of side effects. This is a behavioral contract;
Python's type checker cannot enforce it.

## 3. Views and focus

```text
Text(value: str | Span | RichText, *parts: str | Span | RichText) -> View[Never]
Spacer(weight: int = 1) -> View[Never]
Button(id: str, label: str, *, on_press: M) -> View[M]
TextField(id: str, value: str, *, on_change: (str) -> M, label: str = "") -> View[M]
HStack(*children: View[M], gap: int = 0, alignment=Alignment.top_leading) -> View[M]
VStack(*children: View[M], gap: int = 0, alignment=Alignment.top_leading) -> View[M]
Grid(*children: View[M], columns=None, min_width=20, gap=0, alignment=Alignment.top_leading) -> View[M]
ZStack(*children: View[M], alignment=Alignment.center) -> View[M]
Overlay(base: View[M], content: View[M], *, alignment=Alignment.center) -> View[M]
Group(layout: Layout, *children: View[M]) -> View[M]
ForEach(items: Iterable[T], *, key: (T) -> str, content: (T) -> View[M]) -> View[M]

View[M].map(lift: (M) -> N) -> View[N]
View[M].scope(name: str, *, group=False, modal=False) -> View[M]
View[M].padding(n: int = 1) -> View[M]
View[M].frame(*, width=None, height=None, min_width=0, max_width=None,
              min_height=0, max_height=None, alignment=Alignment.top_leading) -> View[M]
View[M].expand(*, horizontal=True, vertical=False, weight=1, alignment=Alignment.top_leading) -> View[M]
```

- Controls are controlled by the model. A field emits the proposed new string
  and displays the value from the next view. The session stores the active cursor.
  A button emits its supplied value. `Text` and `Spacer` produce no messages.
- `map` transforms only emitted messages. Geometry and paths remain unchanged.
  Treat no event separately from an emitted value, including `None`. Identity
  and composition must hold for pure transformations.
- `scope` prefixes descendant paths with one segment. `ForEach` consumes its
  iterable once in order and scopes each child by `key(item)`. IDs, scope
  names and keys are nonempty strings. Duplicate sibling keys and duplicate
  final control paths raise `ValueError` when building the view. Use durable
  item IDs; positions are unsuitable for reorderable lists.
- Focus order is depth-first declaration order, independent of physical
  placement. Tab cycles forward. Preserve the focused path across updates.
  If it disappears, choose the first control; if none remain, use `None`.
  Keep surviving focus unless a modal or a changed model request overrides it.
- In the default rendering, a focused control has a `> ` prefix, an inactive
  control has two spaces, a button displays `[label]`, and a field displays
  its label and value with `_` at the insertion position. Button labels and TextField values and labels are single-line;
  reject embedded line breaks. Plain `Text` accepts LF-separated lines.

### Input contract

See [Interaction](#8-interaction).

## 4. Commands

```text
none() -> Command[Never]
cancel(key: str) -> Command[Never]
task(start: () -> Awaitable[M], *, key: str | None = None) -> Command[M]
attempt(start: () -> Awaitable[T], *, key: str | None = None, catch: type[E],
        success: (T) -> M, failure: (E) -> M) -> Command[M]
batch(*commands: Command[M]) -> Command[M]
Command[M].map(lift: (M) -> N) -> Command[N]
```

A command describes zero or more finite jobs. Construction, `map` and `batch`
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
external writes. Job enumeration and task handles are private.

### Named commands

A nonempty `key` on `task` or `attempt` replaces the previous job with
that key, including a completed job whose message is still queued.
`cancel(key)` invalidates that job without starting another. An unknown
key is a no-op. Empty keys raise `ValueError`. A batch processes these
operations left to right; a job superseded before its first turn may
never invoke its factory. Unkeyed jobs retain v0.5 semantics. Mapping a
command preserves cancellation operations and keys.

### Subscriptions

```text
stream(key: str, start: () -> AsyncIterator[M], *, revision=None) -> Subscription[M]
every(key: str, seconds: float, message: M, *, revision=None, sleep=asyncio.sleep) -> Subscription[M]
Subscription[M].map(lift: (M) -> N) -> Subscription[N]
async Subscription[M].run(send: (M) -> Awaitable[None]) -> None
```

`App(subscriptions=...)` accepts a pure function from the current model to
a finite iterable of source descriptions. Omit it or return `()` for no
sources. Each key must be nonempty and unique within this iterable.
Duplicate keys raise `ValueError` before applying changes. Command and
subscription keys occupy separate namespaces in each session.

- After drawing the first frame and after each continuing input or
  completion step, reconcile the desired sources. A resize alone does
  not restart work. Headless transitions never start or stop work.
- Keep the original factory, message and mappers while key, source kind,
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
results or retain views across sessions. Live rendering may reuse eligible
control measurements across draws. Clearing this optimization must preserve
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
  at the top. Scroll views also apply this rule internally. Custom layouts and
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

Normalize each logical line to NFC. Replace control and other category `C`
characters, Zl and Zp with `?` after handling structural newlines. Treat
East Asian W/F as two cells, ambiguous width as one, and Mn/Me as attached
to the preceding glyph with zero extra width. Drop unattached leading marks.
Other characters use one cell. This is a deterministic approximation; emoji,
grapheme clusters and terminal-specific width overrides are not guaranteed.

Wrap at glyph boundaries. In a one-cell-wide text area replace a two-cell
glyph with `?`; at a clipping edge leave an incomplete glyph blank. Never
emit half a wide glyph. No user text may become an escape sequence.
`State.lines(size)` returns the visible rows padded to the rendered box width,
including significant trailing spaces. It need not fill the viewport. The
terminal driver must clear any stale cells or rows left by shorter content.

## 6. Terminal sessions

```text
FullScreen(mouse: bool = False)
Inline(height: int | None = None, max_height: int | None = None, keep: bool = True)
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
import application APIs from `tubame`. Color values, themes, styles, spans
and cell types are also available from `tubame.style`.

### Color, inheritance and themes

```text
Color.default | Color.indexed(index) | Color.rgb(red, green, blue) | Color.hex("#RRGGBB")
Paint = Color | Palette
Style(foreground=None, background=None, bold=None, dim=None, italic=None,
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
`primary`, `secondary`, `muted`, `success`, `warning` and `error` to concrete
`Color` values. Pass a theme to `App(theme=...)`. The default theme leaves
base text and background at their terminal defaults. No global theme is read.
`App.color_depth` controls live encoding only; it never changes measurement
or cell snapshots.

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
| `view.border(border=Border.light, *, title="", style=Style())` | One-cell outline with an optional single-line title. The edge style is confined to the outline. |
| `Panel(content, *, title="", border=Border.rounded, style=..., padding=0)` | Outline with optional inner padding; the default edge uses `Palette.primary`. Preserves `View[M]`. |
| `Badge(label, *, color=Palette.primary)` | Single-line reversed bold label with one space on each side. |
| `Rule(*, color=Palette.muted)` and `Divider()` | Horizontal separators. A divider uses the default rule color. |
| `ProgressBar(value, *, color=Palette.primary, track=Palette.muted)` | One row. The fraction must be in [0, 1] or construction raises `ValueError`. |

Borders are `light`, `rounded`, `heavy` or `double`. A border proposes an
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
encoder groups
adjacent cells with equivalent rendition and resets attributes at the end of
each styled interval. Control sequences used to position the cursor and manage the
terminal remain necessary in monochrome mode.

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

`App.key(state, str | Key)` accepts one character or a normalized key. `Key`
contains one printable character or `KeyCode` plus `ctrl`, `alt` and `shift`
flags. CR/LF, BS/DEL, Tab and Escape normalize to named keys. Printable case
is preserved. Terminals cannot distinguish all control combinations.
Ctrl+C remains an interrupt. Ignore unknown CSI/SS3 sequences and bracketed
paste. Resolve a standalone Escape on timeout.

`view.bind(key, message, priority=False)` applies to the focused subtree.
Priority bindings run from outside in, then the control, then ordinary
bindings from inside out, then navigation. The first handler wins, including
messages whose value is `None`. Bindings map and scope with their views.
Tab and Shift+Tab wrap in declaration order. Arrow keys move to the
previous/next item within a focus group unless consumed. `FocusGroup`
can restrict interaction to a modal subtree. `State.focused(*path)` selects
an existing control; `App(focus=...)` requests a path when the model's
requested target changes. An unchanged request does not steal focus.

Field text stays in the model. The active insertion position belongs to the
immutable session; moving focus resets it to the end. Use Left/Right,
Home/End, Backspace and Delete to edit by Unicode code point. A field may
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
Key(value: str | KeyCode, ctrl=False, alt=False, shift=False)
Mouse(x: int, y: int, button=MouseButton.LEFT, ctrl=False, alt=False, shift=False)
Input = Key | Mouse
View[M].bind(key: Key | MouseButton, message: N, *, priority=False) -> View[M | N]
FocusGroup(name: str, content: View[M], *, modal=False) -> View[M]
ScrollView(content: View[M], *, height: int, offset: int | None = 0, follow_focus=True) -> View[M]
```

Named keys are `ENTER`, `TAB`, `ESCAPE`, `BACKSPACE`, `DELETE`, `LEFT`,
`RIGHT`, `UP`, `DOWN`, `HOME`, `END`, `PAGE_UP` and `PAGE_DOWN`.
Use `Key("a", ctrl=True)` for Ctrl+A. The decoder recognizes common CSI
and SS3 cursor sequences, CSI modifier parameters and Shift+Tab. Alt uses
an Escape prefix; an isolated Escape resolves after 50 ms. Ordinary shifted
letters arrive as uppercase characters. Control bytes shared with Tab,
Backspace or Enter use their named meanings. Page keys require bindings.

**Change from v0.3.1:** arrow sequences formerly discarded by the terminal
can now edit text or move focus. Left/Up and Right/Down traverse declaration
order within the nearest group and stop at its edges. Tab crosses non-modal
groups. A group prefixes paths with its name. The last modal sibling owns
input and excludes its siblings' bindings. Closing a modal restores the
previous path if it survives. There is one saved focus path per session.
A missing model request falls back to the first control. An explicit
`state.focused(*path)` with an unknown path raises `ValueError`.
A `None` cursor means the end of the field. Editing uses code points;
selection, word navigation and grapheme-aware deletion are outside v0.8.

Scroll heights must be positive and numeric offsets nonnegative. `offset` is a
model-supplied row, with automatic focus visibility taking precedence
unless `follow_focus=False`. The root and inner viewports account for
the insertion point when the field wraps. Content is measured in full.

`FullScreen(mouse=True)` enables xterm button tracking with SGR coordinates
and disables it on exit. `MouseButton` supports `LEFT`, `MIDDLE`, `RIGHT`,
`WHEEL_UP` and `WHEEL_DOWN`. A press focuses the hit control. Primary presses
activate buttons. Wheel bindings match the hovered control; otherwise a
wheel step moves focus in that group. An unpainted area has no target.
`State.hit_test(size, x, y)` returns the active path or `None`. Negative
`Mouse` coordinates raise `ValueError`. Only press and wheel events are
supported. Release, drag and hover are ignored. Headless pointer events
use the same coordinates independently of terminal mode.

## 9. Components

All factories below are exported by `tubame`. Each returns a `View[M]`
unless specified otherwise. Components read immutable values from the
application. An activation proposes a message; only the next model decides
what changed. Message callbacks run on delivery. Presentation callbacks
may run repeatedly during projection and measurement and must be pure.

### Custom controls

```text
Pressable(id, content: View[Never] | (bool) -> View[Never], *, on_press: M)
PressableRows(items: Iterable[T], *, key: (T) -> str, content: (T, bool) -> View[Never],
              on_press: (T) -> M, bindings: ((T) -> Mapping[Key, M]) | None = None)
FlexibleText(content: (int) -> tuple[Span, ...], natural: int) -> View[Never]
EditableText(id, value: str, *, on_change: (str) -> M, label="", multiline=False)
```

`Pressable` gives passive content one focus path `(id,)`. Static content
reverses on focus. A builder receives the focus flag and owns both visual
states. Enter, Space and a primary click activate it. The clipped rectangle
includes inner padding. Padding applied outside the control is excluded.
Later layers can cover the target. `Button` retains its glyph-based hit area.
Use `bind` for additional actions and `map` to lift the resulting messages.

`PressableRows` lays out a gapless vertical stack. It consumes `items`
once at construction and indexes every key, including off-screen ones.
It evaluates `key` and checks for an empty ID before requesting the next item.
Empty input has no targets. Keys must be unique, nonempty strings. Each
item has a single path `(key(item),)` before scoping. Reordering preserves
focus by key. Use `FocusGroup` to isolate directional movement and prefix
paths, or `.scope()` for the prefix alone. Use `ForEach` when each item
needs several independent controls.

`content(item, focused)` supplies the visual state and the entire passive
hit rectangle, with the same clipping rules as `Pressable`. It can wrap
or change height. Keep items immutable and builders pure: sizing, drawing
and hit testing may skip an item or build it repeatedly. Wrap the stack
in `ScrollView(..., height=h)` to limit it to `h` terminal lines. A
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

### Form controls

```text
Checkbox(id, label, checked: bool, *, on_change: (bool) -> M)
Switch(id, label, enabled: bool, *, on_change: (bool) -> M)
TextArea(id, value: str, *, on_change: (str) -> M, height=5, label="")
Choice[T](key: str, label: str, value: T)
RadioGroup(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M)
Select(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M)
Tabs(id, choices: Iterable[Choice[T]], selected: T, *, on_change: (T) -> M)
```

- Checkbox and Switch propose the opposite value on activation. Left and
  Right on a switch propose false and true respectively.
- TextArea accepts LF-separated values and a single-line label. Enter inserts
  LF. Home and End target the current logical line. Up and Down retain the
  code-point column, clamping to the adjacent line. Soft wrapping affects
  visibility only. A positive height reserves a caret-following viewport.
- Choices require a nonempty sequence, distinct nonempty keys, distinct
  values by equality and one matching selection. Invalid input raises
  `ValueError`. RadioGroup and Tabs focus `(id, key)` in declaration order.
  Arrows move focus; activation proposes the value. The application renders
  the selected tab's content. Select has a single focus path. Activation,
  Down and Right cycle forward; Up and Left cycle backward. Home and End
  propose the first and last option.

### Collections

```text
ListView(id, items, *, key: (T) -> str, content: (T) -> View[Never], on_select: (T) -> M, height=None)
Column[T](title: str, cell: (T) -> View[Never])
Table(id, items, *, columns: Iterable[Column[T]], key: (T) -> str, on_select: (T) -> M, height=None, gap=1)
TreeNode[T](key: str, label: str, value: T, children: tuple[TreeNode[T], ...]=())
Tree(id, nodes, *, expanded: frozenset[str], on_toggle: (str, bool) -> M, on_select: (T) -> M, height=None)
```

Each row has a stable `(id, key)` path, including after reorder. Empty
collections have no controls. Row activation delivers the item or node
value. Optional positive height limits body **terminal lines**, including
wrapped content, and keeps focus visible. Table requires at least one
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

Previously `ListView.content` and `Column.cell` ran for every item at
construction. They now build passive views during
projection. An off-screen builder might never run; drawing, sizing and
hit testing may call it repeatedly. Exceptions propagate when the builder
runs. Validate data up front and use immutable items and captured values
so a snapshot stays stable. A height-limited collection can skip off-screen presentation when
its visible extent is known. The same optimization is available to custom
controls using a gapless `VStack` of individual controls inside a default
`ScrollView`. Layout and presentation callbacks must be pure; callers
cannot rely on invocation counts. Rows outside the viewport still participate
in focus traversal and activation. The natural width must still account for
all rows in the current expansion when requested.

### Modal surfaces

```text
Dialog(id, content: View[M], *, title, on_dismiss: M)
Alert(id, message, *, title, on_confirm: M, on_cancel: M, confirm_label="OK", cancel_label="Cancel")
```

Place the dialog after the main view in `ZStack`. The application controls
its presence. Dialog wraps a panel in a modal focus group and binds Escape
with priority. Alert starts on `(id, "cancel")` by default; its second path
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
Code(source, *, language="", line_numbers=False, highlighter=None, tab_size=4)
JSON(value, *, indent=2, sort_keys=False)
Pretty(value, *, width=80, depth=None)
Markdown(source, *, parser=None)
```

- `Code` normalizes CRLF and CR to LF and expands tabs with Python's
  `expandtabs` at a positive tab size. Line numbers count logical lines,
  including a final empty line. Soft wraps do not repeat the number.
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
  list markers, blank lines, backtick and tilde fences, single-backtick
  code, asterisk emphasis and simple HTTP(S) links. Python and JSON fences
  reuse `Code`. An invalid destination leaves the matched markup visible.
  Each ordinary source line starts a new display line. There is no HTML
  execution, image loading, nested inline parsing, reference resolution or
  full CommonMark support. A custom parser receives the original string
  and supplies the complete passive view. Adapter exceptions propagate.

### Logs, charts and activity

```text
LogView(entries, *, height=8, offset=None, limit=None)
Sparkline(values, *, color=Palette.primary)
BarChart(values, *, color=Palette.primary)
Spinner(tick: int, *, frames=...)
```

- `LogView` consumes a finite iterable of strings, spans or rich text.
  A positive `limit` keeps the newest entries for this rendering. The
  application owns history and its memory bounds. `offset=None` follows
  the last wrapped row. An explicit nonnegative offset counts terminal
  rows from the start of the retained entries. A tail-following root
  scroll view refits to a smaller viewport before clipping. An enclosing
  layout may still clip a nested region.
- `Sparkline` maps finite samples to eight levels using the whole series
  range. A constant series uses the middle glyph. A narrow proposal keeps
  the newest samples. `BarChart` takes `(label, value)` pairs and scales
  horizontal bars against the largest finite nonnegative value. Labels
  and numbers occupy one row each. Invalid samples raise `ValueError`.
- `Spinner` chooses a frame by tick modulo the frame count. Supply a
  nonempty tuple of nonempty single-line strings. Drive the tick from the
  model, for example with `every`. There is no implicit clock.
