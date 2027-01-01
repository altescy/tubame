import pytest

from tubame.core import Input, Key, KeyCode, Mouse, MouseButton, Paste
from tubame.core._terminal.input import Decoder


@pytest.mark.parametrize(
    ("payload", "events"),
    [
        ("あ\x1b[A\x1bOPb", [Key("あ"), Key(KeyCode.UP), Key("b")]),
        (
            "あ\x1b[200~Ignore x\r\n\t\x1b[A\x1b[201~あb",
            [Key("あ"), Paste("Ignore x\r\n\t\x1b[A"), Key("あ"), Key("b")],
        ),
        ("あ\x1b[1;5Db", [Key("あ"), Key(KeyCode.LEFT, ctrl=True), Key("b")]),
        (
            "\x1b[Z\x1bx\x1b[3~\x1bOF",
            [Key(KeyCode.TAB, shift=True), Key("x", alt=True), Key(KeyCode.DELETE), Key(KeyCode.END)],
        ),
        (
            "\x1b[<0;11;5M\x1b[<0;11;5m\x1b[<65;4;7M",
            [Mouse(10, 4), Mouse(10, 4, release=True), Mouse(3, 6, MouseButton.WHEEL_DOWN)],
        ),
        ("\x1b[<0;0;3M\x1b[" + "1" * 100 + "A!", [Key("!")]),
    ],
)
def test_stream_boundaries(payload: str, events: list[Input]) -> None:
    data = payload.encode()
    for split in range(len(data) + 1):
        decoder = Decoder()
        assert decoder.feed(data[:split]) + decoder.feed(data[split:]) == events
        assert not decoder.waiting


def test_malformed_data_and_timeout() -> None:
    decoder = Decoder()
    assert decoder.feed(b"\xff\x1b") == [Key("\ufffd")]
    assert decoder.waiting and decoder.expire() == Key(KeyCode.ESCAPE)
    assert decoder.feed(b"x\x1b[200~") == [Key("x")]
    assert decoder.expire() is None
    assert decoder.feed(b"hidden\x1b[201~ok") == [Paste("hidden"), Key("o"), Key("k")]


def test_consecutive_escapes_preserve_the_pending_key() -> None:
    escape = Key(KeyCode.ESCAPE)
    decoder = Decoder()
    assert decoder.feed(b"\x1b\x1b") == [escape]
    assert decoder.expire() == escape
    assert decoder.feed(b"\x1b") == []
    assert decoder.feed(b"\x1b[A") == [escape, Key(KeyCode.UP)]
    assert decoder.feed(b"\x1b\x1bx") == [escape, Key("x", alt=True)]
    assert decoder.expire() is None


def test_paste_limit_and_drag_protocol() -> None:
    decoder = Decoder()
    start, end = b"\x1b[200~", b"\x1b[201~"
    assert decoder.feed(start + b"a" * 65536 + end) == [Paste("a" * 65536)]
    assert decoder.feed(start + b"a" * 65537 + b"\r\x1b[A" + end + b"x") == [Key("x")]
    assert decoder.feed(b"\x1b[<32;7;2M\x1b[<33;8;3M") == [Mouse(6, 1, drag=True)]
