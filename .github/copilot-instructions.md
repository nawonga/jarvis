# Jarvis Copilot Instructions

**Pepper Potts** is a Korean-language voice-activated home assistant orchestrator that integrates with aqua-dcs (a marine aquarium DCS). This document guides AI coding agents in being productive within this codebase.

## Architecture Overview

Jarvis follows a **strict separation of concerns**:

- **Jarvis** = Human interface layer + orchestrator (voice input → intent → domain execution → TTS output)
- **aqua-dcs** = Dedicated facility control system (sensors, actuators, safety logic via ESD)
- **Communication**: REST API contracts only; no direct GPIO/sensor access

### Core Components

1. **[core/speech/](src/jarvis/core/speech/)** - Audio I/O engine (TTS/STT/wake-word)
   - `wakeword/engine.py`: Porcupine wake-word detection ("페퍼")
   - `tts.py`: Piper text-to-speech (Korean models)
   - `stt.py`: Faster-Whisper speech-to-text transcription

2. **[core/intent/](src/jarvis/core/intent/)** - Intent parsing & routing (TODO: Gemini integration)

3. **[core/router/](src/jarvis/core/router/)** - Routes parsed intent to domain handlers

4. **[domains/](src/jarvis/domains/)** - Feature domains with action executors
   - `aqua_dcs/`: Aquarium control (via REST to aqua-dcs)
   - `home_iot/`: Smart home integration
   - `info/`: Information retrieval (weather, news, stocks)
   - `personal_device/`: Apple FindMy integration

5. **[policies/](src/jarvis/policies/)** - Safety/permission/rate-limit enforcement
   - `safety.py`: Blocks control requests during aqua-dcs WARN/ERROR states
   - `rate_limit.py`: Prevents command flooding
   - `permissions.py`: User-based access control

6. **[storage/](src/jarvis/storage/)** - Command audit trail
   - SQLite command logs: `text`, `intent`, `domain`, `status`, `result_summary`, `user`, `ts_utc`

7. **[config/](src/jarvis/config/)** - YAML-based runtime settings (single source of truth for paths)

## Critical Operating Rules

### Hard Stops (Never Violate)

- **Never directly control GPIO**, sensors, or actuators (relay to aqua-dcs)
- **Never bypass aqua-dcs safety logic** (ESD = Fail-Safe Decision)
- **Never block runtime paths** with long AI calls (parse/route must be fast)

### Control Request Protocol

When Jarvis initiates aqua-dcs control:
1. Validate safety state (not in WARN/ERROR)
2. Apply rate-limit policy
3. Check user permissions
4. Send request with: `user`, `reason`, `timestamp`
5. Log result to `command_logs` table

**Example** (from [main.py](src/jarvis/main.py#L30)):
```python
# TODO: Gem intent parser + router + aqua_dcs domain handler with embedded safety checks
```

### Command Audit Requirement

All executed commands must be logged with:
- **text**: Original speech transcription
- **intent**: Parsed intent label
- **domain**: Target domain handler
- **status**: "APPROVED", "REJECTED", "FAILED"
- **result_summary**: Human-readable outcome or denial reason

## Project-Specific Patterns

### Config-Driven Paths

All runtime paths resolve under `data/` and are loaded from `config/settings.yaml` (no hardcoding).

```python
# [config/loader.py]
settings = load_settings()
db_path = settings.paths.db_path       # "data/db/jarvis.db"
logs_dir = settings.paths.logs_dir     # "data/logs"
cache_dir = settings.paths.cache_dir   # "data/cache"
```

### Frozen Dataclasses for Config

Use `@dataclass(frozen=True)` for all config holders (immutable after load):

```python
@dataclass(frozen=True)
class WakewordEngineSettings:
    provider: str = "porcupine"
    keyword_path: Path = Path("config/wakeword/pepper.ppn")
    sensitivity: float = 0.6
```

### Domain Action Pattern

Domains define actions that execute control/query logic:

```
domains/aqua_dcs/
  __init__.py
  actions.py          # Action executors
  actions/
    turn_on_heater.py # Individual action handler
```

### SQLite Session Context Manager

Storage uses explicit session management:

```python
# [storage/sqlite.py]
@contextmanager
def session(self) -> Iterable[sqlite3.Connection]:
    conn = self.connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
```

## Integration Points

### aqua-dcs REST API

Base URL from config: `integrations.aqua_dcs.base_url` (e.g., `http://jm-pi:8000`)

Jarvis clients should:
1. Reference [clients/aqua_dcs_client.py](src/jarvis/clients/aqua_dcs_client.py) (currently empty; expand as needed)
2. Handle HTTP errors gracefully
3. Include `reason` and `user` in request body for control operations
4. Log denial/failure to audit table

### External Services

- **Weather/News/Stocks**: [clients/](src/jarvis/clients/) (weather_client.py, news_client.py, stock_client.py)
- **Apple FindMy**: [clients/apple_findmy_client.py](src/jarvis/clients/apple_findmy_client.py) (for locate devices)

## Development Workflow

### MVP Flow (from [main.py](src/jarvis/main.py))

```
1. Boot: Load config, init storage, start engines
2. Wake word: Listen for "페퍼" (Porcupine)
3. Greet: TTS response
4. Record: 5-second audio capture
5. Transcribe: Whisper → Korean text
6. [TODO] Intent parse → Router → Domain handler → TTS response
```

### Testing Paths

- No pytest config yet; new test structure should align with pytest discovery (`test_*.py` or `*_test.py`)
- Command logging enables integration testing via audit trail inspection

### Configuration

- Edit `config/settings.yaml` for runtime behavior (devices, sensitivity, API endpoints)
- Audio device names must match system config (e.g., `plughw:CARD=USB,DEV=0` for USB audio card)

## Key Files to Understand First

1. [OPERATING_RULES.md](OPERATING_RULES.md) - Constitutional rules (safety, boundaries)
2. [main.py](src/jarvis/main.py) - Entry point + MVP flow
3. [config/loader.py](src/jarvis/config/loader.py) - Path resolution rules
4. [storage/models.py](src/jarvis/storage/models.py) - Audit schema
5. [policies/](src/jarvis/policies/) - Safety/rate-limit/permission logic
6. [../aqua-dcs/OPERATING_RULES.md](../aqua-dcs/OPERATING_RULES.md) - Critical for understanding constraints

## Red Flags & Prevention

| Issue | Prevention |
|-------|-----------|
| Hardcoded paths | Use `settings.paths.*`; verify in config/loader.py |
| Direct GPIO access | All actuators go through aqua-dcs REST API |
| Blocking AI calls in runtime | Parse/intent/route must be non-blocking; defer heavy work to jobs/ |
| Missing audit entries | Every command must log to `command_logs` table |
| Ignored safety policy | Check `policies/safety.py` before aqua_dcs domain actions |
| No rate-limiting | Control requests must pass `policies/rate_limit.py` checks |

---

**Language**: Python 3.11+  
**Dependencies**: PyYAML, pvporcupine, faster-whisper, piper, pyaudio  
**Code Style**: Ruff (line length 100)
