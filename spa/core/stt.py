"""Speech-to-text for call recordings, behind one small interface.

Providers (STT_PROVIDER):
* ``fpt``: FPT.AI speech-to-text. The audio file is the request body, the key goes in the
  ``api_key`` header, the text comes back in ``hypotheses[0].utterance``. FPT's documentation
  presents it for short utterances and states no length limit: try it on a real 3-5 minute call
  before relying on it.
* ``openai_compatible``: ``POST {STT_BASE_URL}/audio/transcriptions`` (multipart ``file`` and
  ``model``, response ``{"text": ...}``), which OpenAI, Groq and self-hosted Whisper servers accept.
* ``none``: calls wait with "chưa cấu hình chuyển giọng nói" and are processed once one is set.

Recordings contain customers' voices and personal data: choose a provider whose data handling
the spa accepts (see README).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

import httpx

from spa.config import settings


class TranscriptionError(RuntimeError):
    pass


class Transcriber(Protocol):
    name: str

    def transcribe(self, path: Path) -> str: ...


_MEDIA = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".ogg": "audio/ogg"}


class FptTranscriber:
    name = "fpt"

    def __init__(self, api_key: str, url: str, client: httpx.Client | None = None):
        self.api_key, self.url = api_key, url
        self.client = client or httpx.Client(timeout=settings.STT_TIMEOUT_SECONDS)

    def transcribe(self, path: Path) -> str:
        try:
            response = self.client.post(self.url, content=path.read_bytes(), headers={"api_key": self.api_key})
        except httpx.HTTPError as exc:
            raise TranscriptionError(f"network: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise TranscriptionError(f"http {response.status_code}")
        body = response.json()
        status = body.get("status")
        if status == 1:  # "No voice"
            return ""
        if status != 0:
            raise TranscriptionError(f"status {status}: {body.get('message', '')}"[:200])
        return " ".join(h.get("utterance", "") for h in body.get("hypotheses") or []).strip()


class OpenAICompatibleTranscriber:
    name = "openai_compatible"

    def __init__(self, api_key: str, base_url: str, model: str, language: str, client: httpx.Client | None = None):
        self.api_key, self.base_url, self.model, self.language = api_key, base_url.rstrip("/"), model, language
        self.client = client or httpx.Client(timeout=settings.STT_TIMEOUT_SECONDS)

    def transcribe(self, path: Path) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        files = {"file": (path.name, path.read_bytes(), _MEDIA.get(path.suffix.lower(), "application/octet-stream"))}
        try:
            response = self.client.post(f"{self.base_url}/audio/transcriptions", headers=headers, files=files,
                                        data={"model": self.model, "language": self.language})
        except httpx.HTTPError as exc:
            raise TranscriptionError(f"network: {type(exc).__name__}") from exc
        if response.status_code >= 400:
            raise TranscriptionError(f"http {response.status_code}")
        return str(response.json().get("text", "")).strip()


_override: Transcriber | None = None
_override_set = False


def set_transcriber(transcriber: Transcriber | None) -> None:
    """Tests: force the transcriber returned by get_transcriber (None = not configured)."""
    global _override, _override_set
    _override, _override_set = transcriber, True


def reset_transcriber() -> None:
    global _override, _override_set
    _override, _override_set = None, False


_cached: tuple[tuple, Transcriber | None] | None = None


def get_transcriber() -> Transcriber | None:
    """The configured transcriber, built once (the job asks every pass) and rebuilt if settings change."""
    global _cached
    if _override_set:
        return _override
    key = (settings.STT_PROVIDER, settings.STT_API_KEY, settings.STT_URL, settings.STT_BASE_URL, settings.STT_MODEL,
           settings.STT_LANGUAGE)
    if _cached is None or _cached[0] != key:
        transcriber: Transcriber | None = None
        if settings.STT_PROVIDER == "fpt" and settings.STT_API_KEY:
            transcriber = FptTranscriber(settings.STT_API_KEY, settings.STT_URL)
        elif settings.STT_PROVIDER == "openai_compatible":
            transcriber = OpenAICompatibleTranscriber(settings.STT_API_KEY, settings.STT_BASE_URL, settings.STT_MODEL,
                                                      settings.STT_LANGUAGE)
        _cached = (key, transcriber)
    return _cached[1]
