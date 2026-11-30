from types import SimpleNamespace

import pytest

from backend.services.transcriber import TranscriptionError, WhisperTranscriber
from backend.tests.test_voice_capture import _build_valid_wav

WAV = _build_valid_wav(b"\x00\x01" * 16_000)


class FakeWhisperModel:
    def __init__(self, segments, info=None, error=None):
        self.segments = segments
        self.info = info or SimpleNamespace(language="ml")
        self.error = error
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        if self.error:
            raise self.error
        return iter(self.segments), self.info


def test_whisper_transcriber_matches_provider_contract():
    model = FakeWhisperModel([SimpleNamespace(text=" കുഞ്ഞിന്റെ ഭാരം "), SimpleNamespace(text="2.8 kg")])

    result = WhisperTranscriber(model=model).transcribe(WAV)

    assert result.text == "കുഞ്ഞിന്റെ ഭാരം 2.8 kg"
    assert result.confidence is None
    assert result.language_code == "ml"
    assert model.calls[0][1] == {"language": "ml", "vad_filter": True}


def test_whisper_transcriber_rejects_empty_audio_result():
    model = FakeWhisperModel([])

    with pytest.raises(TranscriptionError, match="no_speech_detected"):
        WhisperTranscriber(model=model).transcribe(WAV)


def test_whisper_transcriber_maps_provider_errors():
    model = FakeWhisperModel([], error=RuntimeError("model unavailable"))

    with pytest.raises(TranscriptionError, match="asr_error_whisper"):
        WhisperTranscriber(model=model).transcribe(WAV)
