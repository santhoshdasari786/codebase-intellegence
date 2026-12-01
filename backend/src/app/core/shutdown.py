"""Learn that the server is stopping as soon as it is told to.

The server waits for open responses before it runs the application's shutdown steps, so a
long stream must be told earlier, from the signal itself.
"""

import asyncio
import signal
import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from types import FrameType


@contextmanager
def on_shutdown_signal(callback: Callable[[], None]) -> Generator[None]:
    """Run `callback` on the event loop on SIGINT or SIGTERM, then the earlier handler."""

    # Only the main thread may change signal handlers.
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    loop = asyncio.get_running_loop()
    changed: list[signal.Signals] = []
    previous = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    for number, earlier in previous.items():
        if not callable(earlier):
            continue

        def handle(
            received: int, frame: FrameType | None, earlier: Callable[..., object] = earlier
        ) -> None:
            loop.call_soon_threadsafe(callback)
            earlier(received, frame)

        signal.signal(number, handle)
        changed.append(number)
    try:
        yield
    finally:
        for number in changed:
            signal.signal(number, previous[number])
