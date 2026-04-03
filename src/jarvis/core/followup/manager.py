from jarvis.core.followup.state import FollowupState, FollowupItem
from collections import deque
import time
import uuid

def open_on_speaking_start(state: FollowupState, now: float, timeout_seconds: float) -> None:
    """Pepper 발화 시작 시 follow-up window를 연다."""
    state.open = True
    state.phase = "speaking"
    state.opened_at = now
    # 발화 중에는 일단 deadline 없이 열어두고, 발화 종료 시 +5초를 계산
    state.deadline_at = None
    state.speech_pause_logged = False # Reset on new speaking turn

def move_to_post_speaking(state: FollowupState, now: float, followup_timeout_seconds: float) -> None:
    """Pepper 발화가 종료되면 post_speaking 페이즈로 전환하고 deadline을 설정한다."""
    if state.open and state.phase == "speaking":
        state.phase = "post_speaking"
        state.deadline_at = now + followup_timeout_seconds

def close_window(state: FollowupState) -> None:
    """Follow-up window를 닫는다."""
    state.open = False
    state.phase = "closed"
    state.opened_at = None
    state.deadline_at = None
    state.speech_pause_logged = False
    state.queue.clear() # 큐에 남아있는 항목도 모두 비운다

def queue_followup(state: FollowupState, text: str, now: float, route_candidate: str | None = None) -> None:
    """Follow-up 요청을 큐에 적재한다."""
    if not state.open:
        # 큐에 넣을 수 없는 상태
        return

    # TODO: Dedupe 로직 추가 필요
    item = FollowupItem(
        text=text,
        received_at=now,
        route_candidate=route_candidate,
        request_id=str(uuid.uuid4()), # 임시 request ID
        trace_id=None # 나중에 통합 trace ID 추가 가능
    )
    state.queue.append(item)

def pop_next_followup(state: FollowupState) -> FollowupItem | None:
    """큐에서 다음 follow-up 요청을 꺼낸다."""
    if state.queue:
        return state.queue.popleft()
    return None

def is_window_active(state: FollowupState, now: float) -> bool:
    """현재 follow-up window가 활성 상태인지 확인한다."""
    if not state.open:
        return False
    if state.phase == "speaking":
        return True # 발화 중에는 항상 활성
    if state.phase == "post_speaking" and state.deadline_at is not None:
        return now < state.deadline_at
    return False

def is_deadline_expired(state: FollowupState, now: float) -> bool:
    """Follow-up deadline이 만료되었는지 확인한다."""
    if state.phase == "post_speaking" and state.deadline_at is not None:
        return now >= state.deadline_at
    return False

def infer_route_candidate(text: str) -> str | None:
    """텍스트 기반으로 route candidate를 추론한다."""
    lower_text = text.lower()
    if any(k in lower_text for k in ("날씨", "알람", "리마인더", "시간", "요일", "날짜", "폰", "핸드폰", "찾아줘", "어딨어")):
        return "personal_service"
    if any(k in lower_text for k in ("어항", "수조", "몇 도", "ph", "염도", "수온", "이산화탄소")):
        return "aqua_dcs"
    if any(k in lower_text for k in ("불", "조명", "에어컨", "커튼", "블라인드", "선풍기")):
        return "home_iot"
    if any(k in lower_text for k in ("어디야", "위치", "집에 있어")):
        return "apple_findmy"
    if any(k in lower_text for k in ("뉴스", "소식", "오늘 소식")):
        return "news"
    if any(k in lower_text for k in ("주식", "코인", "투자")):
        return "stock"
    if any(k in lower_text for k in ("도움", "뭘 할 수 있어")):
        return "help"
    if any(k in lower_text for k in ("종료", "끝내")):
        return "exit"
    return None
