"""Poll only while browsing Files. A read never locks the user out of navigation."""

import asyncio
from dataclasses import replace

from tubame.builtin.effects import attempt, every
from tubame.core import Subscription, none

from gitstage.messages import Action, Msg, Observation, Result
from gitstage.model import FILES, SIDE, Model
from gitstage.repository import previews, queries


def idle(m: Model) -> bool:
    return (
        m.tab == FILES
        and m.panel == SIDE
        and not m.busy
        and m.modal is None
        and m.confirm is None
        and m.review is None
        and (m.pick is None or m.diff is not None)
    )


def subscriptions(m: Model) -> tuple[Subscription[Msg], ...]:
    return (every("watch", 5, Action.POLL),) if idle(m) and not m.polling else ()


def poll(m: Model) -> Result:
    if not idle(m) or m.polling:
        return m, none()

    def read() -> Observation:
        snapshot = queries.read(m.folder)
        entry = next((e for e in snapshot.flat() if (e.section, e.path) == m.pick), None)
        diff = previews.preview(m.folder, snapshot, entry) if entry else None
        return Observation(m.snapshot, m.diff, m.pick, snapshot, diff)

    return replace(m, polling=True), attempt(
        lambda: asyncio.to_thread(read),
        key="watch-read",
        catch=OSError,
        success=lambda result: result,
        failure=lambda error: Observation(m.snapshot, m.diff, m.pick, None, None, str(error)),
    )
