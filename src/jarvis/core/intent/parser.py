"""Intent parsing (local-first).

M2 목표를 위해 우선은 **규칙 기반(rule-based) 파서**로 시작합니다.

나중에 로컬 LLM이나 NLU로 교체하더라도, 아래의 데이터 모델(`Intent`)과
엔트리포인트(`parse_intent`)는 유지해서 router/domain 레이어가 흔들리지 않게 합니다.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Intent:
    """A minimal intent structure for routing."""

    raw_text: str
    domain: str = "general"  # e.g. general | aqua_dcs | home_iot
    action: str = "unknown"  # e.g. help | get_status | control | ...
    slots: dict[str, str] = field(default_factory=dict)


def parse_intent(text: str) -> Intent:
    """Parse Korean text into an intent.

    This is intentionally simple and deterministic.
    """
    raw = (text or "").strip()
    if not raw:
        return Intent(raw_text=raw, domain="general", action="empty")

    t = raw.replace(" ", "")

    # Common STT artifacts / misrecognitions (very lightweight normalization)
    # e.g. "아쿠아" -> "아 컸" in some recordings.
    t = t.replace("아컸", "아쿠아")
    t = t.replace("아컷", "아쿠아")

    # Exit / stop
    if any(k in t for k in ("종료", "그만", "꺼져", "끝낼게", "멈춰", "스톱", "중지", "대기")):
        return Intent(raw_text=raw, domain="general", action="exit")

    # Aqua DCS (placeholder rules)
    if any(k in t for k in ("아쿠아", "수조", "양식", "dcs")):
        if any(k in t for k in ("상태", "현황", "어때", "알려줘")):
            return Intent(raw_text=raw, domain="aqua_dcs", action="get_status")
        if any(k in t for k in ("제어", "켜", "꺼", "설정")):
            return Intent(raw_text=raw, domain="aqua_dcs", action="request_control")

    # Home IoT (placeholder rules)
    if any(k in t for k in ("불", "전등", "조명", "에어컨", "보일러", "플러그")):
        if any(k in t for k in ("켜", "켜줘", "on")):
            return Intent(raw_text=raw, domain="home_iot", action="turn_on")
        if any(k in t for k in ("꺼", "꺼줘", "off")):
            return Intent(raw_text=raw, domain="home_iot", action="turn_off")

    # Default
    if any(k in t for k in ("뭐할수", "도움", "help")):
        return Intent(raw_text=raw, domain="general", action="help")

    return Intent(raw_text=raw, domain="general", action="unknown")


def _debug_clean_text(text: str) -> str:
    """For debugging unexpected STT artifacts."""
    return (text or "").replace("\n", " ").replace("\t", " ").strip()

