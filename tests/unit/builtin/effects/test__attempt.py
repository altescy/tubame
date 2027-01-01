import asyncio

import pytest

from tests.support.commands import execute
from tubame.builtin.effects import attempt


def test_error_boundary() -> None:
    async def fail() -> int:
        raise OSError("offline")

    async def succeed() -> int:
        return 1

    def broken(_: int) -> int:
        raise OSError("mapping failed")

    assert execute(attempt(fail, catch=OSError, success=str, failure=str)) == ["offline"]
    with pytest.raises(OSError, match="offline"):
        execute(attempt(fail, catch=TimeoutError, success=str, failure=str))
    with pytest.raises(OSError, match="mapping failed"):
        execute(attempt(succeed, catch=OSError, success=broken, failure=lambda _: 0))


def test_cancellation_propagates() -> None:
    async def cancelled() -> int:
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        execute(attempt(cancelled, catch=Exception, success=str, failure=str))
