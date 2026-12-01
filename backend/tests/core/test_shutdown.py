import asyncio
import signal
import threading
from types import FrameType

import pytest

from app.core.shutdown import on_shutdown_signal


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT])
async def test_the_callback_runs_and_the_server_still_gets_the_signal(number: int) -> None:
    server: list[int] = []
    called = asyncio.Event()

    def server_handler(received: int, frame: FrameType | None) -> None:
        server.append(received)

    original = signal.signal(number, server_handler)
    try:
        with on_shutdown_signal(called.set):
            signal.raise_signal(number)
            await asyncio.wait_for(called.wait(), 1)
        assert signal.getsignal(number) is server_handler
    finally:
        signal.signal(number, original)

    assert server == [number]


async def test_a_signal_nobody_handles_is_left_alone() -> None:
    original = signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        with on_shutdown_signal(lambda: None):
            assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
    finally:
        signal.signal(signal.SIGTERM, original)


def test_other_threads_cannot_change_signals() -> None:
    failures: list[BaseException] = []

    async def enter() -> None:
        with on_shutdown_signal(lambda: None):
            pass

    def run() -> None:
        try:
            asyncio.run(enter())
        except BaseException as error:
            failures.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()

    assert failures == []
