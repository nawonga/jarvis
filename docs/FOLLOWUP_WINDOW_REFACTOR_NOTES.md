# FOLLOWUP_WINDOW_REFACTOR_NOTES.md
# Jarvis follow-up window refactor notes

## 목적
이 문서는 현재 `src/jarvis/main.py` 안에 섞여 있는 follow-up window 로직을
안전하게 정리하기 위한 **리팩터링 초안**이야.

핵심 목표:
- 현재 동작을 깨지 않기
- follow-up 관련 상태를 명확하게 분리하기
- 이후 Aqua-DCS / Personal_Service / Home_IOT follow-up 확장에 대비하기
- unsupported fallback / route metadata 추가를 쉽게 만들기

---

## 현재 확인된 상태
현재 `main.py` 안에는 이미 다음이 들어가 있어:

- `followup_timeout_seconds`
- `pending_followups: deque[str]`
- `SPEAKING_FLAG` 기반 발화 감지
- 발화 중 barge-in queue 적재
- 발화 종료 후 queued follow-up 순차 처리
- follow-up timeout 후 wakeword 복귀

즉, 기능은 이미 "기본형"이 들어가 있고,
지금 필요한 건 **정리 / 명확화 / 확장 포인트 확보**야.

---

## 현재 문제점

### 1. `main.py`에 로직이 너무 많이 몰려 있음
- wakeword
- TTS
- STT
- follow-up queue
- handoff/openclaw
- local fallback

이게 한 함수 안에 길게 섞여 있어서 읽기 어렵고,
조금만 수정해도 회귀 위험이 커.

### 2. follow-up 상태가 암묵적임
지금은 사실상 아래 값들의 조합으로 상태를 추정하고 있어:
- `followup_deadline_ts`
- `pending_followups`
- `speech_pause_logged`
- `SPEAKING_FLAG.exists()`

즉, 사람이 보기엔 `speaking / followup_wait / closed` 같은 상태가 있는데,
코드에는 그게 명시적으로 표현되지 않아.

### 3. queued request 메타가 없음
지금 queue는 그냥 `deque[str]` 이라서,
다음 정보가 없어:
- request_id
- trace_id
- received_at
- routeCandidate
- queued reason

나중에 domain 확장이나 dedupe 하려면 부족해.

### 4. OpenClaw handoff 메타가 follow-up 친화적이지 않음
현재는 envelope를 만들긴 하는데,
follow-up 요청인지 아닌지 구별하는 메타가 없어.

---

## 리팩터링 방향

## 1단계: 상태를 구조체로 분리
추천 파일:
- `src/jarvis/core/followup/state.py`

### 제안 데이터 구조
```python
from dataclasses import dataclass, field
from collections import deque
from typing import Optional
import time

@dataclass
class FollowupItem:
    text: str
    received_at: float
    route_candidate: str | None = None
    request_id: str | None = None
    trace_id: str | None = None

@dataclass
class FollowupState:
    open: bool = False
    phase: str = "closed"   # speaking | post_speaking | closed
    opened_at: float | None = None
    deadline_at: float | None = None
    speech_pause_logged: bool = False
    queue: deque[FollowupItem] = field(default_factory=deque)
```
```

이렇게 하면 지금의 암묵 상태를 명시 상태로 바꿀 수 있어.

---

## 2단계: 상태 전이 함수를 분리
추천 파일:
- `src/jarvis/core/followup/manager.py`

### 추천 함수
```python
def open_on_speaking_start(state, now, timeout_seconds): ...
def move_to_post_speaking(state, now, timeout_seconds): ...
def close_window(state): ...
def queue_followup(state, text, now, route_candidate=None): ...
def pop_next_followup(state): ...
def is_window_active(state, now): ...
def is_deadline_expired(state, now): ...
```

이렇게 하면 `main.py`의 조건문이 훨씬 짧아져.

---

## 3단계: `main.py`에서 직접 다루는 값 줄이기
현재 `main.py` 안의 이 값들:
- `followup_deadline_ts`
- `speech_pause_logged`
- `pending_followups`

이걸 `FollowupState` 하나로 감싸는 걸 목표로 해.

예:
```python
followup_state = FollowupState()
```

그리고 이후:
```python
queue_followup(followup_state, text, time.time())
```

처럼 쓰면 돼.

---

## 4단계: route candidate 추가
간단 키워드 기반 route hint를 queue 적재 시점에 미리 붙이는 게 좋아.

### 추천 함수
```python
def infer_route_candidate(text: str) -> str | None:
    if any(k in text for k in ("날씨", "알람", "리마인더", "시간", "요일", "날짜")):
        return "personal_service"
    if any(k in text for k in ("어항", "수조", "몇 도", "ph", "염도")):
        return "aqua_dcs"
    if any(k in text for k in ("불", "조명", "에어컨", "커튼", "블라인드")):
        return "home_iot"
    return None
```

이건 OpenClaw가 최종 해석하기 전 단계의 **힌트**야.

---

## 5단계: OpenClaw envelope 메타 확장
현재 `build_voice_request(...)` 이후 envelope에 follow-up 메타를 더 붙이는 게 좋아.

예:
```python
envelope["payload"]["context"]["followup_window_open"] = followup_state.open
envelope["payload"]["context"]["followup_phase"] = followup_state.phase
envelope["payload"]["context"]["queued"] = True
envelope["payload"]["context"]["route_candidate"] = item.route_candidate
```

그러면 OpenClaw hook transform에서 이 요청이 follow-up인지 알 수 있어.

---

## 6단계: unsupported fallback 통일
지금 fallback 문구가 여러 군데 흩어질 수 있으니,
Jarvis 쪽에도 기본 문구 helper 하나 두는 게 좋아.

예:
```python
def unsupported_followup_response() -> str:
    return "그건 아직 구현 안 됐어."
```

또는 domain별로:
- Personal_Service 미구현
- Aqua-DCS 미구현
- Home_IOT 미구현

이런 식으로 나눌 수 있어.

---

## 실제 `main.py` 수정 초안

## 현재
`main.py` 안에서 직접 쓰는 값:
```python
followup_deadline_ts: float | None = None
speech_pause_logged = False
pending_followups: deque[str] = deque()
```

## 초안 목표
```python
from jarvis.core.followup.state import FollowupState, FollowupItem
from jarvis.core.followup.manager import (
    queue_followup,
    pop_next_followup,
    close_window,
    move_to_post_speaking,
    is_deadline_expired,
)

followup_state = FollowupState()
```

그리고 발화 중 입력 처리 부분을:
```python
if text:
    queue_followup(
        followup_state,
        text=text,
        now=time.time(),
        route_candidate=infer_route_candidate(text),
    )
```

이런 식으로 바꾸는 거야.

---

## 추천 실제 수정 순서

### Step 1
새 파일 추가:
- `src/jarvis/core/followup/__init__.py`
- `src/jarvis/core/followup/state.py`
- `src/jarvis/core/followup/manager.py`

### Step 2
`main.py`에서 follow-up 관련 값만 구조체로 교체

### Step 3
기존 동작과 완전히 같게 유지한 상태로 smoke test

### Step 4
그 다음 routeCandidate / envelope metadata 추가

### Step 5
Aqua-DCS 연속 질의 대응 강화

---

## 회귀 테스트 체크리스트
리팩터링 후 꼭 확인할 것:

1. wakeword 동작 유지
2. wakeword 후 greet 유지
3. 단일 질문 처리 유지
4. Pepper 발화 중 barge-in queue 적재 유지
5. 발화 종료 후 queued follow-up 처리 유지
6. 5초 timeout 유지
7. OpenClaw handoff 유지
8. skip wakeword dev 모드 유지

---

## 내가 보는 1차 안전 수정 범위
가장 안전한 범위는 여기까지야:
- FollowupState 구조체 도입
- queue helper 함수 도입
- `main.py` follow-up 블록만 정리

아직 건드리지 말 것:
- wakeword 엔진
- STT 엔진 내부 구현
- TTS 엔진 내부 구현
- domain dispatcher 대규모 변경

---

## 한 줄 요약
지금 follow-up window는 이미 돌아가고 있어.
그래서 새로 만드는 게 아니라,
**`main.py`에 엉켜 있는 follow-up 상태/큐 로직을 별도 모듈로 빼서
안정적으로 확장 가능한 구조로 정리하는 게 1차 목표**야.
