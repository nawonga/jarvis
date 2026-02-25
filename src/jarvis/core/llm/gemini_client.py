"""Gemini client (Google AI Studio / Gemini Developer API).

Local-first policy:
- Use Gemini only when local routing cannot handle the request.
- Keep prompts short and deterministic.

Docs:
- https://ai.google.dev/
"""

from __future__ import annotations

import json
import os
import urllib.request
import urllib.error
from dataclasses import dataclass


@dataclass(frozen=True)
class GeminiConfig:
    # Use a model name that is available in v1beta ListModels for most accounts.
    # (Some accounts may not have access to older 1.5 model aliases.)
    model: str = "gemini-flash-latest"
    timeout_seconds: float = 20.0
    max_output_tokens: int = 256


class GeminiClient:
    def __init__(self, cfg: GeminiConfig):
        self.cfg = cfg

    def generate(self, user_text: str, system_prompt: str) -> str:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY env var is required (Google AI Studio API key). "
                "Put it in ~/.config/jarvis/secrets.env"
            )

        model = self.cfg.model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={api_key}"
        )

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": f"{system_prompt}\n\n사용자 질문: {user_text}"}
                    ],
                }
            ],
            "generationConfig": {
                "maxOutputTokens": int(self.cfg.max_output_tokens),
                "temperature": 0.4,
            },
        }

        req = urllib.request.Request(
            url=url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.cfg.timeout_seconds) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")
            raise RuntimeError(
                f"Gemini HTTPError: {e.code} {e.reason}: {detail}\n"
                "Tip: call ListModels to see available models for this API key."
            ) from e
        except Exception as e:
            raise RuntimeError(f"Gemini request failed: {e}") from e

        data = json.loads(body)
        # Response shape: candidates[0].content.parts[0].text
        try:
            return (
                data["candidates"][0]["content"]["parts"][0]["text"].strip()
            )
        except Exception:
            # Fallback: return raw json for debugging
            return json.dumps(data, ensure_ascii=False)


DEFAULT_SYSTEM_PROMPT_KO = (
    "너는 라즈베리파이에서 실행되는 로컬 음성비서 '페퍼'야. "
    "짧고 정확하게 한국어로 대답해. "
    "반드시 답을 2~3문장으로 완결되게 작성해(중간에서 끊지 마). "
    "실시간 인터넷/외부 API(예: 현재 날씨 조회)는 기본으로 접근할 수 없다고 가정해. "
    "그런 질문을 받으면 '지금은 실시간 조회는 못 한다'고 말하고, 대신 일반적인 설명/방법을 제시해. "
    "기기 제어/센서 조회는 아직 연결 전이라면 그 사실을 말하고, "
    "필요하면 사용자가 무엇을 원하는지 한 가지 질문으로 되물어봐."
)
