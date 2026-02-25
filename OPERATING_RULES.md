# Jarvis Operating Rules

이 문서는 Jarvis 프로젝트의 **비협상 운영 규칙(헌법)**이다.
앞으로 모든 코드/구조/기능 제안은 이 문서를 최우선으로 따른다.

## 1) Jarvis가 절대 하지 않는 것 (Hard Stop)
- GPIO 직접 제어
- 센서 직접 읽기(특히 aqua-dcs의 센서/제어 경로 침범 금지)
- aqua-dcs의 안전 로직(ESD)을 대체하는 판단
- 런타임 경로에서의 장시간 블로킹 AI 호출

## 2) 역할 정의
- Jarvis = 사람 인터페이스 + 오케스트레이터
- aqua-dcs = 설비 제어 시스템(수조의 뇌와 손)
- Jarvis는 aqua-dcs를 “부품”이 아닌 “전문 시스템”으로 대하고 **API 계약**으로만 대화한다.

## 3) aqua-dcs 제어 요청 원칙
- Jarvis는 **요청자(requester)** 이다.
- 제어 실행은 aqua-dcs의 services/control 정책을 따른다.
- Jarvis는 제어 요청 시 반드시:
  - 요청자(user)
  - 사유(reason)
  - 요청 시각(ts)
  을 포함하고, 결과를 로그로 남긴다.

## 4) 안전 거부 조건 (보수적 동작)
- 위험 상태(예: aqua-dcs가 WARN/ERROR)에서는 제어 요청을 기본 거부
- 야간 시간대 제어 제한 가능
- 연속 제어 요청 rate limit (폭주 방지)

## 5) 음성 명령 처리 우선순위
1. 안전/긴급 알림(경고, 위험)
2. 제어(단, 안전 정책 통과 시)
3. 상태 조회
4. 정보 브리핑(날씨/뉴스/증시)

## 6) 데이터/코드 분리 규칙
- 실제 데이터는 전부 `data/`
  - DB: `data/db/`
  - logs: `data/logs/`
  - cache: `data/cache/`
- 코드는 전부 `src/`
- 경로는 하드코딩 금지, config에서 읽는다.

## 7) 감사/추적성
- 모든 명령은:
  - 원문(text)
  - intent
  - 실행 결과(status)
  - 거절 사유(있다면)
  를 남겨야 한다.
