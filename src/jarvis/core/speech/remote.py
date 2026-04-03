"""Remote response listener for Jarvis.
Allows external systems (OpenClaw) to send text to be spoken via TTS.
"""

from __future__ import annotations

import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jarvis.core.speech.tts import TtsEngine

SPEAKING_FLAG = Path('/tmp/jarvis_remote_speaking.flag')


def set_speaking(active: bool) -> None:
    try:
        if active:
            SPEAKING_FLAG.write_text('speaking', encoding='utf-8')
        else:
            SPEAKING_FLAG.unlink(missing_ok=True)
    except Exception:
        pass


class ResponseHandler(BaseHTTPRequestHandler):
    tts_engine: TtsEngine | None = None
    speech_queue: queue.Queue[str] | None = None

    def do_POST(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)

        try:
            data = json.loads(post_data.decode('utf-8'))
            text = data.get('text', '')

            if text and self.tts_engine and self.speech_queue is not None:
                self.speech_queue.put(str(text))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'ok': True, 'queued': True, 'queue_size': self.speech_queue.qsize()}).encode())
                self.wfile.flush()
            else:
                self.send_response(400)
                self.end_headers()
        except Exception as e:
            print(f"[Remote] Error: {e}")
            set_speaking(False)
            try:
                self.send_response(500)
                self.end_headers()
            except Exception:
                pass

    def log_message(self, format, *args):
        pass



def _speech_worker(tts_engine: TtsEngine, speech_queue: queue.Queue[str]) -> None:
    while True:
        text = speech_queue.get()
        try:
            print(f"[Remote] Speaking: {text}")
            set_speaking(True)
            tts_engine.speak(text)
        except Exception as e:
            print(f"[Remote] Speech worker error: {e}")
        finally:
            set_speaking(False)
            speech_queue.task_done()


def start_response_listener(tts_engine: TtsEngine, port: int = 5001):
    speech_queue: queue.Queue[str] = queue.Queue()
    ResponseHandler.tts_engine = tts_engine
    ResponseHandler.speech_queue = speech_queue
    server = HTTPServer(('0.0.0.0', port), ResponseHandler)

    worker = threading.Thread(target=_speech_worker, args=(tts_engine, speech_queue), daemon=True)
    worker.start()

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
