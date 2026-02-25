"""Permissions policy.

MVP is effectively single-user, but we enforce that a user must be present so
audit logs always have a requester identity.
"""

from __future__ import annotations

from .decision import PolicyDecision


def check_user_allowed(user: str, *, action: str, domain: str) -> PolicyDecision:
    if not (user or "").strip():
        return PolicyDecision.deny("missing user")
    # TODO: implement allow/deny rules by user/domain/action.
    return PolicyDecision.approve()
