"""Domain dispatcher.

This layer takes a parsed `Intent` and produces a response string.

For now domains are mostly placeholders; we still return a helpful response
so the end-to-end voice loop feels complete.
"""

from __future__ import annotations

from jarvis.core.intent.parser import Intent


def dispatch_intent(intent: Intent) -> str:
    if intent.action == "empty":
        return "잘 못 들었어요. 다시 말씀해 주세요."

    if intent.action == "help":
        return "저는 페퍼입니다. 예를 들어 '아쿠아 상태 알려줘' 또는 '불 켜줘'라고 말해보세요."

    if intent.action == "exit":
        return "알겠어요. 잠시 대기할게요."

    # Domain stubs
    if intent.domain == "aqua_dcs":
        if intent.action == "get_status":
            return "아쿠아 상태 조회는 아직 연결 전이에요. 다음 마일스톤에서 붙일게요."
        if intent.action == "request_control":
            return "아쿠아 제어는 아직 연결 전이에요. 어떤 장치를 제어할지 더 알려주세요."

    if intent.domain == "home_iot":
        if intent.action == "turn_on":
            return "홈 IoT 켜기는 아직 연결 전이에요. 어떤 기기를 켤까요?"
        if intent.action == "turn_off":
            return "홈 IoT 끄기는 아직 연결 전이에요. 어떤 기기를 끌까요?"

    # Fallback (unknown request)
    return "아직 그 요청은 처리할 수 없어요. '도움'이라고 말하면 제가 할 수 있는 것들을 알려드릴게요."
