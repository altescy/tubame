import os

import pytest

from tubame.core._terminal.session import write_all


def test_write_handles_short_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    result = bytearray()

    def partial(fd: int, data: memoryview) -> int:
        result.extend(data[:1])
        return 1

    monkeypatch.setattr(os, "write", partial)
    write_all(0, "日本")
    assert result.decode() == "日本"
