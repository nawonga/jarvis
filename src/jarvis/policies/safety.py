"""Safety policy.

Jarvis must be conservative.
This policy is designed to be deterministic and fast.

NOTE:
- Domain integrations are still stubs, so we deny control actions by default.
- When aqua-dcs integration is implemented, this should query aqua-dcs state and
  deny control on WARN/ERROR.
"""

from __future__ import annotations

from .decision import PolicyDecision


CONTROL_ACTIONS = {
    # Intent actions that could cause physical changes
    "request_control",
    "turn_on",
    "turn_off",
}


def check_safety(*, action: str, domain: str) -> PolicyDecision:
    """Return deny for control-like actions until domain integration is hardened."""
    if action in CONTROL_ACTIONS and domain in {"aqua_dcs", "home_iot"}:
        return PolicyDecision.deny(
            "control actions are disabled until domain integration and safety checks are implemented"
        )
    return PolicyDecision.approve()
