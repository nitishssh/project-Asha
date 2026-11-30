"""Speech-to-text for push-to-talk recordings (Google Cloud Speech-to-Text v1).

Recordings are validated LINEAR16 16 kHz mono WAV files of up to about a minute,
so the synchronous recognize call is enough. Malayalam is the primary language,
with Indian English for the medical terms ASHAs mix in.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PRIMARY_LANGUAGE = "ml-IN"
ALTERNATIVE_LANGUAGES = ["en-IN"]
TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class Transcript:
    text: str
    confidence: float | None
    language_code: str | None


class TranscriptionError(Exception):
    def __init__(self, reason: str, timed_out: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.timed_out = timed_out


class GoogleTranscriber:
    name = "google"

    def __init__(self, client=None) -> None:
        if client is None:
            from google.cloud import speech

            client = speech.SpeechClient()
        self.client = client

    def transcribe(self, wav_bytes: bytes) -> Transcript:
        from google.api_core import exceptions as gexc
        from google.cloud import speech

        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16_000,
            audio_channel_count=1,
            language_code=PRIMARY_LANGUAGE,
            alternative_language_codes=ALTERNATIVE_LANGUAGES,
            enable_automatic_punctuation=True,
        )
        try:
            response = self.client.recognize(
                config=config,
                audio=speech.RecognitionAudio(content=wav_bytes),
                timeout=TIMEOUT_SECONDS,
            )
        except gexc.DeadlineExceeded as exc:
            raise TranscriptionError("asr_timeout", timed_out=True) from exc
        except gexc.GoogleAPICallError as exc:
            raise TranscriptionError(f"asr_error_{int(exc.code) if exc.code else 'unknown'}") from exc

        pieces, confidences, language = [], [], None
        for result in response.results:
            if not result.alternatives:
                continue
            best = result.alternatives[0]
            if best.transcript.strip():
                pieces.append(best.transcript.strip())
                confidences.append(best.confidence)
            language = language or result.language_code or None

        text = " ".join(pieces)
        if not text:
            raise TranscriptionError("no_speech_detected")
        confidence = round(min(confidences), 3) if confidences else None
        return Transcript(text=text, confidence=confidence, language_code=language)


def google_configured() -> bool:
    mode = os.getenv("ASHA_ASR", "").strip().lower()
    if mode in {"google", "none"}:
        return mode == "google"
    credentials = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    return bool(credentials) and Path(credentials).is_file()
