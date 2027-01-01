# Gallery

Run these commands from `examples/gallery/`. Use `uv run pytest` to run the tests.

```sh
uv run python -m gallery
uv run python -m gallery --inline
```

Explore eleven questions through a single trip. Each page pairs a small
working interface with an experiment and the names of the components
behind it. The notes sit alongside the demo at 80 × 20 cells or larger.
In smaller windows a short introduction stays above the scrolling demo.
Inline mode reserves up to 21 lines for the gallery.

**A three-minute tour**

1. **Layouts** — Press Down, then Enter. Watch the destination, progress
   and highlighted stop change together. View code highlights calls from
   the exhibit's source, including the overlay that labels the meter.
2. **Choices** — Open Pages and choose Choices. Press Down to focus Sea.
   Move right twice: the focus marker moves while the selected mode stays
   put. Press Enter to update the tabs, picker and radio group together.
3. **Collections** — Press Down and Enter to toggle Tokyo. A single choice
   changes the tree, list and table. Move focus to Japan in the tree and
   press Space to hide its children without discarding your selections.
4. **Responsive** — Resize until the width shown inside the demonstration
   crosses 54 columns. The three stops switch between a row and a column.
   The number measures the space left for the demo after the guide is placed.

Click **< Prev** or **Next >**. On the navigation buttons you can also press
Left/Right or type `<` / `>`. Ctrl+N / Ctrl+P works across the gallery.
Press Down on the toolbar to jump to the suggested experiment.
Ctrl+R opens the page list. Use Up/Down and Enter to jump, or Escape to cancel.
Full screen starts in Dark; inline starts with the terminal palette.
Tab and Shift+Tab move focus. Click controls in full screen. Escape exits.

| Control | Effect |
| --- | --- |
| Ctrl+R or Pages | Browse all examples |
| Ctrl+T or Display → Theme | Terminal → Dark → Light |
| Display → Symbols | Change the shared marks, panel borders and progress fill |
| Ctrl+K | Toggle the gap after the focus marker |
| Ctrl+G or View code | Show the Python function for the current page |
| Page Up / Page Down | Scroll the exhibit or source |

On **Buttons**, compare Book trip with the quieter Details action.
Tab skips Sold out. The badge demonstrates a custom pressable.
Run `NO_COLOR=1 uv run python -m gallery` to see the same actions
with text delimiters. Their positions and clickable areas stay the same.

Next, try **Preferences**. Change the first stop, travel mode or email alerts.
**Reset edits** discards the draft. **Apply changes** updates Layouts, Inputs,
Choices and Content for this session. Unapplied edits survive page changes.
On **Inputs**, edit either city field and look for the same city in the
**Content** ticket, Python record and event log. **Feedback** runs a timer
only while the live page is visible. **Rows** shows six departures at a
time from a schedule of 1,000.

On **Workflows**, Ctrl+G shows the source of the Core-only task editor.
Ctrl+G again returns to four independent sessions:

- [Checklist](src/gallery/checklist.py): press `a` to add a task, Enter to save, Space to check it and
  `r` to reverse the order. Right expands notes. Escape in the editor returns
  to the previous task; saving focuses the new one. This workflow imports only Core.
  Compare its `EditableText`, `Pressable` and `Group` with Route's standard controls.
- [Note](src/gallery/note.py): type a draft, review it and try clearing it. Escape backs out one dialog.
- [Dual picker](src/gallery/dual_picker.py): type a query, Tab between panes, Ctrl+R to reorder them,
  Ctrl+T to remove or restore Origin. Each pane uses its name as a stable
  `Scope` for input, background searches and the progress timer.
- [Route](src/gallery/trip.py): submit an empty form, then enter the same city twice.
  Correct the arrival city and press Enter to see the route in the result line.
  Run `uv run python -m gallery.trip` directly for inline mode
  or add `--full` for mouse support.

Exit a workflow to return to the same page. The [shell](src/gallery/main.py) loads
the source of the [exhibits](src/gallery/pages.py) before the first draw. The source
panel shows the actual function; imports and the shared model live in the
same file. The [guide](src/gallery/guide.py) pairs each function with its explanation,
experiment and focus target.

In `main.py`, `update` handles navigation, focus and launching workflows.
`update_sample` changes the in-memory trip shared by the exhibits. Follow
[the draft tests](tests/test_pages.py) to see how edits made on one page
interact with pending changes on another.
