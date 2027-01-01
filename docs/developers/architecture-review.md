# Architecture review for v1.0

**Recommendation: keep the functional core. Defer the API freeze until two
independent copies of an asynchronous component can be composed safely and
focus can be restored through stacked dialogs.** This review records the v0.9 baseline.
The [current specification](specification.md) now includes scoped work
and the [dual picker](../../examples/gallery/src/gallery/dual_picker.py) exercises it.
The [focus guide](../users/api.md#focus-and-editing) describes the v0.11 decisions:
a synchronous command carries one-shot intent, and sessions keep modal
history. The observations below describe the original baseline.

## What a component needs

Use the [counter](../../examples/counter/src/counter/main.py) as the lower bound on ceremony.
It needs a model, a view, an update function and a way to finish. Keep
`App(initial=..., view=..., update=...)`, `none()` and `Done(model)`.
Adding a component base class, a store or a registration step would affect
every counter without fixing the ownership problems below. Returning a
bare model as a shortcut creates ambiguity for tuple-valued models.

Use a pair of [asynchronous pickers](../../tests/integration/terminal/apps/picker_app.py)
as the upper bound. The current picker uses unkeyed work and rejects old
revisions in its update. A stronger test is to give both copies a local
job called `load`, a timer called `tick` and a text field called `q`.
Refresh both, move focus, reorder the panes, dismiss one, and reopen it
before the old request finishes. Only the original, still-mounted instance
may receive the old completion. Run the same application in both modes.

There are three independent questions:

1. Which child handles a message? Use a typed parent message carrying a
   stable child ID and a local message. Lift at the boundary with `map`.
2. Which control receives input? Prefix local paths using `scope` or
   `FocusGroup`. A child can have zero or many controls.
3. Which work can replace or cancel other work? Use a stable owner path,
   independent of focus and visual placement. A hidden child may still
   be loading. A child that has been removed must have a disposal policy.

## Findings and decisions

### 1. Work ownership is the first design change

[`Command.map`](../../src/tubame/core/_command.py) and
[`Subscription.map`](../../src/tubame/core/_subscription.py) preserve keys.
[`Work`](../../src/tubame/core/_work.py) maintains separate session-wide tables
for jobs and sources. Within each table a string key identifies one owner.

| Experiment on the current scheduler | Observation |
| --- | --- |
| Batch two mapped `load` jobs before yielding | Only the second result is delivered. |
| Follow that batch with `cancel("load")` | Neither result is delivered. |
| Reconcile two mapped `tick` timers | Duplicate key error before either starts. |
| Supply distinct keys at construction | Both jobs deliver, both timers register. Cancelling only the left job preserves the right result. |

These are correct replacement and validation rules for a single owner.
The problem is integration: a parent can map a child's opaque command but
cannot assign a namespace to all its operations through a modifier.
Passing prefixed strings into every child factory couples local logic
to its host and needs an escaping convention.

**Proposal to prototype:** `command.scope(id)` and `subscription.scope(id)`
prefix structural key segments. Keep a local string key at construction.
Represent an address internally as `(owner_path, local_key)`; distinguish
`("a/b",)` from `("a", "b")`. Outer scopes prepend. Preserve order in
`batch`, scope cancellations identically, and leave unkeyed work concurrent.
Change `Command.visit` and subscription identity consistently. Never silently
flatten addresses to strings for executors. Keep the job and source tables
separate: finite requests are issued once, sources are reconciled repeatedly.

```python
# Proposed composition, assuming a typed lift and a stable pane_id.
body = pane_view(child).scope(pane_id).map(lift)
pending = child_command.scope(pane_id).map(lift)
sources = tuple(source.scope(pane_id).map(lift) for source in child_sources)
```

Scoping alone does not dispose of work. First prototype explicit cancellation
by owner on removal, including unkeyed jobs and already queued deliveries.
A parent must remove the corresponding subscriptions from its desired set.
Use the existing owner token to reject late events after key reuse. Test a
cancel followed by a new start in one batch. Compare this with a model-owned
set of active owners if explicit disposal is frequently forgotten. Inferring
removal from a missing view would break off-screen work.

Retain source revisions: a retained source also retains its original mapped
callback. Capture the stable child ID, never its current index. Change the
revision when the interpretation of a source event changes. Test reorder
without restarting either source. Keep backpressure, close-on-cancel and
failure propagation in the runtime.

### 2. Make focus changes explicit

[`App.send`](../../src/tubame/core/_app.py) compares requests derived from the old
and new model. Unchanged requests correctly leave Tab navigation alone.
After a user moves from A to B, the same model request for A cannot ask
again. A changed request can also override modal restoration. One saved
path and the modal boolean in [`Routes`](../../src/tubame/core/_view/routing.py)
cannot distinguish all layers.

| Sequence | Current result |
| --- | --- |
| Request A, Tab to B, update with the same request | B remains active. |
| Focus B, open outer dialog, select its B, open a second modal sibling, dismiss it | Outer A is selected. |
| Dismiss the outer dialog without a request | Original B returns. |
| Reintroduce the model request for A on final dismissal | A wins. |

**Proposal:** keep initial focus in app configuration. Prototype a one-shot
request on the pure update result, consumed by `App.send` in the same step.
Avoid scheduling focus through an asynchronous job. Compare a named
transition with optional `focus` against the current pair for the counter
and picker before choosing syntax. Child requests must be prefixable.
Leave ordinary updates free of mandatory focus arguments.

Keep a stack of modal identities and return paths in session state.
Preserve the ordered modal identities during composition even when only
the top layer accepts input. Compare old and new stacks by common prefix;
on pop restore the surviving target, on push save the underlying selection.
Handle sibling replacement and multiple pops in one update. Resolve a valid
explicit request within the active layer first, then restoration, surviving
focus and finally the first active control. Test vanished targets, empty
dialogs and bindings on excluded siblings. Keep strict `State.focused`
for tests. Reset the editing cursor on a change of target as today.

### 3. Retain typed functions as the component boundary

The [Checklist](../../examples/gallery/src/gallery/checklist.py) shows that a view alone can be
reused. The picker needs local update as well. A child update can return
`tuple[Child, Command[ChildMsg]]`; the parent replaces its child and lifts
the command. Reserve `Done` for session exit. Model a pane close as a typed
message handled by its parent. Keep immutable records, closed unions and
exhaustive matches. Avoid routing by string message names.

Strict Pyright inferred `View[str | int]` when one pane mapped its integer
messages to strings and its sibling retained integers. In the next prototype
also check two children with the *same* message type: require an explicit
parent tag so values cannot silently go to the wrong instance. Include
negative type fixtures for an incorrect lift and a command returned for the
wrong parent. Keep explicit `App[S, M]` available for narrow literal inference.

Only introduce a helper bundling scope and lift if the two-picker example
demonstrates repeated mistakes across views, updates and subscriptions.
Measure the number of places a parent must repeat an ID and lift. A helper
must preserve type inference without casts and allow a view-only child.

### 4. Keep geometry separate from input and terminal output

- **Layout.** Preserve `Proposal → Plan`, `Group`, child measurement and
  modifier order. A custom layout must be able to measure a child more
  than once. Continue sharing sizing rules between full layout and
  intrinsic measurement. Do not infer uniform heights from a visible sample.
- **Collections.** Retain eager unique-key validation, indexed routing,
  `PressableRows` and `ForEach`. The former optimizes homogeneous activation;
  the latter permits heterogeneous controls. In a 10,000-row expanding list
  with five visible lines, `State.cells` built five rows; a subsequent
  click built five more. The click is bounded here but repeats projection.
  This count excludes construction and says nothing about elapsed time.
  Hidden labels can still determine exact natural width.
- **Pointer input.** Profile repeated clicks on wrapped tables before caching
  hit data. If needed, attach it to the last successful presentation, validate
  state and dimensions, and discard it on resize or failed output. Compare
  with fresh hit tests for overlays, clipping, wheel routing and wide cells.
  A permanent path per cell could cost more than occasional recomputation.
- **Styling.** Keep semantic palette resolution, inherited `Style` and explicit
  overrides. Use `Pressable`'s focus builder and model-owned selection for
  state variants. Try a focused, selected, disabled row in monochrome and
  color before defining a new state-style API. Disabled behavior also needs
  keyboard and pointer semantics. A color change alone is insufficient.
- **Text and input.** Today edits move by code point and vertical movement
  uses logical lines. W/F width and combining marks cover a subset of
  terminal behavior. Test combining sequences, emoji, wrapped cursor motion,
  paste and selection as separate capabilities. Specify which operations
  use logical positions and which require the presented layout. Avoid
  claiming full grapheme or terminal parity without a width policy.
- **Content.** Use a searchable log and a narrow document reader to evaluate
  styled spans, links, tables, code and Markdown together. Prioritize
  reliable clipping, copying and scrolling over adding parsers. The current
  Markdown subset and terminal-dependent widths remain limitations.

### 5. Preserve the session and tighten implementation boundaries

[`drive`](../../src/tubame/core/_runtime.py) serializes messages and owns tasks.
Keep one driver for inline and full-screen modes. Keep terminal reservation,
resize recovery, escape decoding, color reduction and scrollback in the
terminal layer. Preserve the distinction between headless snapshots and a
live renderer with previous measurements. No application-managed cache.

`State.view` and `State.saved_focus` remain accessible dataclass fields
despite being implementation details. Before freezing, make the cached
description and restoration history private and keep model, focus, cursor,
snapshot rendering and hit testing supported. Move live `Renderer` and
inline measurement coordination out of `_app.py` if that allows one shared
render path without importing the terminal into the pure session. Enforce
the dependency direction in the [architecture tests](../../tests/contracts/test_architecture.py).
Avoid exposing geometry trees or scheduler owners for debugging.

For diagnostics, start with a deterministic headless trace of input,
previous and next focus, owner address and cancellation reason. Keep model
values, field contents and task payloads out of default logs. Add a fake
clock and replayable deliveries to tests before considering a public
debugger. Require stale completions to remain observable as rejected events
in tests without ever reaching `update`.

## Order of work and release criteria

| Order | Deliverable | Evidence required to proceed |
| --- | --- | --- |
| 1 | Two independent asynchronous pickers with scoped work | Simultaneous loads, local cancellation, duplicate local keys, source retention, remove/reopen and stale delivery; strict typing. |
| 2 | One-shot focus and modal history | Repeated request after Tab, two dialogs, replacement, removal, cursor reset and mouse parity. |
| 3 | Choose the smallest composition API | Counter, Checklist and dual picker in both modes; compare explicit wiring against a helper. Update public guide and examples together. |
| 4 | Session encapsulation and interaction audit | Public headless replay, custom layout, wide text, narrow terminals, disabled controls and monochrome focus. Document unsupported interactions. |
| 5 | Freeze candidate | Fresh versus incremental frames and ANSI replay, variable-height benchmarks, PTY/tmux cleanup, installed wheel typing and zero dependencies on Python 3.13/3.14, macOS and Linux. Record manual terminal results separately. |

Steps 1–3 determine the public architecture. Treat new parsers, a debugger,
hit caches and complete grapheme support as separate proposals. No v1.0
version change follows from this review.