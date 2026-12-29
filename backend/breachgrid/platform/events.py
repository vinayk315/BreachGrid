"""Live events, kept in memory. This is why v0.1 must run as one process."""

import asyncio
import secrets
import threading
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    cursor: str
    name: str
    data: str


class EventBus:
    def __init__(self, keep: int = 5000) -> None:
        # A restart starts a new epoch, so cursors from before it are recognised as unknown.
        self._epoch = secrets.token_hex(4)
        self._last = 0
        self._events: deque[tuple[int, Event]] = deque(maxlen=keep)
        self._lock = threading.Lock()
        self._order = threading.RLock()
        self._listeners: set[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = set()

    @contextmanager
    def after_commit(self) -> Iterator[list[tuple[str, str]]]:
        """Collects events and publishes them when the block ends without an error.

        Open the database transaction inside this block. It commits first, so a screen never shows
        something that was not saved. Blocks run one at a time, so events
        leave in the order in which they were saved.
        """
        with self._order:
            pending: list[tuple[str, str]] = []
            yield pending
            for name, data in pending:
                self._publish(name, data)

    @property
    def cursor(self) -> str:
        with self._lock:
            return f"{self._epoch}-{self._last}"

    def since(self, cursor: str) -> list[Event] | None:
        """Events after the cursor, or None when they are no longer all available."""
        epoch, _, number = cursor.partition("-")
        with self._lock:
            if epoch != self._epoch or not (number.isascii() and number.isdecimal()):
                return None
            seen = int(number)
            oldest = self._events[0][0] if self._events else self._last + 1
            if seen > self._last or seen < oldest - 1:
                return None
            return [event for position, event in self._events if position > seen]

    @contextmanager
    def listening(self) -> Iterator[asyncio.Event]:
        """An asyncio event that is set whenever something is published."""
        listener = (asyncio.get_running_loop(), asyncio.Event())
        with self._lock:
            self._listeners.add(listener)
        try:
            yield listener[1]
        finally:
            with self._lock:
                self._listeners.discard(listener)

    @property
    def listeners(self) -> int:
        with self._lock:
            return len(self._listeners)

    def _publish(self, name: str, data: str) -> None:
        with self._lock:
            self._last += 1
            self._events.append((self._last, Event(f"{self._epoch}-{self._last}", name, data)))
            listeners = list(self._listeners)
        for loop, event in listeners:
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:  # the loop closed while this was running
                continue
