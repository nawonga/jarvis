"""OpenClaw ingress client for Jarvis."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from jarvis.contracts.message import MessageEnvelope


@dataclass(frozen=True)
class OpenClawClientConfig:
    enabled: bool
    hook_url: str
    token: str
    timeout_seconds: float = 10.0


class OpenClawIngressClient:
    def __init__(self, config: OpenClawClientConfig) -> None:
        self.config = config

    def send_envelope(self, envelope: MessageEnvelope) -> dict[str, Any]:
        body_text = json.dumps(envelope.to_dict(), ensure_ascii=False)
        debug_dir = Path('/home/nawonga/Projects/jarvis/data/cache')
        try:
            debug_dir.mkdir(parents=True, exist_ok=True)
            (debug_dir / 'last_openclaw_post.json').write_text(body_text, encoding='utf-8')
        except Exception:
            pass

        body = body_text.encode('utf-8')
        req = Request(self.config.hook_url, data=body, method='POST')
        req.add_header('Authorization', f'Bearer {self.config.token}')
        req.add_header('Content-Type', 'application/json')

        with urlopen(req, timeout=self.config.timeout_seconds) as resp:
            raw = resp.read().decode('utf-8')
            try:
                (debug_dir / 'last_openclaw_response.json').write_text(raw or '', encoding='utf-8')
            except Exception:
                pass
            if not raw:
                return {'ok': True, 'status': resp.status}
            return json.loads(raw)
