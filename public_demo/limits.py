"""Keeps visitors from using up the model quota."""

import threading
from datetime import UTC, date, datetime

MAX_MESSAGE_CHARS = 1_000
RUNS_PER_VISIT = 2
RUNS_PER_DAY = 10


def today() -> date:
    return datetime.now(UTC).date()


class DailyBudget:
    """Shared by every visitor. Resets at midnight UTC, or when the app restarts."""

    def __init__(self, limit: int = RUNS_PER_DAY, clock=today):
        self._limit, self._clock = limit, clock
        self._lock = threading.Lock()
        self._day, self._used = clock(), 0

    def take(self) -> bool:
        with self._lock:
            if self._clock() != self._day:
                self._day, self._used = self._clock(), 0
            if self._used >= self._limit:
                return False
            self._used += 1
            return True
