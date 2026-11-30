"""Speech-to-text for push-to-talk recordings (Google Cloud Speech-to-Text v1).

Recordings are validated LINEAR16 16 kHz mono WAV files of up to about a minute,
so the synchronous recognize call is enough. Malayalam is the primary language,
with Indian English for the medical terms ASHAs mix in.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

INDIAN_LANGUAGE_CODES = {
    "as-IN", "bn-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN",
    "or-IN", "pa-IN", "ta-IN", "te-IN", "ur-IN",
}
DEFAULT_PRIMARY_LANGUAGE = "ml-IN"
DEFAULT_ALTERNATIVE_LANGUAGES = ["en-IN"]
TIMEOUT_SECONDS = 15.0


def configured_languages() -> tuple[str, list[str]]:
    primary = os.getenv("ASHA_PRIMARY_LANGUAGE", DEFAULT_PRIMARY_LANGUAGE).strip() or DEFAULT_PRIMARY_LANGUAGE
    alternatives = [
        code.strip()
        for code in os.getenv("ASHA_ALTERNATIVE_LANGUAGES", "en-IN").split(",")
        if code.strip() and code.strip() != primary
    ]
    if primary not in INDIAN_LANGUAGE_CODES:
        raise ValueError(f"Unsupported Indian primary language: {primary}")
    if any(code != "en-IN" and code not in INDIAN_LANGUAGE_CODES for code in alternatives):
        raise ValueError("ASHA_ALTERNATIVE_LANGUAGES contains an unsupported language code")
    return primary, alternatives


@dataclass(frozen=True)
class Transcript:
    text: str
    confidence: float | None
    language_code: str | None


class Transcriber(Protocol):
    """Backend speech-to-text contract shared by cloud and local providers."""

    name: str

    def transcribe(self, wav_bytes: bytes) -> Transcript:
        ...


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

        primary_language, alternative_languages = configured_languages()

        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16_000,
            audio_channel_count=1,
            language_code=primary_language,
            alternative_language_codes=alternative_languages,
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


class WhisperTranscriber:
    """Optional local faster-whisper adapter with the same transcript contract."""

    name = "whisper"

    def __init__(self, model=None) -> None:
        if model is None:
            from faster_whisper import WhisperModel

            model = WhisperModel(
                os.getenv("ASHA_WHISPER_MODEL", "small"),
                device=os.getenv("ASHA_WHISPER_DEVICE", "auto"),
                compute_type=os.getenv("ASHA_WHISPER_COMPUTE_TYPE", "int8"),
            )
        self.model = model

    def transcribe(self, wav_bytes: bytes) -> Transcript:
        import io
        import av
        import numpy as np

        try:
            container = av.open(io.BytesIO(wav_bytes))
            frames = [frame.to_ndarray() for frame in container.decode(audio=0)]
            if not frames:
                raise TranscriptionError("no_speech_detected")
            audio = np.concatenate(frames, axis=1).flatten().astype(np.float32) / 32768.0
            segments, info = self.model.transcribe(
                audio,
                language=configured_languages()[0].split("-", 1)[0],
                vad_filter=True,
            )
            pieces = [segment.text.strip() for segment in segments if segment.text.strip()]
        except Exception as exc:
            raise TranscriptionError("asr_error_whisper") from exc
        text = " ".join(pieces)
        if not text:
            raise TranscriptionError("no_speech_detected")
        return Transcript(text=text, confidence=None, language_code=getattr(info, "language", None))


def google_configured() -> bool:
    mode = os.getenv("ASHA_ASR", "").strip().lower()
    if mode in {"google", "none"}:
        return mode == "google"
    credentials = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    return bool(credentials) and Path(credentials).is_file()


def whisper_configured() -> bool:
    return os.getenv("ASHA_ASR", "").strip().lower() == "whisper"
