from tubame.core import Span, Style
from tubame.core._render.cells import SIMPLE, cluster_glyph, glyphs
from tubame.core._render.cells import wrap as wrap_spans
from tubame.core._render.grapheme import boundaries
from tubame.core.layout import Proposal


def wrap(text: str, p: Proposal) -> tuple[str, ...]:
    return tuple("".join(g.text for g in row) for row in wrap_spans((Span(text),), p))


def test_normalization_sanitization_and_width() -> None:
    assert wrap("ひ\u3099\x1b", Proposal(2)) == ("び", "?")
    assert wrap("\u0301abc\n", Proposal(2)) == ("ab", "c", "")
    assert wrap("界", Proposal(1)) == ("?",)
    assert wrap("界", Proposal(0)) == ()
    assert wrap("x\u2028\x00\u200d", Proposal()) == ("x???",)
    assert list(glyphs("a日·\u0301")) == [("a", 1), ("日", 2), ("·\u0301", 1)]


def test_plain_runs_match_explicit_styles_across_wrap_boundaries() -> None:
    samples = ("", " ", "abcd", "\n", "ab\ncd\n", "\u0301e", "日🙂", "x\x00\x1b\x7f")
    for a in samples:
        for b in samples:
            for width in (None, 0, 1, 2, 4):
                for height in (None, 0, 1, 2):
                    p = Proposal(width, height)
                    plain = wrap_spans((Span(a), Span(b)), p)
                    explicit = wrap_spans((Span(a, Style()), Span(b, Style())), p)
                    assert plain == explicit, (a, b, p)


def test_combining_mark_replaces_only_the_last_shared_base() -> None:
    link = "https://example.org"
    accent = Span("\u0301", Style(bold=True), link)
    lines = wrap_spans((Span("ee"), accent, Span("e")), Proposal(2))
    assert tuple(g.text for g in lines[0]) == ("e", "é")
    assert lines[0][1].style == Style() and lines[0][1].link is None
    assert lines[1][0].text == "e"
    assert wrap("ee", Proposal(2)) == ("ee",)


def test_clipped_ascii_with_controls_and_unicode_scratch_limit() -> None:
    spans = (Span("x"), Span("a\tb" + "z" * 10000))
    lines = wrap_spans(spans, Proposal(3, 1))
    assert "".join(g.text for g in lines[0]) == "xa?"
    distinct = "".join(chr(0x4E00 + i) for i in range(160))
    assert wrap(distinct * 2, Proposal(320)) == (distinct, distinct)


def test_cluster_uses_the_first_span_and_never_splits() -> None:
    ink = Style(italic=True)
    rows = wrap_spans((Span("a👨", ink), Span("‍"), Span("💻🇯"), Span("🇵")), Proposal(2))
    assert [[glyph.text for glyph in row] for row in rows] == [["a"], ["👨‍💻"], ["🇯🇵"]]
    assert rows[1][0].style == ink
    assert wrap("👍🏽", Proposal(1)) == ("?",)


def test_mixed_ascii_preserves_cluster_boundaries_and_span_ownership() -> None:
    link = "https://example.org"
    ink = Style(bold=True)
    spans = (Span("日e"), Span("\u0301x", ink, link), Span("y\x1b", ink), Span("本"))
    (row,) = wrap_spans(spans, Proposal())
    assert [g.text for g in row] == ["日", "é", "x", "y", "?", "本"]
    assert [g.link for g in row] == [None, None, link, None, None, None]
    assert [g.width for g in row] == [2, 1, 1, 1, 1, 2]


def test_emoji_presentation_uses_two_cells() -> None:
    assert list(glyphs("☀️")) == [("☀️", 2)]
    assert wrap("☀️x", Proposal(2)) == ("☀️", "x")


def test_simple_ranges_match_unicode_segmentation_and_width() -> None:
    text = "".join(ch for ch in map(chr, range(0x10000)) if SIMPLE.fullmatch(ch))
    for start in range(0, len(text), 1024):
        run = text[start : start + 1024]
        assert list(boundaries(run)) == list(range(len(run) + 1))
        assert list(glyphs(run)) == [cluster_glyph(ch) for ch in run]


def test_marks_at_style_and_length_boundaries_stay_with_the_base() -> None:
    ink = Style(bold=True)
    for length in (16, 4095, 4096, 4097):
        spans = (Span("日" * length + "か", ink), Span("\u3099A1\ufe0f\u20e3"))
        (row,) = wrap_spans(spans, Proposal())
        assert row[-3].text == "が" and row[-3].style == ink
        assert row[-2].text == "A" and row[-2].style == Style()
        assert row[-1].text == "1️⃣" and row[-1].width == 2
