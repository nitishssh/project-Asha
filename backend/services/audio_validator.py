from dataclasses import dataclass
import struct

MAX_UPLOAD_BYTES = 2_000_000
EXPECTED_SAMPLE_RATE_HZ = 16_000
EXPECTED_CHANNELS = 1
EXPECTED_BITS_PER_SAMPLE = 16
EXPECTED_BYTE_RATE = 32_000
WAV_HEADER_BYTES = 44


class AudioValidationError(Exception):
    """Structured CAP6 audio validation error."""

    def __init__(
        self,
        status_code: int,
        error: str,
        detail: str,
        fix: str,
        recovery: str,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.error = error
        self.detail = detail
        self.fix = fix
        self.recovery = recovery

    def to_dict(self) -> dict[str, str]:
        return {
            "error": self.error,
            "detail": self.detail,
            "fix": self.fix,
            "recovery": self.recovery,
        }


@dataclass(frozen=True)
class WavMetadata:
    sample_rate_hz: int
    channels: int
    bits_per_sample: int
    pcm_bytes: int
    duration_seconds: float


def validate_linear16_wav(data: bytes) -> WavMetadata:
    """Validate that uploaded bytes are a <=2MB 16kHz mono 16-bit LINEAR16 WAV."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise AudioValidationError(
            status_code=413,
            error="audio_too_large",
            detail=f"Audio upload is {len(data)} bytes, exceeding limit of {MAX_UPLOAD_BYTES} bytes.",
            fix="recording must be under 60 seconds",
            recovery="re-record",
        )

    if len(data) == 0:
        raise AudioValidationError(
            status_code=422,
            error="empty_audio",
            detail="Uploaded audio payload is empty.",
            fix="Record at least 1 second of speech using push-to-talk.",
            recovery="re-record",
        )

    # Detect common MediaRecorder container/codec signatures (AMR, AMR-WB, MP4/M4A/3GP/AAC)
    if data.startswith(b"#!AMR") or (len(data) >= 8 and data[4:8] == b"ftyp"):
        raise AudioValidationError(
            status_code=422,
            error="unsupported_audio_encoding",
            detail="Detected AMR/MP4/AAC container (typical MediaRecorder output), which is not supported.",
            fix="Capture raw PCM using Android AudioRecord (ENCODING_PCM_16BIT, 16000 Hz, mono) and prepend a 44-byte WAV header.",
            recovery="switch_to_audiorecord_linear16",
        )

    if len(data) < WAV_HEADER_BYTES or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise AudioValidationError(
            status_code=422,
            error="invalid_wav_header",
            detail="Missing or malformed RIFF/WAVE header.",
            fix="Upload a valid 44-byte RIFF/WAVE header followed by LINEAR16 PCM bytes.",
            recovery="re-record",
        )

    # Parse RIFF subchunks
    offset = 12
    fmt_info: tuple[int, int, int, int] | None = None
    data_size: int | None = None
    data_offset: int | None = None

    while offset + 8 <= len(data):
        chunk_id = data[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", data, offset + 4)[0]
        chunk_start = offset + 8

        if chunk_id == b"fmt ":
            if chunk_size < 16 or chunk_start + 16 > len(data):
                raise AudioValidationError(
                    status_code=422,
                    error="invalid_wav_header",
                    detail="Malformed WAV 'fmt ' chunk.",
                    fix="Ensure standard 16-byte PCM fmt chunk.",
                    recovery="re-record",
                )
            audio_format, channels, sample_rate, _byte_rate, _block_align, bits_per_sample = (
                struct.unpack_from("<HHIIHH", data, chunk_start)
            )
            fmt_info = (audio_format, channels, sample_rate, bits_per_sample)
        elif chunk_id == b"data":
            data_size = chunk_size
            data_offset = chunk_start
            break

        offset = chunk_start + chunk_size + (chunk_size % 2)

    if fmt_info is None or data_size is None or data_offset is None:
        raise AudioValidationError(
            status_code=422,
            error="invalid_wav_header",
            detail="WAV file missing required 'fmt ' or 'data' chunk.",
            fix="Prepend a complete 44-byte RIFF/WAVE header.",
            recovery="re-record",
        )

    audio_format, channels, sample_rate, bits_per_sample = fmt_info

    if audio_format != 1:
        raise AudioValidationError(
            status_code=422,
            error="unsupported_audio_encoding",
            detail=f"WAV audio format {audio_format} is not PCM (expected 1 / LINEAR16).",
            fix="Use AudioFormat.ENCODING_PCM_16BIT (PCM format code 1).",
            recovery="switch_to_audiorecord_linear16",
        )

    if channels != EXPECTED_CHANNELS:
        raise AudioValidationError(
            status_code=422,
            error="invalid_channel_count",
            detail=f"Expected {EXPECTED_CHANNELS} mono channel, got {channels}.",
            fix="Configure AudioRecord with AudioFormat.CHANNEL_IN_MONO.",
            recovery="re-record",
        )

    if sample_rate != EXPECTED_SAMPLE_RATE_HZ:
        raise AudioValidationError(
            status_code=422,
            error="invalid_sample_rate",
            detail=f"Expected {EXPECTED_SAMPLE_RATE_HZ} Hz sample rate, got {sample_rate} Hz.",
            fix="Configure AudioRecord with 16000 Hz sample rate.",
            recovery="re-record",
        )

    if bits_per_sample != EXPECTED_BITS_PER_SAMPLE:
        raise AudioValidationError(
            status_code=422,
            error="invalid_bit_depth",
            detail=f"Expected {EXPECTED_BITS_PER_SAMPLE}-bit samples, got {bits_per_sample}-bit.",
            fix="Configure AudioRecord with AudioFormat.ENCODING_PCM_16BIT.",
            recovery="re-record",
        )

    available_pcm = len(data) - data_offset
    if data_size == 0 or data_size % 2 != 0 or data_size > available_pcm:
        raise AudioValidationError(
            status_code=422,
            error="invalid_pcm_payload",
            detail="WAV data chunk size is empty, odd-length, or truncated.",
            fix="Ensure complete 16-bit PCM payload matches the WAV data chunk size.",
            recovery="re-record",
        )

    return WavMetadata(
        sample_rate_hz=sample_rate,
        channels=channels,
        bits_per_sample=bits_per_sample,
        pcm_bytes=data_size,
        duration_seconds=round(data_size / EXPECTED_BYTE_RATE, 4),
    )
