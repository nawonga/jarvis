"""Rate limit policy (simple in-memory limiter).

This is process-local and resets on restart.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .decision import PolicyDecision


@dataclass
class RateLimiter:
    min_interval_seconds: float = 2.0
    _last_ts: float | None = None

    def check(self) -> PolicyDecision:
        now = time.time()
        if self._last_ts is None:
            self._last_ts = now
            return PolicyDecision.approve()

        if (now - self._last_ts) < self.min_interval_seconds:
            return PolicyDecision.deny("rate limited")

        self._last_ts = now
        return PolicyDecision.approve()
