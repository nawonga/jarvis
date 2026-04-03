"""Helpers for selecting normalized Jarvis message types."""

from __future__ import annotations

from jarvis.core.intent.parser import Intent


def select_message_type(intent: Intent) -> str:
    if intent.domain == "home_iot":
        return "request.device.command"
    if intent.domain == "aqua_dcs":
        return "request.aqua.status" if intent.action == "get_status" else "request.aqua.control"
    return "request.intent.resolve"
