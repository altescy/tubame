"""Immutable rich text composition and range editing."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ._core import Span, Style


@dataclass(frozen=True, slots=True, init=False)
class RichText:
    """Compose literal runs. Offsets count Python code points before normalization."""

    spans: tuple[Span, ...]

    def __init__(self, *parts: str | Span | RichText) -> None:
        runs: list[Span] = []
        for part in parts:
            if isinstance(part, RichText):
                runs.extend(part.spans)
            else:
                runs.append(Span(part) if isinstance(part, str) else part)
        object.__setattr__(self, "spans", tuple(runs))

    @property
    def plain(self) -> str:
        """Concatenate all runs without styles or terminal escapes."""
        return "".join(span.text for span in self.spans)

    def append(self, *parts: str | Span | RichText) -> RichText:
        """Return a new value with the supplied runs appended."""
        return RichText(self, *parts)

    def replace(self, start: int, end: int, *parts: str | Span | RichText) -> RichText:
        """Replace a half-open slice; equal bounds insert and no parts delete."""
        lo, hi, _ = slice(start, end).indices(sum(len(s.text) for s in self.spans))
        hi = max(hi, lo)
        before: list[Span] = []
        after: list[Span] = []
        pos = 0
        for run in self.spans:
            if pos < lo:
                before.append(replace(run, text=run.text[: lo - pos]))
            if pos + len(run.text) > hi:
                after.append(replace(run, text=run.text[max(0, hi - pos) :]))
            pos += len(run.text)
        return RichText(*before, *parts, *after)

    def styled(self, style: Style, start: int = 0, end: int | None = None) -> RichText:
        """Merge style over a half-open Python slice; preserve links and other attributes."""
        lo, hi, _ = slice(start, end).indices(sum(len(span.text) for span in self.spans))
        if lo >= hi:
            return self
        runs: list[Span] = []
        pos = 0
        for span in self.spans:
            a, b = max(lo - pos, 0), min(hi - pos, len(span.text))
            if a >= b:
                runs.append(span)
            else:
                if a:
                    runs.append(replace(span, text=span.text[:a]))
                runs.append(replace(span, text=span.text[a:b], style=span.style.merge(style)))
                if b < len(span.text):
                    runs.append(replace(span, text=span.text[b:]))
            pos += len(span.text)
        return RichText(*runs)
