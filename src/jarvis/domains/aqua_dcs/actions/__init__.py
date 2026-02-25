"""Aqua-DCS domain actions.

Split into modules to prevent a single huge actions.py.
"""

from .status import get_status
from .control import request_control
from .report import submit_weekly_report

__all__ = ["get_status", "request_control", "submit_weekly_report"]
