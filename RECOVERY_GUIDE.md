# Recovery Guide

세션이 끊기거나 장비를 재부팅한 뒤 **2분 안에 Jarvis를 다시 띄우기 위한 최소 복구 문서**입니다.

---

## 1) 필수 정보(현재 repo 기준)

- Python: **3.11+** (see `pyproject.toml` → `requires-python = ">=3.11"`)
- venv: `.venv`
- 프로젝트 루트: `/home/nawonga/Projects/jarvis`

### 오디오
- 입력(마이크) 기본값: `plughw:CARD=USB,DEV=0` (see `config/settings.yaml`)
- 출력(재생) 기본값: `default:CARD=USB` (PipeWire에서 hw/plughw busy 회피 목적)

### Wakeword
- Porcupine access key: `PV_ACCESS_KEY`
- secrets fallback 파일: `~/.config/jarvis/secrets.env`
  - 예: `PV_ACCESS_KEY=...`

### 옵션: Gemini
- secrets: `~/.config/jarvis/secrets.env` 에 `GEMINI_API_KEY=...`
- 설정: `config/settings.yaml` 의 `gemini.enabled: true`

---

## 2) 빠른 실행 절차

```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate

# wakeword 포함 실행 (PV_ACCESS_KEY 필요)
PYTHONPATH=src python -m jarvis.main
```

### wakeword 없이(dev)

```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate

JARVIS_SKIP_WAKEWORD=1 PYTHONPATH=src python -m jarvis.main
```

---

## 3) 스모크 테스트

### Wakeword

```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate
./scripts/wakeword_smoke_test.sh
```

### STT (record → transcribe)
로컬 셋업/검증 절차는 `README_LOCAL_SETUP.md`의 **STT smoke test** 섹션을 따릅니다.

### Gemini

```bash
cd /home/nawonga/Projects/jarvis
source .venv/bin/activate
./scripts/gemini_smoke_test.sh
```

---

## 4) 자주 겪는 복구 이슈

### (1) `PV_ACCESS_KEY` 누락
- 증상: Porcupine init 실패
- 해결: shell에 export하거나 `~/.config/jarvis/secrets.env`에 저장

### (2) 오디오 device busy
- 증상: `aplay: audio open error: Device or resource busy`
- 원인: PipeWire/ALSA 디바이스 점유 충돌
- 해결:
  - 재생은 `pw-play` 우선(코드가 이를 선택하도록 구성)
  - wakeword 스트림이 마이크를 점유한 채로 STT 녹음(arecord)을 시작하지 않도록
    `src/jarvis/main.py` 흐름 유지(감지 후 `wake.stop()` 호출)
