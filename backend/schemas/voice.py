from typing import Any, Literal
from pydantic import BaseModel


class AsrGateResponse(BaseModel):
    simulation_only: Literal[True] = True
    wer: float
    threshold: float = 0.15
    sample_count: int
    category_counts: dict[str, int]
    force_typed_fallback: bool
    mode: Literal["voice", "typed_fallback"]
    reason: str


class VoiceCaptureResponse(BaseModel):
    simulation_only: Literal[True] = True
    input_mode: Literal["voice", "typed_fallback"]
    utterance: str
    source: Literal["spoken", "typed"]
    transcriber: Literal["google", "whisper", "simulation"] | None = None
    confidence: float | None = None
    language_code: str | None = None
    wav_metadata: dict[str, Any] | None = None
    preserved_visit_state: bool = True
