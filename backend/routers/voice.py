"""Push-to-talk LINEAR16 WAV capture, WER > 15% ASR gate, and typed-input fallback."""

from dataclasses import asdict
from functools import lru_cache
import logging
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from ..schemas.voice import AsrGateResponse, VoiceCaptureResponse
from ..services.asr_gate import evaluate_asr_gate
from ..services.audio_validator import AudioValidationError, validate_linear16_wav
from ..services.transcriber import GoogleTranscriber, Transcriber, TranscriptionError, WhisperTranscriber, google_configured, whisper_configured

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


@lru_cache(maxsize=1)
def _google_transcriber() -> GoogleTranscriber:
    return GoogleTranscriber()


@lru_cache(maxsize=1)
def _whisper_transcriber() -> WhisperTranscriber:
    return WhisperTranscriber()


def get_transcriber() -> Transcriber | None:
    """Google Speech-to-Text when credentials are configured, otherwise simulation."""
    if whisper_configured():
        try:
            return _whisper_transcriber()
        except Exception as exc:
            logger.error("Whisper speech-to-text client could not start: %s", exc)
            raise asr_failure(TranscriptionError("asr_unavailable")) from exc
    if not google_configured():
        return None
    try:
        return _google_transcriber()
    except Exception as exc:  # bad or unreadable credentials file
        logger.error("Google Speech-to-Text client could not start: %s", exc)
        raise asr_failure(TranscriptionError("asr_unavailable")) from exc


def asr_failure(error: TranscriptionError) -> HTTPException:
    if error.timed_out:
        code, detail = status.HTTP_504_GATEWAY_TIMEOUT, "ASR request exceeded 15s read timeout."
    elif error.reason == "asr_unavailable":
        code, detail = status.HTTP_503_SERVICE_UNAVAILABLE, "Speech-to-text is not available."
    elif error.reason == "no_speech_detected":
        code, detail = status.HTTP_422_UNPROCESSABLE_ENTITY, "No speech was recognised in the recording."
    else:
        code, detail = status.HTTP_502_BAD_GATEWAY, f"Speech-to-text failed ({error.reason})."
    return HTTPException(
        status_code=code,
        detail={
            "error": error.reason,
            "detail": detail,
            "fix": "Re-record closer to the microphone, or type the observation.",
            "recovery": "switch_to_typed_fallback",
            "preserve_visit_state": True,
        },
    )


@router.get("/asr-gate", response_model=AsrGateResponse)
def get_asr_gate(
    wer_override: float | None = Query(default=None, ge=0.0, le=1.0),
) -> AsrGateResponse:
    result = evaluate_asr_gate(wer_override=wer_override)
    return AsrGateResponse(**result)


@router.post("/capture", response_model=VoiceCaptureResponse)
async def capture_voice_or_typed(
    input_mode: Literal["voice", "typed_fallback"] = Form(...),
    typed_utterance: str | None = Form(default=None),
    simulate_timeout: bool = Form(default=False),
    audio_file: UploadFile | None = File(default=None),
    transcriber: Transcriber | None = Depends(get_transcriber),
) -> VoiceCaptureResponse:
    if simulate_timeout:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "error": "asr_timeout",
                "detail": "ASR request exceeded 15s read timeout.",
                "fix": "Switched to typed input fallback; visit state preserved",
                "recovery": "switch_to_typed_fallback",
                "preserve_visit_state": True,
            },
        )

    if input_mode == "typed_fallback":
        cleaned = (typed_utterance or "").strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "error": "empty_typed_utterance",
                    "detail": "typed_utterance is required when input_mode='typed_fallback'.",
                    "fix": "Enter the observation text and retry.",
                    "recovery": "enter_typed_utterance",
                },
            )
        return VoiceCaptureResponse(
            input_mode="typed_fallback",
            utterance=cleaned,
            source="typed",
            wav_metadata=None,
            preserved_visit_state=True,
        )

    if audio_file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": "missing_audio_file",
                "detail": "audio_file (LINEAR16 16kHz mono WAV) is required when input_mode='voice'.",
                "fix": "Upload a LINEAR16 WAV file or switch to input_mode='typed_fallback'.",
                "recovery": "upload_wav_or_switch_to_typed",
            },
        )

    raw_bytes = await audio_file.read()
    try:
        meta = validate_linear16_wav(raw_bytes)
    except AudioValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_dict()) from exc

    if transcriber is None:
        return VoiceCaptureResponse(
            input_mode="voice",
            utterance="SIMULATION ONLY: Validated LINEAR16 WAV audio ready for extraction.",
            source="spoken",
            transcriber="simulation",
            wav_metadata=asdict(meta),
            preserved_visit_state=True,
        )

    try:
        transcript = await run_in_threadpool(transcriber.transcribe, raw_bytes)
    except TranscriptionError as exc:
        raise asr_failure(exc) from exc

    return VoiceCaptureResponse(
        input_mode="voice",
        utterance=transcript.text,
        source="spoken",
        transcriber=transcriber.name if transcriber.name in {"google", "whisper"} else "google",
        confidence=transcript.confidence,
        language_code=transcript.language_code,
        wav_metadata=asdict(meta),
        preserved_visit_state=True,
    )
