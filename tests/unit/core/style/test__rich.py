from tubame.core import RichText, Span, Style


def test_slice_and_composition() -> None:
    link = "https://example.org"
    original = RichText("ab", Span("日本語", Style(italic=True), link))
    result = original.append("!").styled(Style(bold=True), 1, -2)
    assert original.plain == "ab日本語"
    assert result.plain == "ab日本語!"
    assert result.spans[2] == Span("日本", Style(bold=True, italic=True), link)
    assert result.styled(Style(dim=True), 3, 1) == result
    assert RichText(result, original).plain == result.plain + original.plain


def test_replace_insert_delete() -> None:
    s = RichText(Span("abc", Style(italic=True)), "日本")
    edited = s.replace(2, -1, Span("xyz", Style(bold=True)))
    assert edited.plain == "abxyz本"
    assert edited.spans[0].style.italic and edited.spans[1].style.bold
    assert edited.replace(2, 5).replace(2, 2, "!").plain == "ab!本"
    assert s.plain == "abc日本"
