# Workbench

Turn a subset of a CSV file into a Markdown brief, or edit an existing
document. The included [cities](cities.csv) and [brief](brief.md) are safe
inputs. Run from the repository root.

```sh
uv run python -m examples.workbench --output trip.md
uv run python -m examples.workbench examples/workbench/cities.csv --inline
uv run python -m examples.workbench README.md --output review.md
```

1. Type `cities` and press Enter to open the first match. Tab moves into the list.
   Ctrl+L clears the file or CSV filter. A file argument skips the browser.
2. Filter by `Japan`. Tab to sort or reverse the order, then to a row.
   Enter inspects the row, Up/Down changes fields, Escape closes details.
3. Ctrl+R creates a draft from **all matching rows in display order**.
4. The accented outline follows focus in the browser, filters and Markdown editor.
   Edit the source, paste text, or use Page Up/Down to scroll the preview.
   Ctrl+F opens the heading index. Search, press Enter, then `m` to toggle
   source and rendering. Escape closes each layer. Ctrl+E returns to editing.
5. Tab to Save copy or Print and press Enter. Escape quits; edited drafts require
   confirmation. Save copy writes only to a new `--output` file. Print sends the draft to stdout.
   Input files are never updated in place.

[Main](main.py) owns I/O and session transitions. [File discovery](file_picker.py)
indexes up to 10,000 regular files, excluding hidden paths and symbolic links,
then offers Markdown and CSV documents. [The table](csv_viewer.py) and the
report share filtering and sorting. The table keeps its column headings
visible when no records match a filter. [The editor](markdown_editor.py) and
[outline](outline.py) exchange immutable data. The app reads UTF-8 inputs
into memory; use modest files. CSV values are inserted as Markdown, so
review the rendered draft before sharing it. No autosave or recovery file
is created.
