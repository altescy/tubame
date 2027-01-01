from pathlib import Path

from tubame.core._render.grapheme import boundaries


def test_unicode_16_conformance() -> None:
    count = 0
    for case in Path(__file__).with_name("grapheme_cases.txt").read_text().splitlines():
        if not case.startswith("÷"):
            continue
        tokens = case.split()
        value = "".join(chr(int(n, 16)) for n in tokens[1::2])
        expected = [i for i, flag in enumerate(tokens[::2]) if flag == "÷"]
        assert list(boundaries(value)) == expected, case
        count += 1
    assert count == 1093
