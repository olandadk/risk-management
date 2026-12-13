"""Rate limits i hukommelsen (03 »rate limits«; 06 §6 Fase 12; F12-05).

`429` er kun deklareret på `previewRiskImport`, `confirmRiskImport` og `createRiskReport` (04).
Grænserne gælder derfor kun dem. Generel throttling hører til ingress/WAF. Tællerne ligger pr.
proces (pr. replika). Det er en bevidst forenkling i den synkrone MVP (ingen delt cache eller
kø, SYNC-002), så den effektive grænse pr. identitet er `limit × replikaer`.

Begge klasser er synkrone (ingen `await`) og derfor atomiske i event-loopet.
"""

import math
import time
from collections import deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    retry_after_seconds: int = 0


class SlidingWindowLimiter:
    """Højst `limit` hændelser pr. nøgle inden for `window_seconds` (glidende vindue)."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit og window skal være positive")
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._events: dict[Hashable, deque[float]] = {}

    def hit(self, key: Hashable) -> Decision:
        now = self._clock()
        events = self._events.get(key)
        if events is None:
            if len(self._events) >= self._max_keys:
                self._prune(now)
            events = self._events.setdefault(key, deque())
        cutoff = now - self._window
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self._limit:
            retry = max(1, math.ceil(events[0] + self._window - now))
            return Decision(False, retry)
        events.append(now)
        return Decision(True)

    def _prune(self, now: float) -> None:
        """Fjern nøgler uden hændelser i vinduet, så hukommelsen er begrænset."""
        cutoff = now - self._window
        for key in [k for k, ev in self._events.items() if not ev or ev[-1] <= cutoff]:
            del self._events[key]


class ConcurrencyLimiter:
    """Højst `limit` samtidige forløb pr. proces (fx Chromium-rendering, F10-13)."""

    def __init__(self, limit: int) -> None:
        if limit < 1:
            raise ValueError("limit skal være positiv")
        self._limit = limit
        self._active = 0

    @property
    def active(self) -> int:
        return self._active

    def try_acquire(self) -> bool:
        if self._active >= self._limit:
            return False
        self._active += 1
        return True

    def release(self) -> None:
        self._active = max(0, self._active - 1)
