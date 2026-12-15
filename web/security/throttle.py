"""Locks a login name for a while after too many failed attempts.
State is kept in memory (single local server process)."""
import threading
import time
from dataclasses import dataclass

MAX_FAILURES: int = 5
LOCK_SECONDS: int = 15 * 60


@dataclass(frozen=True)
class Attempts:
    failures: int = 0
    locked_until: float = 0.0


_state: dict[str, Attempts] = {}
_lock = threading.Lock()


def _key(name: str) -> str:
    return name.strip().lower()


def is_locked(name: str, now: float | None = None) -> bool:
    with _lock:
        entry = _state.get(_key(name), Attempts())
    return entry.locked_until > (now if now is not None else time.time())


def record_failure(name: str, now: float | None = None) -> Attempts:
    moment = now if now is not None else time.time()
    with _lock:
        previous = _state.get(_key(name), Attempts())
        failures = previous.failures + 1
        entry = (Attempts(0, moment + LOCK_SECONDS) if failures >= MAX_FAILURES
                 else Attempts(failures, previous.locked_until))
        _state[_key(name)] = entry
    return entry


def record_success(name: str) -> None:
    with _lock:
        _state.pop(_key(name), None)
