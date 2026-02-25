"""Policy decision models.

Policies are intentionally simple and deterministic.
They should be fast and never block on network/LLM.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PolicyDecision:
    approved: bool
    reason: str | None = None

    @staticmethod
    def approve() -> "PolicyDecision":
        return PolicyDecision(True, None)

    @staticmethod
    def deny(reason: str) -> "PolicyDecision":
        return PolicyDecision(False, reason)

