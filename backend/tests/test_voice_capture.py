import json
from pathlib import Path
import struct
from fastapi.testclient import TestClient

from backend.main import app
from backend.services.asr_gate import compute_wer
from backend.services.audio_validator import MAX_UPLOAD_BYTES

BENCHMARK_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "asr_wer_benchmark.json"


def _build_valid_wav(pcm_bytes: bytes) -> bytes:
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm_bytes),
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        16_000,
        32_000,
        2,
        16,
        b"data",
        len(pcm_bytes),
    )
    return header + pcm_bytes


def test_asr_wer_benchmark_has_20_utterances_across_4_categories():
    data = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    utterances = data["utterances"]
    assert len(utterances) == 20

    counts: dict[str, int] = {}
    for u in utterances:
        counts[u["category"]] = counts.get(u["category"], 0) + 1
    assert counts == {
        "name": 5,
        "measurement": 5,
        "medical_term": 5,
        "code_switch": 5,
    }


def test_compute_wer_exact_and_fractional():
    assert compute_wer("BP 140 by 90", "BP 140 by 90") == 0.0
    assert compute_wer("BP 140 by 90", "BP 140 by 18") == 0.25


def test_asr_gate_endpoint_and_force_fallback(monkeypatch):
    with TestClient(app) as client:
        ok_res = client.get("/api/v1/voice/asr-gate?wer_override=0.12")
        assert ok_res.status_code == 200
        assert ok_res.json()["simulation_only"] is True
        assert ok_res.json()["mode"] == "voice"

        high_res = client.get("/api/v1/voice/asr-gate?wer_override=0.18")
        assert high_res.status_code == 200
        assert high_res.json()["mode"] == "typed_fallback"

        monkeypatch.setenv("ASHA_FORCE_TYPED_FALLBACK", "true")
        forced_res = client.get("/api/v1/voice/asr-gate?wer_override=0.05")
        assert forced_res.status_code == 200
        assert forced_res.json()["force_typed_fallback"] is True
        assert forced_res.json()["mode"] == "typed_fallback"


def test_voice_capture_wav_validation_typed_fallback_and_timeout(monkeypatch):
    monkeypatch.setenv("ASHA_ASR", "none")  # cover simulation mode even with Google credentials set
    valid_wav = _build_valid_wav(b"\x00\x01" * 16_000)
    oversized_wav = b"\x00" * (MAX_UPLOAD_BYTES + 1)

    with TestClient(app) as client:
        # 1. Valid LINEAR16 WAV
        ok_res = client.post(
            "/api/v1/voice/capture",
            data={"input_mode": "voice"},
            files={"audio_file": ("ptt.wav", valid_wav, "audio/wav")},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["simulation_only"] is True
        assert ok_res.json()["wav_metadata"]["sample_rate_hz"] == 16_000

        # 2. AMR rejected with 422
        amr_res = client.post(
            "/api/v1/voice/capture",
            data={"input_mode": "voice"},
            files={"audio_file": ("ptt.amr", b"#!AMR\n\x00\x01", "audio/amr")},
        )
        assert amr_res.status_code == 422

        # 3. >2MB rejected with 413
        big_res = client.post(
            "/api/v1/voice/capture",
            data={"input_mode": "voice"},
            files={"audio_file": ("big.wav", oversized_wav, "audio/wav")},
        )
        assert big_res.status_code == 413

        # 4. Typed fallback
        typed_res = client.post(
            "/api/v1/voice/capture",
            data={
                "input_mode": "typed_fallback",
                "typed_utterance": "BP 140 by 90",
            },
        )
        assert typed_res.status_code == 200
        assert typed_res.json()["source"] == "typed"
        assert typed_res.json()["utterance"] == "BP 140 by 90"

        # 5. Timeout simulation -> 504 with state preservation recovery
        timeout_res = client.post(
            "/api/v1/voice/capture",
            data={"input_mode": "voice", "simulate_timeout": "true"},
        )
        assert timeout_res.status_code == 504
        detail = timeout_res.json()["detail"]
        assert detail["recovery"] == "switch_to_typed_fallback"
        assert detail["preserve_visit_state"] is True


def test_android_voice_capture_contract():
    voice_dir = (
        Path(__file__).resolve().parents[2]
        / "android"
        / "app"
        / "src"
        / "main"
        / "java"
        / "com"
        / "asha"
        / "voicecopilot"
        / "voice"
    )
    kt_files = list(voice_dir.glob("*.kt"))
    assert len(kt_files) >= 2

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "MediaRecorder" not in combined
    assert "0.15" in combined
    assert "TYPED_FALLBACK" in combined
    assert "CONNECT_TIMEOUT_SECONDS = 5" in combined
    assert "READ_TIMEOUT_SECONDS = 15" in combined
    assert "RECORD_AUDIO_RATIONALE" in combined
