import time
from collections import defaultdict, deque

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 300


class LoginThrottle:
    """Refuse a name after too many failed sign-ins in a short time."""

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def allowed(self, name: str) -> bool:
        recent = self._failures[name]
        cutoff = time.monotonic() - WINDOW_SECONDS
        while recent and recent[0] < cutoff:
            recent.popleft()
        return len(recent) < MAX_ATTEMPTS

    def record_failure(self, name: str) -> None:
        self._failures[name].append(time.monotonic())
