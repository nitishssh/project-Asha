from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.api_core import exceptions as gexc

from backend.main import app
from backend.routers.voice import get_transcriber
from backend.services.transcriber import GoogleTranscriber, configured_languages, google_configured
from backend.tests.test_voice_capture import _build_valid_wav

WAV = _build_valid_wav(b"\x00\x01" * 16_000)


class FakeSpeechClient:
    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def recognize(self, **request):
        self.calls.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def result(text, confidence, language="ml-in"):
    return SimpleNamespace(
        alternatives=[SimpleNamespace(transcript=text, confidence=confidence)],
        language_code=language,
    )


@pytest.fixture
def speech():
    def install(outcome):
        fake = FakeSpeechClient(outcome)
        app.dependency_overrides[get_transcriber] = lambda: GoogleTranscriber(client=fake)
        return fake

    yield install
    app.dependency_overrides.pop(get_transcriber, None)


def capture(audio=WAV):
    with TestClient(app) as client:
        return client.post(
            "/api/v1/voice/capture",
            data={"input_mode": "voice"},
            files={"audio_file": ("ptt.wav", audio, "audio/wav")},
        )


def test_recording_is_transcribed_in_malayalam_with_english_terms(speech):
    fake = speech(SimpleNamespace(results=[
        result("കുഞ്ഞിന്റെ ഭാരം", 0.91),
        result("2.8 kg ആണ്", 0.84),
    ]))

    response = capture()

    assert response.status_code == 200
    body = response.json()
    assert body["utterance"] == "കുഞ്ഞിന്റെ ഭാരം 2.8 kg ആണ്"
    assert body["transcriber"] == "google"
    assert body["confidence"] == 0.84
    assert body["language_code"] == "ml-in"
    assert body["simulation_only"] is True

    request = fake.calls[0]
    assert request["config"].language_code == "ml-IN"
    assert list(request["config"].alternative_language_codes) == ["en-IN"]
    assert request["config"].sample_rate_hertz == 16_000
    assert request["audio"].content == WAV
    assert request["timeout"] == 15.0


@pytest.mark.parametrize("outcome, status, error", [
    (gexc.DeadlineExceeded("slow"), 504, "asr_timeout"),
    (gexc.InvalidArgument("too long"), 502, "asr_error_400"),
    (gexc.ServiceUnavailable("down"), 502, "asr_error_503"),
    (SimpleNamespace(results=[]), 422, "no_speech_detected"),
    (SimpleNamespace(results=[result("   ", 0.2)]), 422, "no_speech_detected"),
])
def test_asr_failures_send_the_asha_to_typed_input(speech, outcome, status, error):
    speech(outcome)

    response = capture()

    assert response.status_code == status
    detail = response.json()["detail"]
    assert detail["error"] == error
    assert detail["recovery"] == "switch_to_typed_fallback"
    assert detail["preserve_visit_state"] is True


def test_invalid_audio_is_rejected_before_calling_google(speech):
    fake = speech(SimpleNamespace(results=[]))

    response = capture(b"#!AMR\n\x00\x01")

    assert response.status_code == 422
    assert fake.calls == []


def test_asr_selection(monkeypatch, tmp_path):
    credentials = tmp_path / "sa.json"
    credentials.write_text("{}")
    for name in ("ASHA_ASR", "GOOGLE_APPLICATION_CREDENTIALS"):
        monkeypatch.delenv(name, raising=False)
    assert google_configured() is False
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "missing.json"))
    assert google_configured() is False

    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(credentials))
    assert google_configured() is True

    monkeypatch.setenv("ASHA_ASR", "none")
    assert google_configured() is False


def test_indian_language_configuration_is_selectable(monkeypatch):
    monkeypatch.setenv("ASHA_PRIMARY_LANGUAGE", "hi-IN")
    monkeypatch.setenv("ASHA_ALTERNATIVE_LANGUAGES", "en-IN,ta-IN")
    assert configured_languages() == ("hi-IN", ["en-IN", "ta-IN"])


def test_unknown_language_configuration_is_rejected(monkeypatch):
    monkeypatch.setenv("ASHA_PRIMARY_LANGUAGE", "fr-FR")
    with pytest.raises(ValueError, match="Unsupported Indian primary language"):
        configured_languages()


def test_broken_credentials_return_typed_fallback(monkeypatch):
    import backend.routers.voice as voice

    def broken():
        raise ValueError("credentials file is not valid JSON")

    monkeypatch.setenv("ASHA_ASR", "google")
    monkeypatch.setattr(voice, "_google_transcriber", broken)

    response = capture()

    assert response.status_code == 503
    assert response.json()["detail"]["recovery"] == "switch_to_typed_fallback"
