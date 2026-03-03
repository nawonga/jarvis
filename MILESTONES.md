# Jarvis (Pepper Potts) — Milestones

이 문서는 **세션이 끊기거나 새 세션에서 다시 작업을 이어갈 때** 빠르게 맥락을 복구하기 위한 마일스톤 로그입니다.

규칙:
- 마일스톤마다 **목표 / 결과 / 변경 파일 / 실행 방법 / 트러블슈팅**을 기록합니다.

---

## M1 — 로컬 음성 파이프라인 MVP (Wakeword → TTS → Record → STT)

### 목표
- Raspberry Pi(aarch64)에서 **클라우드 없이** 음성 파이프라인을 최소 단위로 동작시키기
- 웨이크워드: Porcupine
- TTS: Piper(고품질 한국 여성 음성)
- STT: faster-whisper 로컬

### HW/OS
- Raspberry Pi (aarch64)
- Jabra SPEAK 510 USB mic/speaker
- ALSA device: `plughw:CARD=USB,DEV=0`
- PipeWire 설치됨

---

### 결과(성공 기준)
- 한국어 여성 음성 TTS가 깨지지 않고 정상 발음으로 재생됨
- `faster-whisper`로 로컬 STT가 텍스트를 생성함
- 웨이크워드 **"헤이페퍼"** 감지 시 TTS 응답이 재생됨

---

## 1) TTS (Piper) — 한국어 고품질 음성 고정

### 문제
- 기존 Piper 한국어 모델(`piper-kss-korean`)은 WAV 생성/재생은 되지만 **발음이 외계어처럼 깨짐**

### 해결
- HuggingFace `csukuangfj/vits-mimic3-ko_KO-kss_low` ONNX 모델을 사용
- 레포의 `*.onnx.json`은 Piper voice config가 아니라 학습용 config라 그대로 쓰면 Piper가 크래시
- `tokens.txt`로부터 Piper가 이해하는 `phoneme_id_map`을 생성하여
  `ko_KO-kss_low.piper.json`을 만들어 Piper 1.2.0에서 정상 합성되도록 구성

### 관련 파일
- 모델: `data/models/piper/bakeoff/ko_KO-kss_low.onnx`
- Piper voice config(생성본): `data/models/piper/bakeoff/ko_KO-kss_low.piper.json`
- 설정 반영: `config/settings.yaml` (`tts_engine.provider: piper`)

### TTS 단독 테스트
```bash
cd /home/nawonga/Projects/jarvis
TEXT="페퍼입니다. 무엇을 도와드릴까요?"

printf "%s" "$TEXT" | ./bin/piper \
  --model data/models/piper/bakeoff/ko_KO-kss_low.onnx \
  --config data/models/piper/bakeoff/ko_KO-kss_low.piper.json \
  --output_file data/cache/tts_test.wav

aplay -D plughw:CARD=USB,DEV=0 data/cache/tts_test.wav
```

---

## 2) STT (faster-whisper) — 로컬 설치/검증

### 이슈
- 처음에는 `faster_whisper` 모듈 미설치로 STT 실패
- PyAudio 빌드에 `portaudio.h` 필요

### 해결
```bash
sudo apt-get update -y
sudo apt-get install -y portaudio19-dev python3-dev build-essential

cd /home/nawonga/Projects/jarvis
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip setuptools wheel
python -m pip install -e .
```

### STT 스모크 테스트
```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate

PYTHONPATH=src python - <<"PY"
from jarvis.config.loader import load_settings
from jarvis.core.speech.stt import SttConfig, SttEngine, record_wav

s = load_settings()
wav = s.paths.cache_dir / "stt_smoke.wav"
record_wav(wav, seconds=4, device=s.audio.input_device, rate=16000)

stt = SttEngine(SttConfig(
    model_size=s.stt_engine.model_size,
    device=s.stt_engine.device,
    compute_type=s.stt_engine.compute_type,
    language=s.stt_engine.language,
))
stt.start()
print(stt.transcribe_wav(wav))
PY
```

---

## 3) Wakeword (Porcupine) — "헤이페퍼" 감지 + 반응

### 3-1. 키워드(.ppn) 파일
- 이미 repo에 존재:
  - `config/wakeword/hey_pepper_ko.ppn`

### 3-2. 언어 모델(.pv) 매칭 이슈
- 에러:
  - `Keyword file (.ppn) and model file (.pv) should belong to the same language`
- 해결:
  - 한국어 Porcupine 모델 파일 `porcupine_params_ko.pv` 다운로드 후 사용
  - 저장 위치: `config/wakeword/porcupine_params_ko.pv`

### 3-3. PV_ACCESS_KEY 전달 문제
- 셸/프로세스 환경에 PV_ACCESS_KEY가 없어서 실패하는 케이스가 많음
- 해결: secrets 파일 fallback 로더 추가
  - `src/jarvis/config/secrets.py`
  - 기본 경로: `~/.config/jarvis/secrets.env`

secrets 파일 예시:
```bash
PV_ACCESS_KEY=YOUR_PICOVOICE_ACCESS_KEY
```

### 3-4. 마이크 장치 문제(PipeWire/ALSA)와 device busy
- 일부 테스트에서 마이크가 점유되어 `Device or resource busy` 발생
- 해결:
  - Wakeword loop에서 예외가 나도 `stop()`이 호출되도록 정리

### 관련 설정
`config/settings.yaml`:
```yaml
assistant:
  wake_word: "헤이페퍼"

wakeword_engine:
  provider: "porcupine"
  keyword_path: "config/wakeword/hey_pepper_ko.ppn"
  model_path: "config/wakeword/porcupine_params_ko.pv"
  device_index: 1
  sensitivity: 0.6
```

### 웨이크워드 단독 스모크 테스트
스크립트:
- `scripts/wakeword_smoke_test.sh`

실행:
```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate
./scripts/wakeword_smoke_test.sh
```

성공 로그:
- `[wakeword_smoke_test] waiting for wake word: 헤이페퍼`
- “헤이페퍼”라고 말하면 `detected!` 출력 + TTS 응답 재생

---

## 4) main.py 실행 모드

### 개발 모드(웨이크워드 없이)
```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate
JARVIS_SKIP_WAKEWORD=1 PYTHONPATH=src python -m jarvis.main
```

### 웨이크워드 포함 모드
```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate
PYTHONPATH=src python -m jarvis.main
```

---

## 변경 파일 목록(참고)
- `config/settings.yaml`
- `src/jarvis/core/speech/tts.py` (기존 구성 유지 + 설정 반영)
- `src/jarvis/core/speech/stt.py`
- `src/jarvis/core/wakeword/engine.py`
- `src/jarvis/config/loader.py`
- `src/jarvis/config/secrets.py`
- `scripts/wakeword_smoke_test.sh`
- `README_LOCAL_SETUP.md`

---

## 다음 마일스톤 후보
- M2: 웨이크워드 감지 후 **대기 루프/상태머신** 안정화 (감지→응답→녹음→STT→(intent)→응답→대기)
- M3: Intent routing + 도메인 실행(home_iot / aqua_dcs) + 안전 정책 적용

---

## M2 — 대화 루프(반복) + 로컬 Intent/Router 뼈대

### 목표
- 1회성 스크립트가 아니라 **반복 대기 루프**로 동작
- wake → greet → record → STT → intent → respond → 다시 wake

### 구현 요약
- `src/jarvis/main.py`
  - 무한 루프 형태로 변경
  - wakeword(Porcupine/pvrecorder)가 점유하는 마이크와 STT 녹음(arecord)이 충돌하지 않도록,
    **웨이크 감지 후 wakeword stream을 stop()하고 arecord로 녹음**하는 구조로 조정
- `src/jarvis/core/intent/parser.py`
  - 로컬 rule-based intent 파서 추가
  - STT 오인식 보정(예: "아쿠아" → "아컸") 같은 최소 정규화 포함
- `src/jarvis/core/router/dispatcher.py`
  - intent 결과에 따라 도메인 stub 응답을 반환
  - unknown일 때 fallback: "'도움'이라고 말하면 가능한 기능을 안내"

### 검증 로그(예시)
- 연속 호출 가능 확인됨:
  - `Waiting for wake word: 헤이페퍼`
  - `Wake word detected`
  - `Recording 5s ...`
  - `STT text: ...`
  - `Intent: domain=... action=...`
  - 다시 `Waiting for wake word: 헤이페퍼`

### 남은 과제
- aqua_dcs/home_iot 실제 도메인 액션 구현 및 라우팅 연결
- 대화형 follow-up(슬롯 채우기), 타임아웃/취소, 잡음 환경에서의 안정성 개선

---

## M3 — Gemini (Google AI Studio) fallback Q/A

### 목표
- 로컬 intent로 처리 불가능한 질문(`unknown`)은 **Gemini로 자동 fallback**하여 답변

### 설계
- Local-first 유지:
  - home_iot / aqua_dcs 같은 결정적/안전한 도메인 제어는 로컬 라우팅
  - 그 외 일반 Q/A는 Gemini가 응답

### 구성 요소
- 설정: `config/settings.yaml`의 `gemini` 섹션
- 키: `~/.config/jarvis/secrets.env`에 `GEMINI_API_KEY=...`
- 클라이언트: `src/jarvis/core/llm/gemini_client.py`
- 스모크 테스트: `scripts/gemini_smoke_test.sh`

### 활성화 방법
1) `~/.config/jarvis/secrets.env`:
```bash
GEMINI_API_KEY=YOUR_GOOGLE_AI_STUDIO_KEY
```
2) `config/settings.yaml`:
```yaml
gemini:
  enabled: true
```

### 트러블슈팅: TTS가 중간에 죽는 경우 (aplay busy)
- 증상: `aplay: audio open error: Device or resource busy` 또는 `Unknown error 524`
- 원인: PipeWire가 ALSA 디바이스를 점유한 상태에서 `aplay`로 raw device를 열려고 함
- 해결: Jarvis TTS 재생을 `pw-play` 우선으로 전환(가능하면 PipeWire 경유 재생)

---

## M4 — 문서 체계 확립 + 정책 강제 적용 + 대화 세션/지연 개선

### 목표
- 프로젝트 최상위 문서 구조를 표준화(아키텍처/운영규칙/복구/로드맵)
- `OPERATING_RULES.md`의 요구사항을 실제 실행 경로에 반영:
  - safety / permissions / rate-limit 정책 강제 적용
  - command audit log(SQLite) 기록
- 웨이크워드 이후 연속 대화(세션 유지) 지원
- 체감 지연 감소(고정 녹음 시간 제거, Whisper 디코딩 튜닝)

### 결과(성공 기준)
- 루트 문서가 비어있지 않고(README 포함) 문서 허브 역할을 수행
- `jarvis.main`이 정책을 통과한 요청만 처리하고, 모든 요청이 `command_logs`에 기록됨
- 웨이크워드 1회 감지 후, 일정 시간 동안 wakeword 없이 연속 질의응답 가능
- 짧은 발화는 무음 감지로 녹음이 빨리 종료되어 STT로 즉시 넘어감

### 변경 파일(요약)
#### 문서/구조
- (신규) `ARCHITECTURE.md`, `ROADMAP.md`, `RECOVERY_GUIDE.md`
- (신규) `docs/` 및 하위 문서들
  - `docs/safety/policy_application.md`
  - `docs/setup/local_setup_rpi.md`
- (변경) `README.md` (문서 허브 + Quick Start)
- (변경) `README_LOCAL_SETUP.md` → docs로 이동 안내 인덱스 문서로 축소
- (변경) `CHANGELOG.md` 릴리즈 단위 포맷 정리

#### 정책/감사
- (신규/구현) `src/jarvis/policies/`
  - `decision.py` (PolicyDecision)
  - `permissions.py` (MVP: user 비어있지 않으면 통과)
  - `rate_limit.py` (프로세스 로컬 rate limiter)
  - `safety.py` (현재는 제어성 intent 기본 거부)
- (변경) `src/jarvis/main.py`
  - 정책 gate 적용 + SQLite audit log 기록

#### 대화 세션
- (변경) `src/jarvis/main.py`
  - 웨이크워드 감지 후 **세션 루프(record→STT→응답 반복)** 로 전환
  - 세션 종료:
    - 무발화 20초(`JARVIS_SESSION_TIMEOUT_SECONDS`, default=20)
    - "그만/종료/멈춰/스톱/중지/대기..." 등 종료 intent
- (변경) `src/jarvis/core/intent/parser.py`
  - exit 키워드 확장(멈춰/스톱/중지/대기 등)

#### 지연 개선(녹음/VAD + Whisper 튜닝)
- (변경) `src/jarvis/core/speech/stt.py`
  - `record_wav_vad()` 추가: 무음 감지 기반 녹음 종료(고정 5초 대기 제거)
  - Python 3.13 환경에서 `audioop`가 없어 순수 파이썬 RMS로 구현
  - faster-whisper `beam_size` 설정 지원
- (변경) `config/settings.yaml`
  - `stt_engine.model_size: base`
  - `stt_engine.beam_size: 1`
- (변경) `src/jarvis/config/loader.py` / `src/jarvis/main.py`
  - beam_size 설정 로드/전달

### 실행 방법
```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate

# 기본(wakeword)
PYTHONPATH=src python -m jarvis.main
```

개발 모드(웨이크워드 없이):
```bash
JARVIS_SKIP_WAKEWORD=1 PYTHONPATH=src python -m jarvis.main
```

### 트러블슈팅/노트
- Python 3.13: `audioop` 모듈 부재 → VAD RMS 계산은 순수 파이썬으로 구현
- STT 체감 속도는 (1) 고정 녹음 시간 제거(VAD) (2) beam_size=1로 개선 폭이 큼

---

## M5 — Google Cloud TTS 전환(Cloud Primary) + Wake 응답 캐시 검증

### 목표
- Pepper 기본 음성을 로컬 TTS에서 **Google Cloud TTS 우선**으로 전환
- 클라우드 장애/인증 실패 시 **로컬 Piper fallback** 유지
- wake 응답 지연 최소화를 위해 **사전 합성 캐시(wav) 재생** 도입

### 구현 요약
- `src/jarvis/core/speech/tts.py`
  - `GoogleCloudTtsEngine` / `GoogleCloudTtsConfig` 추가
  - `synthesize_to_wav`, `speak`, `speak_cached` 구현
- `src/jarvis/main.py`
  - provider=`google`일 때 Google primary + Piper fallback
  - 부팅 시 wake 응답 문구 prewarm(캐시 파일 생성)
  - wake 시 캐시 wav 우선 재생
- `src/jarvis/config/loader.py`
  - Google TTS 설정 로더 필드 추가
- `src/jarvis/config/secrets.py`
  - `GOOGLE_APPLICATION_CREDENTIALS` 미설정 시
    `~/.config/jarvis/gcp-tts-sa.json` 자동 fallback
- `config/settings.yaml`
  - `tts_engine.provider: "google"`
  - 기본 voice: `ko-KR-Wavenet-A`

### 런타임 검증 결과
- 단독 GCP TTS 합성 성공:
  - `data/cache/gcp_tts_manual_verify.wav`
- Jarvis 부팅 로그 확인:
  - `Google wake response cache ready: .../data/cache/wake_response_google.wav`

### 운영 노트
- 서비스 계정 JSON 권장 위치(깃 외부):
  - `/home/nawonga/.config/jarvis/gcp-tts-sa.json`
- 권한:
  - `chmod 600 /home/nawonga/.config/jarvis/gcp-tts-sa.json`
