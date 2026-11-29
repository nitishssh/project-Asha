from pathlib import Path
import struct
import pytest

from backend.services.audio_validator import (
    MAX_UPLOAD_BYTES,
    AudioValidationError,
    validate_linear16_wav,
)


def _build_wav(
    pcm_bytes: bytes,
    audio_format: int = 1,
    channels: int = 1,
    sample_rate: int = 16_000,
    bits_per_sample: int = 16,
) -> bytes:
    block_align = (channels * bits_per_sample) // 8
    byte_rate = sample_rate * block_align
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(pcm_bytes),
        b"WAVE",
        b"fmt ",
        16,
        audio_format,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        len(pcm_bytes),
    )
    return header + pcm_bytes


def test_valid_linear16_wav_passes():
    pcm = b"\x00\x01" * 16_000  # 1.0 second at 16kHz 16-bit mono
    wav = _build_wav(pcm)
    meta = validate_linear16_wav(wav)

    assert meta.sample_rate_hz == 16_000
    assert meta.channels == 1
    assert meta.bits_per_sample == 16
    assert meta.pcm_bytes == 32_000
    assert meta.duration_seconds == 1.0


def test_oversized_wav_raises_413_with_cap6_fields():
    oversized = b"\x00" * (MAX_UPLOAD_BYTES + 1)
    with pytest.raises(AudioValidationError) as exc_info:
        validate_linear16_wav(oversized)

    err = exc_info.value
    assert err.status_code == 413
    assert err.error == "audio_too_large"
    assert err.fix == "recording must be under 60 seconds"
    assert err.recovery == "re-record"


@pytest.mark.parametrize(
    "payload",
    [
        b"#!AMR\n\x00\x01\x02\x03",
        b"#!AMR-WB\n\x00\x01\x02\x03",
        b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom",
    ],
)
def test_mediarecorder_amr_and_mp4_rejected_with_422(payload: bytes):
    with pytest.raises(AudioValidationError) as exc_info:
        validate_linear16_wav(payload)

    err = exc_info.value
    assert err.status_code == 422
    assert err.error == "unsupported_audio_encoding"
    assert "AudioRecord" in err.fix


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sample_rate": 44_100},
        {"channels": 2},
        {"audio_format": 3},
    ],
)
def test_wrong_wav_parameters_rejected_with_422(kwargs: dict):
    wav = _build_wav(b"\x00\x01" * 100, **kwargs)
    with pytest.raises(AudioValidationError) as exc_info:
        validate_linear16_wav(wav)

    assert exc_info.value.status_code == 422


def test_android_audio_module_forbids_mediarecorder_and_enforces_audiorecord():
    android_main = Path(__file__).resolve().parents[2] / "android" / "app" / "src" / "main"
    kt_files = list(android_main.rglob("*.kt"))
    assert len(kt_files) >= 3

    combined_source = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "MediaRecorder" not in combined_source
    assert "AudioRecord" in combined_source
    assert "ENCODING_PCM_16BIT" in combined_source
    assert "CHANNEL_IN_MONO" in combined_source
    assert "READ_BLOCKING" in combined_source
