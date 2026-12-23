"""Frein aux essais répétés de mots de passe et de codes administrateur.

En mémoire : suffisant tant que le Backend tourne en un seul processus (voir Dockerfile).
"""

import threading
import time
from collections.abc import Callable

from app.core.exceptions import TooManyAttemptsError


class AttemptLimiter:
    """Au-delà de `max_failures` échecs dans la fenêtre, la clé est refusée jusqu'à la fin de celle-ci."""

    def __init__(
        self, *, max_failures: int = 5, window_s: float = 300, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._max_failures = max_failures
        self._window_s = window_s
        self._clock = clock
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        with self._lock:
            self._forget_old()
            if len(self._failures.get(key, [])) >= self._max_failures:
                raise TooManyAttemptsError()

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures.setdefault(key, []).append(self._clock())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def _forget_old(self) -> None:
        limit = self._clock() - self._window_s
        recent = {key: [at for at in times if at > limit] for key, times in self._failures.items()}
        self._failures = {key: times for key, times in recent.items() if times}
